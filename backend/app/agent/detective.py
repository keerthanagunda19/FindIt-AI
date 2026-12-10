"""Autonomous Detective Agent loop: observe -> extract -> search -> score -> decide -> act -> log."""

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools import AgentTools
from app.core.config import get_settings
from app.models.models import Item, Match, Verification
from app.services.embeddings import generate_image_embedding, generate_text_embedding

settings = get_settings()


class DetectiveAgent:
    """
    Autonomous Lost & Found Detective Agent.
    Executes tool-based reasoning on every new report (lost or found) and
    logs every decision to the audit_log table.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.tools = AgentTools(db)

    async def process_new_item(
        self,
        item: Item,
        image_paths: List[str],
        hidden_notes: Optional[str] = None,
    ) -> List[Match]:
        """
        Full agent loop triggered whenever a new lost or found item is reported:
        1. Observe report & extract structured attributes + hidden details
        2. Generate text & image embeddings
        3. Search opposite-type candidates
        4. Score & rank candidates
        5. Decide next action (create match, notify, prepare verification, or escalate)
        6. Log reasoning at every step
        """
        # Step 1: Extract attributes via Vision/LLM tool
        combined_text = f"{item.title}. {item.description}. Marks: {item.distinguishing_marks or ''}"
        extraction = await self.tools.extract_item_attributes(
            images=image_paths,
            text=combined_text,
            category_hint=item.category,
            hidden_notes=hidden_notes,
        )
        attrs = extraction.get("attributes", {})
        hidden = extraction.get("hidden_details", {})

        item.attributes_json = attrs
        if not item.category or item.category == "other":
            item.category = attrs.get("category", "other")
        if hidden:
            merged_hidden = dict(item.hidden_details or {})
            merged_hidden.update(hidden)
            item.hidden_details = merged_hidden

        # Step 2: Generate embeddings
        enriched_text = (
            f"{item.title} {item.description} {item.distinguishing_marks or ''} "
            f"{attrs.get('brand', '')} {attrs.get('color', '')} {attrs.get('material', '')} "
            f"{item.location_text}"
        )
        item.text_embedding = generate_text_embedding(enriched_text)
        item.image_embedding = generate_image_embedding(image_paths, fallback_text=enriched_text)
        await self.db.flush()

        await self.tools.log_decision(
            agent_action="observe_and_extract",
            tool_used="extract_item_attributes",
            reasoning=(
                f"Extracted attributes for {item.type} item '{item.title}' using "
                f"{extraction.get('extraction_source', 'local')}: category={item.category}, "
                f"brand={attrs.get('brand')}, color={attrs.get('color')}."
            ),
            item_id=item.id,
            payload={"attributes": attrs, "has_hidden_details": bool(item.hidden_details)},
        )

        # Step 3: Search opposite-type candidates
        candidates = await self.tools.search_candidates(item.id, filters=None)
        if not candidates:
            await self.tools.log_decision(
                agent_action="search_candidates",
                tool_used="search_candidates",
                reasoning=f"No active opposite-type candidates found for {item.type} item '{item.title}'.",
                item_id=item.id,
                payload={"candidate_count": 0},
            )
            await self.db.commit()
            return []

        # Step 4: Score & rank candidates
        scored: List[tuple[Item, Dict[str, Any]]] = []
        for cand in candidates:
            res = self.tools.compute_match_score(item, cand)
            scored.append((cand, res))
        scored.sort(key=lambda pair: pair[1]["score"], reverse=True)

        top_candidates = scored[: settings.MAX_CANDIDATES]
        created_matches: List[Match] = []

        # Step 5: Decide next action for top candidates above threshold
        for cand, res in top_candidates:
            score = res["score"]
            lost_item = item if item.type == "lost" else cand
            found_item = cand if item.type == "lost" else item

            if score < settings.MATCH_THRESHOLD_SCORE:
                continue

            # Avoid duplicate match pairs
            existing_q = await self.db.execute(
                select(Match).where(
                    Match.lost_id == lost_item.id,
                    Match.found_id == found_item.id,
                )
            )
            if existing_q.scalar_one_or_none():
                continue

            # Borderline confidence (55-64) gets flagged for human review alongside match creation
            is_borderline = score < 65.0
            match_status = "Potential Match"

            match = Match(
                lost_id=lost_item.id,
                found_id=found_item.id,
                score=score,
                score_breakdown=res["breakdown"],
                explanation=res["explanation"],
                status=match_status,
            )
            self.db.add(match)
            await self.db.flush()
            created_matches.append(match)

            # Update item statuses
            if lost_item.status == "Reported":
                lost_item.status = "Potential Match"
            if found_item.status == "Reported":
                found_item.status = "Potential Match"

            # Pre-generate verification questions from found item's hidden details
            questions = self.tools.generate_verification_questions(found_item)
            verification = Verification(
                match_id=match.id,
                claimant_id=lost_item.user_id,
                questions=questions,
                status="pending",
                max_attempts=settings.MAX_VERIFICATION_ATTEMPTS,
            )
            self.db.add(verification)
            await self.db.flush()

            await self.tools.log_decision(
                agent_action="create_potential_match",
                tool_used="compute_match_score",
                reasoning=(
                    f"Matched lost '{lost_item.title}' with found '{found_item.title}' "
                    f"(score={score}/100). Reason: {res['explanation']}. "
                    f"Prepared {len(questions)} ownership verification questions."
                ),
                item_id=item.id,
                match_id=match.id,
                confidence=score,
                payload={"breakdown": res["breakdown"]},
            )

            # Notify both parties
            await self.tools.send_notification(
                user_id=lost_item.user_id,
                template="potential_match_owner",
                payload={
                    "title": "Potential Match Found!",
                    "message": (
                        f"Our Detective AI found a {score}% match for '{lost_item.title}': "
                        f"{res['explanation']}. Complete ownership verification to claim it."
                    ),
                    "match_id": match.id,
                    "item_id": lost_item.id,
                },
            )
            await self.tools.send_notification(
                user_id=found_item.user_id,
                template="potential_match_finder",
                payload={
                    "title": "Possible Owner Identified",
                    "message": (
                        f"A {score}% match was found for the '{found_item.title}' you reported. "
                        "The claimant is completing ownership verification."
                    ),
                    "match_id": match.id,
                    "item_id": found_item.id,
                },
            )

            if is_borderline:
                await self.tools.escalate_to_human(
                    case_id=match.id,
                    reason=f"Borderline match confidence ({score}/100) between '{lost_item.title}' and '{found_item.title}'.",
                    item_id=item.id,
                    match_id=match.id,
                )

        if not created_matches:
            best_score = top_candidates[0][1]["score"] if top_candidates else 0.0
            await self.tools.log_decision(
                agent_action="no_match_above_threshold",
                tool_used="compute_match_score",
                reasoning=(
                    f"Evaluated {len(top_candidates)} candidates for '{item.title}'; "
                    f"highest score was {best_score}/100 (below threshold {settings.MATCH_THRESHOLD_SCORE})."
                ),
                item_id=item.id,
                confidence=best_score,
            )

        await self.db.commit()
        return created_matches

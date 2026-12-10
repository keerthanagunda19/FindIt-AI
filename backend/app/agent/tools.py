"""Explicit tool registry invoked by The Lost & Found Detective autonomous agent."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.models import AuditLog, Handover, Item, Match, User
from app.services.ai_extraction import extract_item_attributes as _extract_attrs
from app.services.matching import compute_match_score as _compute_score
from app.services.notifications import send_notification as _send_notif
from app.services.verification import (
    evaluate_answers as _eval_answers,
    generate_verification_questions as _gen_questions,
)

settings = get_settings()


class AgentTools:
    """Toolbox exposed to the DetectiveAgent loop, with automatic audit logging."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def log_decision(
        self,
        agent_action: str,
        tool_used: str,
        reasoning: str,
        item_id: Optional[str] = None,
        match_id: Optional[str] = None,
        confidence: Optional[float] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> AuditLog:
        entry = AuditLog(
            item_id=item_id,
            match_id=match_id,
            agent_action=agent_action,
            tool_used=tool_used,
            reasoning=reasoning,
            confidence=confidence,
            payload_json=payload or {},
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def extract_item_attributes(
        self,
        images: List[str],
        text: str,
        category_hint: Optional[str] = None,
        hidden_notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await _extract_attrs(images, text, category_hint, hidden_notes)

    async def search_candidates(
        self,
        item_id: str,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Item]:
        """Search opposite-type active items (lost <-> found)."""
        item_res = await self.db.execute(select(Item).where(Item.id == item_id))
        source_item = item_res.scalar_one_or_none()
        if not source_item:
            return []

        target_type = "found" if source_item.type == "lost" else "lost"
        stmt = select(Item).where(
            Item.type == target_type,
            Item.status.notin_(["Returned/Closed", "Archived"]),
            Item.user_id != source_item.user_id,
        )
        if filters and filters.get("category") and filters["category"] != "other":
            # Allow 'other' items too so miscategorized items aren't missed
            stmt = stmt.where(Item.category.in_([filters["category"], "other"]))

        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    def compute_match_score(self, item_a: Item, item_b: Item) -> Dict[str, Any]:
        lost_item = item_a if item_a.type == "lost" else item_b
        found_item = item_b if item_a.type == "lost" else item_a
        return _compute_score(lost_item, found_item)

    def generate_verification_questions(self, found_item: Item) -> List[Dict[str, Any]]:
        return _gen_questions(found_item)

    async def evaluate_answers(
        self,
        questions: List[Dict[str, Any]],
        answers: List[Dict[str, str]],
        found_item: Item,
        prior_attempts: int = 0,
        other_claimants_count: int = 0,
    ) -> Dict[str, Any]:
        return await _eval_answers(
            questions, answers, found_item, prior_attempts, other_claimants_count
        )

    async def send_notification(
        self,
        user_id: str,
        template: str,
        payload: Dict[str, Any],
    ) -> None:
        user_res = await self.db.execute(select(User).where(User.id == user_id))
        user = user_res.scalar_one_or_none()
        title = payload.get("title", "Lost & Found Update")
        message = payload.get("message", "")
        await _send_notif(
            self.db,
            user_id=user_id,
            title=title,
            message=message,
            template=template,
            payload=payload,
            user_email=user.email if user else None,
        )

    async def schedule_handover(
        self,
        match_id: str,
        options: Dict[str, Any],
    ) -> Handover:
        existing = await self.db.execute(
            select(Handover).where(Handover.match_id == match_id)
        )
        handover = existing.scalar_one_or_none()
        if handover:
            return handover

        handover = Handover(
            match_id=match_id,
            location_name=options.get("location_name", "Main Security Desk"),
            location_address=options.get("location_address", "Campus Security Office, Ground Floor"),
            scheduled_time=options.get("scheduled_time", datetime.now(timezone.utc)),
            custody_type=options.get("custody_type", "security_desk"),
            status="proposed",
            notes=options.get("notes", "AI-suggested safe public handover point."),
        )
        self.db.add(handover)
        await self.db.flush()
        return handover

    async def escalate_to_human(
        self,
        case_id: str,
        reason: str,
        item_id: Optional[str] = None,
        match_id: Optional[str] = None,
    ) -> None:
        """Escalate ambiguous or suspicious case to human admin staff."""
        admins_res = await self.db.execute(select(User).where(User.role == "admin"))
        for admin in admins_res.scalars().all():
            await _send_notif(
                self.db,
                user_id=admin.id,
                title="Case Escalated for Human Review",
                message=f"Case {case_id}: {reason}",
                template="admin_escalation",
                payload={"case_id": case_id, "reason": reason, "match_id": match_id},
            )
        await self.log_decision(
            agent_action="escalate_to_human",
            tool_used="escalate_to_human",
            reasoning=reason,
            item_id=item_id,
            match_id=match_id,
            confidence=None,
            payload={"case_id": case_id},
        )

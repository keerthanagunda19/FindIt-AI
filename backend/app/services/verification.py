"""Ownership Verification Agent: question generation, answer evaluation, and fraud detection."""

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.embeddings import cosine_similarity, generate_text_embedding

settings = get_settings()

VAGUE_ANSWERS = {
    "idk", "i dont know", "i don't know", "not sure", "maybe", "yes", "no",
    "something", "normal", "standard", "none", "nothing", "n/a", "na", "?",
}


def generate_verification_questions(found_item: Any) -> List[Dict[str, Any]]:
    """
    Generate 3-5 ownership verification questions based on hidden_details and
    non-public clues of the FOUND item. Expected answers are stored internally
    and NEVER exposed to claimants.
    """
    hidden: Dict[str, Any] = getattr(found_item, "hidden_details", {}) or {}
    attrs: Dict[str, Any] = getattr(found_item, "attributes_json", {}) or {}
    category = (getattr(found_item, "category", None) or attrs.get("category") or "item").lower()

    questions: List[Dict[str, Any]] = []

    if hidden.get("lock_screen_wallpaper"):
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "What is on the lock-screen wallpaper or home screen?",
                "expected": str(hidden["lock_screen_wallpaper"]),
                "hint": "Describe the photo, pattern, or color",
            }
        )

    if hidden.get("contents"):
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "What specific items, cards, or contents are inside?",
                "expected": str(hidden["contents"]),
                "hint": "Name at least 1-2 items inside",
            }
        )

    if hidden.get("serial_or_id"):
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "What are the last 4 characters of the serial number, ID, or engraved code?",
                "expected": str(hidden["serial_or_id"]),
                "hint": "Partial code or name on the item",
            }
        )

    if hidden.get("finder_notes"):
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "Describe any unique hidden mark, sticker, scratch, or tag that isn't obvious at first glance.",
                "expected": str(hidden["finder_notes"]),
                "hint": "Location or wording of mark/sticker",
            }
        )

    # Ensure at least 3 questions using category-appropriate fallbacks from attributes/marks
    marks = attrs.get("unique_marks") or []
    if len(questions) < 3 and marks:
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "Where is the distinguishing mark, sticker, or wear located on the item?",
                "expected": " ".join(str(m) for m in marks),
                "hint": "Front, back, corner, strap, etc.",
            }
        )

    if len(questions) < 3:
        fallback_by_cat = {
            "wallet": (
                "Which bank cards, IDs, or membership cards are inside the wallet?",
                hidden.get("contents") or getattr(found_item, "distinguishing_marks", "") or "cards",
            ),
            "phone": (
                "What case or screen protector is on the phone, and what is the lock screen?",
                f"{attrs.get('color', '')} {getattr(found_item, 'distinguishing_marks', '')}".strip() or "case",
            ),
            "keys": (
                "How many keys are on the ring and what keychain or fob is attached?",
                getattr(found_item, "distinguishing_marks", "") or hidden.get("finder_notes") or "keychain",
            ),
            "bag": (
                "What is inside the front or main pocket of the bag?",
                hidden.get("contents") or getattr(found_item, "distinguishing_marks", "") or "items",
            ),
        }
        q_text, exp_text = fallback_by_cat.get(
            category,
            (
                "Describe a specific detail about the item's brand, material, or condition.",
                f"{attrs.get('brand', '')} {attrs.get('material', '')} {attrs.get('condition', '')}".strip(),
            ),
        )
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": q_text,
                "expected": exp_text,
                "hint": "Be as specific as possible",
            }
        )

    if len(questions) < 3:
        questions.append(
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "question": "Approximately where and what time did you last have this item?",
                "expected": f"{getattr(found_item, 'location_text', '')}",
                "hint": "Building, floor, or nearby landmark",
            }
        )

    return questions[:5]


def _score_single_answer(expected: str, answer: str) -> float:
    """Score a claimant's answer against expected hidden clue (0.0 to 1.0)."""
    ans_clean = re.sub(r"[^a-z0-9\s]", " ", (answer or "").lower()).strip()
    exp_clean = re.sub(r"[^a-z0-9\s]", " ", (expected or "").lower()).strip()

    if not ans_clean or ans_clean in VAGUE_ANSWERS or len(ans_clean) < 2:
        return 0.0

    if not exp_clean:
        return 0.5

    # Exact substring / last-4 match (great for serials/IDs)
    if len(exp_clean) >= 4 and (exp_clean[-4:] in ans_clean or ans_clean in exp_clean):
        return 1.0

    # Token overlap (Jaccard-weighted recall against expected tokens)
    exp_tokens = {t for t in exp_clean.split() if len(t) > 2}
    ans_tokens = {t for t in ans_clean.split() if len(t) > 2}
    overlap = 0.0
    if exp_tokens and ans_tokens:
        overlap = len(exp_tokens & ans_tokens) / len(exp_tokens)

    # Embedding semantic similarity
    emb_sim = cosine_similarity(
        generate_text_embedding(exp_clean),
        generate_text_embedding(ans_clean),
    )

    return min(1.0, max(overlap, emb_sim * 0.9 + overlap * 0.3))


async def evaluate_answers(
    questions: List[Dict[str, Any]],
    submitted_answers: List[Dict[str, str]],
    found_item: Any,
    prior_attempts: int = 0,
    other_claimants_count: int = 0,
) -> Dict[str, Any]:
    """
    Evaluate claimant answers against verification questions.
    Detects vague answers, repeated failures, and multi-claimant disputes.
    """
    answer_map = {a["question_id"]: a["answer"] for a in submitted_answers}
    fraud_flags: List[str] = []
    per_q_scores: List[float] = []
    vague_count = 0

    for q in questions:
        qid = q["id"]
        user_ans = answer_map.get(qid, "").strip()
        if user_ans.lower() in VAGUE_ANSWERS or len(user_ans) < 3:
            vague_count += 1
        sc = _score_single_answer(q.get("expected", ""), user_ans)
        per_q_scores.append(sc)

    confidence = round((sum(per_q_scores) / max(1, len(per_q_scores))) * 100.0, 1)

    # Optional Claude LLM semantic verification boost when configured
    if settings.ANTHROPIC_API_KEY and questions:
        try:
            import anthropic

            client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
            qa_pairs = [
                {
                    "question": q["question"],
                    "expected_clue": q.get("expected", ""),
                    "claimant_answer": answer_map.get(q["id"], ""),
                }
                for q in questions
            ]
            resp = await client.messages.create(
                model=settings.CLAUDE_MODEL,
                max_tokens=300,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "Evaluate if the claimant's answers match the hidden clues of the found item. "
                            "Return ONLY JSON: {\"confidence\": 0-100, \"suspicious\": bool, \"reason\": str}.\n"
                            f"Pairs: {json.dumps(qa_pairs)}"
                        ),
                    }
                ],
            )
            m = re.search(r"\{.*\}", resp.content[0].text, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                confidence = float(parsed.get("confidence", confidence))
                if parsed.get("suspicious"):
                    fraud_flags.append(f"ai_flagged: {parsed.get('reason', 'inconsistent answers')}")
        except Exception:
            pass

    if vague_count >= max(2, len(questions) // 2 + 1):
        fraud_flags.append("vague_or_evasive_answers")
    if prior_attempts >= 2 and confidence < settings.VERIFICATION_PASS_CONFIDENCE:
        fraud_flags.append("repeated_failed_attempts")
    if other_claimants_count > 0:
        fraud_flags.append("multiple_claimants_on_item")

    passed = confidence >= settings.VERIFICATION_PASS_CONFIDENCE and "vague_or_evasive_answers" not in fraud_flags
    if passed:
        status = "passed"
        feedback = "Ownership verified! You can now coordinate a safe handover."
    elif fraud_flags:
        status = "flagged"
        feedback = "Claim flagged for human staff review due to low confidence or suspicious signals."
    else:
        status = "failed"
        feedback = "Answers did not sufficiently match the hidden item details. Please try again with more specific details."

    return {
        "confidence": confidence,
        "status": status,
        "fraud_flags": fraud_flags,
        "feedback": feedback,
        "passed": passed,
    }

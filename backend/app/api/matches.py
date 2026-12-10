"""Match verification, status progression, and handover scheduling endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.tools import AgentTools
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.models import Handover, Item, Match, User, Verification
from app.schemas.schemas import (
    HandoverCreate,
    HandoverPublic,
    MatchPublic,
    VerificationAnswerRequest,
    VerificationQuestionPublic,
    VerificationResultResponse,
    VerificationStartResponse,
)

router = APIRouter(prefix="/matches", tags=["matches"])
settings = get_settings()


async def _get_match_for_participant(
    match_id: str, user: User, db: AsyncSession
) -> Match:
    res = await db.execute(
        select(Match)
        .options(
            selectinload(Match.lost_item).selectinload(Item.images),
            selectinload(Match.found_item).selectinload(Item.images),
        )
        .where(Match.id == match_id)
    )
    match = res.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    if user.role != "admin" and user.id not in (
        match.lost_item.user_id,
        match.found_item.user_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized for this match.",
        )
    return match


@router.get("", response_model=List[MatchPublic])
async def list_my_matches(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Match)
        .options(
            selectinload(Match.lost_item).selectinload(Item.images),
            selectinload(Match.found_item).selectinload(Item.images),
        )
        .order_by(Match.score.desc())
    )
    if user.role != "admin":
        user_items = select(Item.id).where(Item.user_id == user.id)
        stmt = stmt.where(
            or_(Match.lost_id.in_(user_items), Match.found_id.in_(user_items))
        )
    res = await db.execute(stmt)
    return [MatchPublic.model_validate(m) for m in res.scalars().all()]


@router.get("/{match_id}", response_model=MatchPublic)
async def get_match(
    match_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await _get_match_for_participant(match_id, user, db)
    return MatchPublic.model_validate(match)


@router.post("/{match_id}/verify/start", response_model=VerificationStartResponse)
async def start_verification(
    match_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start or resume ownership verification for a match (claimant = lost item owner)."""
    match = await _get_match_for_participant(match_id, user, db)
    if user.role != "admin" and user.id != match.lost_item.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the lost-item owner can answer verification questions.",
        )

    # Rate-limit claims per hour
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    recent_claims = await db.execute(
        select(func.count(Verification.id)).where(
            Verification.claimant_id == user.id,
            Verification.created_at >= one_hour_ago,
        )
    )
    if (recent_claims.scalar() or 0) > settings.CLAIM_RATE_LIMIT_PER_HOUR:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification attempts. Please wait before trying again.",
        )

    tools = AgentTools(db)
    v_res = await db.execute(select(Verification).where(Verification.match_id == match_id))
    verification = v_res.scalar_one_or_none()

    if not verification:
        questions = tools.generate_verification_questions(match.found_item)
        verification = Verification(
            match_id=match_id,
            claimant_id=user.id,
            questions=questions,
            status="pending",
            max_attempts=settings.MAX_VERIFICATION_ATTEMPTS,
        )
        db.add(verification)

    if match.status == "Potential Match":
        match.status = "Verification"
        match.lost_item.status = "Verification"
        match.found_item.status = "Verification"

    await tools.log_decision(
        agent_action="start_verification",
        tool_used="generate_verification_questions",
        reasoning=f"Presented {len(verification.questions)} verification questions to claimant.",
        match_id=match.id,
        item_id=match.found_id,
    )
    await db.commit()
    await db.refresh(verification)

    public_questions = [
        VerificationQuestionPublic(
            id=q["id"],
            question=q["question"],
            hint=q.get("hint"),
        )
        for q in verification.questions
    ]
    return VerificationStartResponse(
        verification_id=verification.id,
        match_id=match.id,
        status=verification.status,
        attempts=verification.attempts,
        max_attempts=verification.max_attempts,
        questions=public_questions,
    )


@router.post("/{match_id}/verify/answer", response_model=VerificationResultResponse)
async def submit_verification_answers(
    match_id: str,
    payload: VerificationAnswerRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Evaluate claimant answers via Verification Agent; handles retries & fraud flags."""
    match = await _get_match_for_participant(match_id, user, db)
    if user.role != "admin" and user.id != match.lost_item.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the lost-item owner can submit verification answers.",
        )

    v_res = await db.execute(select(Verification).where(Verification.match_id == match_id))
    verification = v_res.scalar_one_or_none()
    if not verification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification not started yet. Call /verify/start first.",
        )

    if verification.status == "passed":
        return VerificationResultResponse(
            verification_id=verification.id,
            match_id=match.id,
            status="passed",
            confidence=verification.confidence,
            attempts=verification.attempts,
            max_attempts=verification.max_attempts,
            fraud_flags=verification.fraud_flags,
            feedback="Already verified.",
        )

    if verification.attempts >= verification.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum verification attempts exceeded. Case escalated to staff.",
        )

    # Check for multiple claimants on the same found item
    other_claimants_res = await db.execute(
        select(func.count(Match.id)).where(
            Match.found_id == match.found_id,
            Match.id != match.id,
            Match.status.in_(["Verification", "Verified", "Handover Scheduled"]),
        )
    )
    other_claimants = other_claimants_res.scalar() or 0

    tools = AgentTools(db)
    submitted = [{"question_id": a.question_id, "answer": a.answer} for a in payload.answers]
    eval_res = await tools.evaluate_answers(
        questions=verification.questions,
        answers=submitted,
        found_item=match.found_item,
        prior_attempts=verification.attempts,
        other_claimants_count=other_claimants,
    )

    verification.attempts += 1
    history = list(verification.answers or [])
    history.append({"attempt": verification.attempts, "answers": submitted})
    verification.answers = history
    verification.confidence = eval_res["confidence"]
    verification.fraud_flags = eval_res["fraud_flags"]

    if eval_res["passed"]:
        verification.status = "passed"
        match.status = "Verified"
        match.lost_item.status = "Verified"
        match.found_item.status = "Verified"

        # Notify both parties
        await tools.send_notification(
            user_id=match.lost_item.user_id,
            template="verification_passed_owner",
            payload={
                "title": "Ownership Verified!",
                "message": f"Your ownership of '{match.lost_item.title}' is verified ({eval_res['confidence']}% confidence). Schedule a safe handover now.",
                "match_id": match.id,
            },
        )
        await tools.send_notification(
            user_id=match.found_item.user_id,
            template="verification_passed_finder",
            payload={
                "title": "Owner Verified — Ready for Handover",
                "message": f"The owner of '{match.found_item.title}' passed verification. Use anonymized chat or schedule a security-desk handover.",
                "match_id": match.id,
            },
        )
    elif eval_res["status"] == "flagged" or verification.attempts >= verification.max_attempts:
        verification.status = "flagged"
        match.status = "Escalated"
        await tools.escalate_to_human(
            case_id=match.id,
            reason=f"Verification flagged ({eval_res['fraud_flags'] or 'max_attempts_reached'}) with confidence {eval_res['confidence']}%.",
            item_id=match.found_id,
            match_id=match.id,
        )
    else:
        verification.status = "failed"

    await tools.log_decision(
        agent_action="evaluate_verification",
        tool_used="evaluate_answers",
        reasoning=(
            f"Attempt {verification.attempts}/{verification.max_attempts}: "
            f"confidence={eval_res['confidence']}%, status={verification.status}, flags={eval_res['fraud_flags']}."
        ),
        match_id=match.id,
        item_id=match.found_id,
        confidence=eval_res["confidence"],
    )

    await db.commit()
    return VerificationResultResponse(
        verification_id=verification.id,
        match_id=match.id,
        status=verification.status,
        confidence=verification.confidence,
        attempts=verification.attempts,
        max_attempts=verification.max_attempts,
        fraud_flags=verification.fraud_flags,
        feedback=eval_res["feedback"],
    )


@router.post("/{match_id}/handover", response_model=HandoverPublic)
async def schedule_handover(
    match_id: str,
    payload: HandoverCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Schedule a safe public/security-desk handover for a verified match."""
    match = await _get_match_for_participant(match_id, user, db)
    if match.status not in ("Verified", "Handover Scheduled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Match must be Verified before scheduling a handover.",
        )

    res = await db.execute(select(Handover).where(Handover.match_id == match_id))
    handover = res.scalar_one_or_none()

    is_owner = user.id == match.lost_item.user_id
    if not handover:
        handover = Handover(
            match_id=match.id,
            location_name=payload.location_name,
            location_address=payload.location_address,
            scheduled_time=payload.scheduled_time,
            custody_type=payload.custody_type,
            status="scheduled",
            owner_consent_contact=payload.consent_share_contact if is_owner else False,
            finder_consent_contact=payload.consent_share_contact if not is_owner else False,
            notes=payload.notes,
        )
        db.add(handover)
    else:
        handover.location_name = payload.location_name
        handover.location_address = payload.location_address
        handover.scheduled_time = payload.scheduled_time
        handover.custody_type = payload.custody_type
        handover.notes = payload.notes
        if is_owner:
            handover.owner_consent_contact = payload.consent_share_contact
        else:
            handover.finder_consent_contact = payload.consent_share_contact

    match.status = "Handover Scheduled"
    match.lost_item.status = "Handover Scheduled"
    match.found_item.status = "Handover Scheduled"

    tools = AgentTools(db)
    other_user_id = (
        match.found_item.user_id if is_owner else match.lost_item.user_id
    )
    await tools.send_notification(
        user_id=other_user_id,
        template="handover_scheduled",
        payload={
            "title": "Handover Scheduled",
            "message": f"Handover set at {payload.location_name} ({payload.location_address}).",
            "match_id": match.id,
        },
    )
    await tools.log_decision(
        agent_action="schedule_handover",
        tool_used="schedule_handover",
        reasoning=f"Scheduled safe handover at {payload.location_name} ({payload.custody_type}).",
        match_id=match.id,
    )

    await db.commit()
    await db.refresh(handover)
    return HandoverPublic.model_validate(handover)


@router.get("/{match_id}/handover", response_model=HandoverPublic)
async def get_handover(
    match_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_match_for_participant(match_id, user, db)
    res = await db.execute(select(Handover).where(Handover.match_id == match_id))
    handover = res.scalar_one_or_none()
    if not handover:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No handover scheduled.")
    return HandoverPublic.model_validate(handover)


@router.post("/{match_id}/complete", response_model=MatchPublic)
async def complete_handover(
    match_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark item as Returned/Closed after handover."""
    match = await _get_match_for_participant(match_id, user, db)
    match.status = "Returned/Closed"
    match.lost_item.status = "Returned/Closed"
    match.found_item.status = "Returned/Closed"

    res = await db.execute(select(Handover).where(Handover.match_id == match_id))
    handover = res.scalar_one_or_none()
    if handover:
        handover.status = "completed"

    tools = AgentTools(db)
    await tools.log_decision(
        agent_action="complete_recovery",
        tool_used="schedule_handover",
        reasoning="Item confirmed returned and case closed.",
        match_id=match.id,
    )
    await db.commit()
    return MatchPublic.model_validate(match)

"""Anonymized in-app chat endpoints with PII redaction until mutual consent."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import redact_pii_in_chat
from app.models.models import Handover, Match, Message, User
from app.schemas.schemas import MessageCreate, MessagePublic
from app.services.notifications import send_notification

router = APIRouter(prefix="/messages", tags=["messages"])


async def _authorize_chat(match_id: str, user: User, db: AsyncSession) -> tuple[Match, bool]:
    res = await db.execute(
        select(Match)
        .options(selectinload(Match.lost_item), selectinload(Match.found_item))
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
            detail="Not authorized to access this chat.",
        )

    h_res = await db.execute(select(Handover).where(Handover.match_id == match_id))
    handover = h_res.scalar_one_or_none()
    allow_contact = bool(
        handover and handover.owner_consent_contact and handover.finder_consent_contact
    )
    return match, allow_contact


def _sender_label(match: Match, sender_id: str) -> str:
    if sender_id == match.lost_item.user_id:
        return "Owner (Claimant)"
    if sender_id == match.found_item.user_id:
        return "Finder"
    return "Admin Staff"


@router.get("/{match_id}", response_model=List[MessagePublic])
async def list_messages(
    match_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match, _ = await _authorize_chat(match_id, user, db)
    res = await db.execute(
        select(Message)
        .where(Message.match_id == match_id)
        .order_by(Message.created_at.asc())
    )
    return [
        MessagePublic(
            id=m.id,
            match_id=m.match_id,
            sender_id=m.sender_id,
            sender_label=_sender_label(match, m.sender_id),
            content=m.content,
            was_redacted=m.was_redacted,
            created_at=m.created_at,
        )
        for m in res.scalars().all()
    ]


@router.post("", response_model=MessagePublic, status_code=status.HTTP_201_CREATED)
async def send_message(
    payload: MessageCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match, allow_contact = await _authorize_chat(payload.match_id, user, db)
    if match.status not in ("Verified", "Handover Scheduled", "Returned/Closed") and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Anonymized chat unlocks once ownership is verified.",
        )

    clean_text, was_redacted = redact_pii_in_chat(
        payload.content.strip(), allow_contact_sharing=allow_contact
    )
    msg = Message(
        match_id=match.id,
        sender_id=user.id,
        content=clean_text,
        was_redacted=was_redacted,
    )
    db.add(msg)

    recipient_id = (
        match.found_item.user_id
        if user.id == match.lost_item.user_id
        else match.lost_item.user_id
    )
    await send_notification(
        db,
        user_id=recipient_id,
        title="New Anonymized Message",
        message=clean_text[:120],
        template="new_chat_message",
        payload={"match_id": match.id},
    )

    await db.commit()
    await db.refresh(msg)
    return MessagePublic(
        id=msg.id,
        match_id=msg.match_id,
        sender_id=msg.sender_id,
        sender_label=_sender_label(match, msg.sender_id),
        content=msg.content,
        was_redacted=msg.was_redacted,
        created_at=msg.created_at,
    )

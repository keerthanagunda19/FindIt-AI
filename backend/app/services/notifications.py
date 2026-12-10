"""Notification service: in-app DB notifications, email (Resend/SMTP/dev log), and SMS/WhatsApp stub."""

import logging
from typing import Any, Dict, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.models import Notification

logger = logging.getLogger("findit.notifications")
settings = get_settings()


async def send_notification(
    db: AsyncSession,
    user_id: str,
    title: str,
    message: str,
    template: str = "general",
    payload: Optional[Dict[str, Any]] = None,
    user_email: Optional[str] = None,
    channel: str = "in_app",
) -> Notification:
    """Persist an in-app notification and optionally dispatch email/SMS stub."""
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        template=template,
        payload_json=payload or {},
        channel=channel,
    )
    db.add(notif)
    await db.flush()

    if user_email:
        await _dispatch_email(user_email, title, message)

    if channel == "sms_stub":
        logger.info("[SMS/WhatsApp STUB] To user=%s: %s - %s", user_id, title, message)

    return notif


async def _dispatch_email(to_email: str, subject: str, body: str) -> None:
    """Send email via Resend API if configured, otherwise log to stdout."""
    if settings.RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                    json={
                        "from": settings.EMAIL_FROM,
                        "to": [to_email],
                        "subject": subject,
                        "text": body,
                    },
                )
            return
        except Exception as exc:
            logger.warning("Resend email failed (%s), falling back to log", exc)

    logger.info("[EMAIL DEV LOG] To=%s | Subject=%s | Body=%s", to_email, subject, body)

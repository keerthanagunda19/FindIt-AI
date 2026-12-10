"""Admin/staff dashboard endpoints: analytics, match overrides, audit logs, and retention."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.tools import AgentTools
from app.api.deps import require_admin
from app.core.database import get_db
from app.models.models import AuditLog, Item, Match, User, Verification
from app.schemas.schemas import (
    AdminAnalytics,
    AuditLogPublic,
    MatchOverrideRequest,
    MatchPublic,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/analytics", response_model=AdminAnalytics)
async def get_analytics(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Compute recovery rate, avg time to recover, top categories, and hotspot locations."""
    total_items = (await db.execute(select(func.count(Item.id)))).scalar() or 0
    total_lost = (
        await db.execute(select(func.count(Item.id)).where(Item.type == "lost"))
    ).scalar() or 0
    total_found = (
        await db.execute(select(func.count(Item.id)).where(Item.type == "found"))
    ).scalar() or 0
    total_matches = (await db.execute(select(func.count(Match.id)))).scalar() or 0
    verified_matches = (
        await db.execute(
            select(func.count(Match.id)).where(
                Match.status.in_(["Verified", "Handover Scheduled", "Returned/Closed"])
            )
        )
    ).scalar() or 0
    recovered_items = (
        await db.execute(
            select(func.count(Match.id)).where(Match.status == "Returned/Closed")
        )
    ).scalar() or 0
    flagged_verifications = (
        await db.execute(
            select(func.count(Verification.id)).where(Verification.status == "flagged")
        )
    ).scalar() or 0

    recovery_rate = round((recovered_items / total_lost * 100.0), 1) if total_lost else 0.0

    # Average hours to recover
    rec_res = await db.execute(
        select(Match)
        .options(selectinload(Match.lost_item))
        .where(Match.status == "Returned/Closed")
    )
    deltas = []
    for m in rec_res.scalars().all():
        if m.lost_item and m.updated_at and m.lost_item.created_at:
            dt = (m.updated_at - m.lost_item.created_at).total_seconds() / 3600.0
            if dt >= 0:
                deltas.append(dt)
    avg_hours = round(sum(deltas) / len(deltas), 1) if deltas else None

    # Top categories
    cat_res = await db.execute(
        select(Item.category, func.count(Item.id).label("cnt"))
        .group_by(Item.category)
        .order_by(func.count(Item.id).desc())
        .limit(8)
    )
    top_categories = [{"category": row[0], "count": row[1]} for row in cat_res.all()]

    # Hotspot locations (grouped by rounded lat/lng)
    items_res = await db.execute(
        select(Item.location_text, Item.lat, Item.lng, Item.type).limit(200)
    )
    buckets: dict[str, dict] = {}
    for loc_text, lat, lng, itype in items_res.all():
        key = f"{round(lat, 3)},{round(lng, 3)}"
        if key not in buckets:
            buckets[key] = {
                "location": loc_text,
                "lat": round(lat, 4),
                "lng": round(lng, 4),
                "count": 0,
                "lost": 0,
                "found": 0,
            }
        buckets[key]["count"] += 1
        buckets[key][itype] += 1
    hotspots = sorted(buckets.values(), key=lambda x: x["count"], reverse=True)[:15]

    return AdminAnalytics(
        total_items=total_items,
        total_lost=total_lost,
        total_found=total_found,
        total_matches=total_matches,
        verified_matches=verified_matches,
        recovered_items=recovered_items,
        recovery_rate_pct=recovery_rate,
        avg_hours_to_recover=avg_hours,
        flagged_verifications=flagged_verifications,
        top_categories=top_categories,
        hotspots=hotspots,
    )


@router.get("/matches", response_model=List[MatchPublic])
async def admin_list_matches(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Match)
        .options(
            selectinload(Match.lost_item).selectinload(Item.images),
            selectinload(Match.found_item).selectinload(Item.images),
        )
        .order_by(Match.created_at.desc())
        .limit(100)
    )
    return [MatchPublic.model_validate(m) for m in res.scalars().all()]


@router.post("/matches/{match_id}/override", response_model=MatchPublic)
async def override_match(
    match_id: str,
    payload: MatchOverrideRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin override to approve, reject, escalate, or close a match."""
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

    match.status = payload.status
    match.admin_override_note = f"[{admin.name}] {payload.note}"
    if payload.status in ("Verified", "Returned/Closed"):
        match.lost_item.status = payload.status
        match.found_item.status = payload.status

    tools = AgentTools(db)
    await tools.log_decision(
        agent_action="admin_override",
        tool_used="human_override",
        reasoning=f"Admin {admin.email} set status={payload.status}: {payload.note}",
        match_id=match.id,
    )
    await db.commit()
    return MatchPublic.model_validate(match)


@router.get("/audit-logs", response_model=List[AuditLogPublic])
async def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    )
    return [AuditLogPublic.model_validate(a) for a in res.scalars().all()]


@router.post("/archive-expired")
async def archive_expired_items(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Data-retention policy: auto-archive items past retention_expires_at."""
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(Item).where(
            Item.retention_expires_at < now,
            Item.status != "Archived",
        )
    )
    items = list(res.scalars().all())
    for it in items:
        it.status = "Archived"
    await db.commit()
    return {"archived_count": len(items)}

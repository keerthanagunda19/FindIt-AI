"""Item reporting, listing, retrieval, match lookup, and abuse reporting endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.detective import DetectiveAgent
from app.api.deps import get_current_user, get_optional_user
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, get_db
from app.models.models import AbuseReport, Item, ItemImage, Match, User
from app.schemas.schemas import (
    AbuseReportCreate,
    ItemOwnerView,
    ItemPublic,
    MatchPublic,
)
from app.services.storage import save_uploaded_image

router = APIRouter(prefix="/items", tags=["items"])
settings = get_settings()


async def _run_detective_background(
    item_id: str,
    image_paths: List[str],
    hidden_notes: Optional[str],
) -> None:
    """Run DetectiveAgent in a fresh async DB session as a background task."""
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(Item).where(Item.id == item_id))
        item = res.scalar_one_or_none()
        if not item:
            return
        agent = DetectiveAgent(db)
        await agent.process_new_item(item, image_paths=image_paths, hidden_notes=hidden_notes)


def _parse_timestamp(raw: Optional[str]) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ISO-8601 timestamp format.",
        ) from exc


@router.post("/lost", response_model=ItemOwnerView, status_code=status.HTTP_201_CREATED)
async def report_lost_item(
    background_tasks: BackgroundTasks,
    title: str = Form(..., min_length=2, max_length=200),
    description: str = Form(..., min_length=5),
    category: str = Form("other"),
    timestamp: Optional[str] = Form(None),
    lat: float = Form(...),
    lng: float = Form(...),
    radius_meters: int = Form(500),
    location_text: str = Form(..., min_length=2, max_length=255),
    distinguishing_marks: Optional[str] = Form(None),
    contact_preference: str = Form("in_app"),
    hidden_notes: Optional[str] = Form(None),
    sync_agent: bool = Query(False),
    photos: List[UploadFile] = File(default=[]),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report a lost item (photo optional). Triggers DetectiveAgent matching."""
    dt = _parse_timestamp(timestamp)
    item = Item(
        user_id=user.id,
        type="lost",
        status="Reported",
        title=title.strip(),
        description=description.strip(),
        category=category.lower().strip(),
        distinguishing_marks=distinguishing_marks,
        lat=lat,
        lng=lng,
        radius_meters=max(50, min(50000, radius_meters)),
        location_text=location_text.strip(),
        timestamp=dt,
        contact_preference=contact_preference,
        hidden_details={"owner_notes": hidden_notes} if hidden_notes else {},
        retention_expires_at=datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS),
    )
    db.add(item)
    await db.flush()

    image_paths: List[str] = []
    for photo in photos[:5]:
        if photo.filename:
            fpath, pub_url, mime, size_b, redacted = await save_uploaded_image(
                photo, category=category
            )
            image_paths.append(fpath)
            db.add(
                ItemImage(
                    item_id=item.id,
                    file_path=fpath,
                    public_url=pub_url,
                    mime_type=mime,
                    size_bytes=size_b,
                    privacy_redacted=redacted,
                )
            )

    await db.commit()

    if sync_agent:
        agent = DetectiveAgent(db)
        await agent.process_new_item(item, image_paths=image_paths, hidden_notes=hidden_notes)
    else:
        background_tasks.add_task(
            _run_detective_background, item.id, image_paths, hidden_notes
        )

    res = await db.execute(
        select(Item).options(selectinload(Item.images)).where(Item.id == item.id)
    )
    return ItemOwnerView.model_validate(res.scalar_one())


@router.post("/found", response_model=ItemOwnerView, status_code=status.HTTP_201_CREATED)
async def report_found_item(
    background_tasks: BackgroundTasks,
    title: str = Form(..., min_length=2, max_length=200),
    description: str = Form(..., min_length=5),
    category: str = Form("other"),
    timestamp: Optional[str] = Form(None),
    lat: float = Form(...),
    lng: float = Form(...),
    location_text: str = Form(..., min_length=2, max_length=255),
    custody_location: str = Form("finder_holds"),
    distinguishing_marks: Optional[str] = Form(None),
    hidden_notes: Optional[str] = Form(None),
    redact_sensitive: bool = Form(False),
    sync_agent: bool = Query(False),
    photos: List[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report a found item (photo required). Triggers DetectiveAgent matching."""
    valid_photos = [p for p in photos if p.filename]
    if not valid_photos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one photo is required when reporting a found item.",
        )

    dt = _parse_timestamp(timestamp)
    item = Item(
        user_id=user.id,
        type="found",
        status="Reported",
        title=title.strip(),
        description=description.strip(),
        category=category.lower().strip(),
        distinguishing_marks=distinguishing_marks,
        custody_location=custody_location,
        lat=lat,
        lng=lng,
        radius_meters=250,
        location_text=location_text.strip(),
        timestamp=dt,
        hidden_details={"finder_notes": hidden_notes} if hidden_notes else {},
        retention_expires_at=datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS),
    )
    db.add(item)
    await db.flush()

    image_paths: List[str] = []
    for photo in valid_photos[:5]:
        fpath, pub_url, mime, size_b, redacted = await save_uploaded_image(
            photo, category=category, redact_sensitive_regions=redact_sensitive
        )
        image_paths.append(fpath)
        db.add(
            ItemImage(
                item_id=item.id,
                file_path=fpath,
                public_url=pub_url,
                mime_type=mime,
                size_bytes=size_b,
                privacy_redacted=redacted,
            )
        )

    await db.commit()

    if sync_agent:
        agent = DetectiveAgent(db)
        await agent.process_new_item(item, image_paths=image_paths, hidden_notes=hidden_notes)
    else:
        background_tasks.add_task(
            _run_detective_background, item.id, image_paths, hidden_notes
        )

    res = await db.execute(
        select(Item).options(selectinload(Item.images)).where(Item.id == item.id)
    )
    return ItemOwnerView.model_validate(res.scalar_one())


@router.get("", response_model=List[ItemPublic])
async def list_items(
    type: Optional[str] = Query(None, pattern="^(lost|found)$"),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    q: Optional[str] = Query(None),
    mine: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: Optional[User] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """List lost/found items with filters. Never returns hidden_details."""
    stmt = (
        select(Item)
        .options(selectinload(Item.images))
        .where(Item.status != "Archived")
        .order_by(Item.created_at.desc())
    )
    if type:
        stmt = stmt.where(Item.type == type)
    if category and category != "all":
        stmt = stmt.where(Item.category == category.lower())
    if status_filter:
        stmt = stmt.where(Item.status == status_filter)
    if mine:
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Login required to filter by your own items.",
            )
        stmt = stmt.where(Item.user_id == user.id)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Item.title.ilike(like_q),
                Item.description.ilike(like_q),
                Item.location_text.ilike(like_q),
            )
        )

    stmt = stmt.limit(limit).offset(offset)
    res = await db.execute(stmt)
    return [ItemPublic.model_validate(it) for it in res.scalars().all()]


@router.get("/{item_id}", response_model=ItemOwnerView | ItemPublic)
async def get_item(
    item_id: str,
    user: Optional[User] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Item).options(selectinload(Item.images)).where(Item.id == item_id)
    )
    item = res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")

    if user and (user.id == item.user_id or user.role == "admin"):
        return ItemOwnerView.model_validate(item)
    return ItemPublic.model_validate(item)


@router.get("/{item_id}/matches", response_model=List[MatchPublic])
async def get_item_matches(
    item_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get ranked matches for an item (owner or admin only)."""
    item_res = await db.execute(select(Item).where(Item.id == item_id))
    item = item_res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    if user.role != "admin" and item.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the item reporter or admin can view its matches.",
        )

    stmt = (
        select(Match)
        .options(
            selectinload(Match.lost_item).selectinload(Item.images),
            selectinload(Match.found_item).selectinload(Item.images),
        )
        .where(or_(Match.lost_id == item_id, Match.found_id == item_id))
        .order_by(Match.score.desc())
    )
    res = await db.execute(stmt)
    return [MatchPublic.model_validate(m) for m in res.scalars().all()]


@router.post("/abuse-report", status_code=status.HTTP_201_CREATED)
async def report_abuse(
    payload: AbuseReportCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = AbuseReport(
        reporter_id=user.id,
        target_item_id=payload.target_item_id,
        target_match_id=payload.target_match_id,
        reason=payload.reason,
    )
    db.add(report)
    await db.commit()
    return {"status": "submitted", "report_id": report.id}

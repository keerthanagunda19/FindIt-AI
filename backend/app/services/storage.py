"""Image upload validation, EXIF stripping, privacy redaction, and local storage."""

import io
import os
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageFilter, ImageOps

from app.core.config import get_settings

settings = get_settings()

SENSITIVE_CATEGORIES = {"id_card", "passport", "wallet", "credit_card", "keys"}


def _ensure_upload_dir() -> Path:
    path = Path(settings.UPLOAD_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_uploaded_image(
    upload: UploadFile,
    category: str = "other",
    redact_sensitive_regions: bool = False,
) -> Tuple[str, str, str, int, bool]:
    """
    Validate, strip EXIF, optionally blur sensitive regions (for IDs/cards/faces),
    and store image on local disk.

    Returns: (file_path, public_url, mime_type, size_bytes, privacy_redacted)
    """
    content_type = (upload.content_type or "").lower()
    if content_type not in settings.ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{content_type}'. Allowed: {settings.ALLOWED_IMAGE_TYPES}",
        )

    raw_bytes = await upload.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds max size of {settings.MAX_UPLOAD_MB} MB.",
        )

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file.",
        ) from exc

    # Convert to RGB for consistent JPEG/PNG saving & strip EXIF by saving fresh image
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    # Resize overly large images while keeping aspect ratio
    img.thumbnail((1600, 1600))

    privacy_redacted = False
    should_redact = redact_sensitive_regions or (category.lower() in {"id_card", "passport"})
    if should_redact:
        # Blur lower-center region where ID numbers / card numbers / faces commonly appear
        w, h = img.size
        box = (int(w * 0.12), int(h * 0.35), int(w * 0.88), int(h * 0.85))
        region = img.crop(box).filter(ImageFilter.GaussianBlur(radius=14))
        img.paste(region, box)
        privacy_redacted = True

    upload_dir = _ensure_upload_dir()
    ext = "png" if content_type == "image/png" else "jpg"
    filename = f"{uuid.uuid4().hex}.{ext}"
    dest = upload_dir / filename

    out_buf = io.BytesIO()
    if ext == "png":
        img.save(out_buf, format="PNG", optimize=True)
    else:
        if img.mode == "RGBA":
            img = img.convert("RGB")
        img.save(out_buf, format="JPEG", quality=88, optimize=True)

    data = out_buf.getvalue()
    with open(dest, "wb") as f:
        f.write(data)

    public_url = f"/uploads/{filename}"
    return str(dest), public_url, content_type, len(data), privacy_redacted

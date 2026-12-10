"""AI Item Understanding: Claude Vision API with deterministic local fallback."""

import base64
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from app.core.config import get_settings

settings = get_settings()

BRANDS = [
    "apple", "iphone", "ipad", "macbook", "airpods", "samsung", "galaxy", "google", "pixel",
    "sony", "bose", "jbl", "dell", "hp", "lenovo", "thinkpad", "asus", "nike", "adidas",
    "herschel", "fjallraven", "jansport", "north face", "patagonia", "fossil", "coach",
    "bellroy", "ridge", "samsonite", "ray-ban", "oakley", "hydro flask", "yeti", "stanley",
    "casio", "seiko", "garmin", "fitbit", "tile", "airtag", "nintendo", "kindle",
]

COLORS = [
    "black", "white", "silver", "gray", "grey", "space gray", "blue", "navy", "red",
    "maroon", "green", "olive", "brown", "tan", "leather", "beige", "yellow", "gold",
    "orange", "pink", "purple", "teal", "clear", "transparent",
]

MATERIALS = [
    "leather", "faux leather", "metal", "aluminum", "stainless steel", "plastic",
    "silicone", "fabric", "canvas", "nylon", "polyester", "glass", "wood", "rubber",
]

CATEGORY_KEYWORDS = {
    "phone": ["phone", "iphone", "smartphone", "galaxy", "pixel", "mobile", "cellphone"],
    "wallet": ["wallet", "billfold", "cardholder", "purse", "money clip"],
    "bag": ["bag", "backpack", "rucksack", "tote", "duffel", "briefcase", "messenger", "satchel"],
    "keys": ["key", "keys", "keychain", "fob", "car key", "lanyard"],
    "id_card": ["id", "id card", "student id", "badge", "driver license", "passport", "permit"],
    "laptop": ["laptop", "macbook", "thinkpad", "chromebook", "notebook", "ipad", "tablet"],
    "electronics": ["airpods", "earbuds", "headphones", "charger", "powerbank", "camera", "kindle"],
    "accessories": ["glasses", "sunglasses", "watch", "umbrella", "bottle", "hydro flask", "ring"],
}


def _dominant_color_from_image(image_path: str) -> Optional[str]:
    """Estimate dominant color name from an image file using Pillow."""
    try:
        with Image.open(image_path) as img:
            small = img.convert("RGB").resize((32, 32))
            pixels = list(small.getdata())
            r = sum(p[0] for p in pixels) / len(pixels)
            g = sum(p[1] for p in pixels) / len(pixels)
            b = sum(p[2] for p in pixels) / len(pixels)
    except Exception:
        return None

    if max(r, g, b) < 55:
        return "black"
    if min(r, g, b) > 205:
        return "white"
    if abs(r - g) < 20 and abs(g - b) < 20:
        return "silver" if r > 140 else "gray"
    if r > g + 35 and r > b + 35:
        return "brown" if g > 60 and r < 160 else "red"
    if b > r + 25 and b > g + 15:
        return "navy" if b < 130 else "blue"
    if g > r + 20 and g > b + 20:
        return "green"
    if r > 140 and g > 90 and b < 80:
        return "brown"
    return None


def _extract_local(
    image_paths: List[str],
    text: str,
    category_hint: Optional[str] = None,
    hidden_notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministic NLP + image-color fallback for attribute & hidden-detail extraction."""
    combined = f"{text} {hidden_notes or ''}".lower()

    # Category
    category = (category_hint or "other").lower()
    if category == "other" or not category_hint:
        for cat, kws in CATEGORY_KEYWORDS.items():
            if any(kw in combined for kw in kws):
                category = cat
                break

    # Brand
    brand = None
    for b in BRANDS:
        if re.search(rf"\b{re.escape(b)}\b", combined):
            brand = "Apple" if b in {"iphone", "ipad", "macbook", "airpods"} else b.title()
            break

    # Color
    color = None
    for c in COLORS:
        if re.search(rf"\b{re.escape(c)}\b", combined):
            color = "gray" if c == "grey" else c
            break
    if not color and image_paths:
        color = _dominant_color_from_image(image_paths[0])

    # Material
    material = None
    for m in MATERIALS:
        if m in combined:
            material = m
            break

    # Condition
    condition = "used"
    if any(w in combined for w in ["brand new", "mint", "new"]):
        condition = "like_new"
    elif any(w in combined for w in ["cracked", "scratched", "worn", "torn", "damaged", "dent"]):
        condition = "worn_or_damaged"

    # Unique marks
    marks: List[str] = []
    mark_patterns = [
        r"(sticker[^.,;]*)",
        r"(scratch[^.,;]*)",
        r"(crack[^.,;]*)",
        r"(engrav[^.,;]*)",
        r"(keychain[^.,;]*)",
        r"(monogram[^.,;]*)",
        r"(initials?[^.,;]*)",
        r"(case[^.,;]*)",
    ]
    for pat in mark_patterns:
        for m in re.finditer(pat, combined):
            marks.append(m.group(1).strip())

    # Hidden details (serial numbers, contents, wallpaper, names)
    hidden_details: Dict[str, Any] = {}
    if hidden_notes and hidden_notes.strip():
        hidden_details["finder_notes"] = hidden_notes.strip()

    serial_match = re.search(r"(?:serial|sn|imei|id\s*#?)[:\s-]*([a-z0-9-]{4,})", combined)
    if serial_match:
        hidden_details["serial_or_id"] = serial_match.group(1).upper()

    wallpaper_match = re.search(r"(?:wallpaper|lock\s*screen)[:\s-]*([^.,;]+)", combined)
    if wallpaper_match:
        hidden_details["lock_screen_wallpaper"] = wallpaper_match.group(1).strip()

    inside_match = re.search(r"(?:inside|contains|pocket|contents)[:\s-]*([^.,;]+)", combined)
    if inside_match:
        hidden_details["contents"] = inside_match.group(1).strip()

    attributes = {
        "category": category,
        "brand": brand,
        "color": color,
        "material": material,
        "size": "standard",
        "condition": condition,
        "visible_text": [],
        "unique_marks": marks[:5],
    }

    return {
        "attributes": attributes,
        "hidden_details": hidden_details,
        "extraction_source": "local_heuristic",
    }


async def extract_item_attributes(
    image_paths: List[str],
    text: str,
    category_hint: Optional[str] = None,
    hidden_notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extract structured attributes and private hidden details from images and text.
    Uses Claude Vision API when ANTHROPIC_API_KEY is configured; otherwise uses local extraction.
    """
    if not settings.ANTHROPIC_API_KEY:
        return _extract_local(image_paths, text, category_hint, hidden_notes)

    try:
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        content_blocks: List[Dict[str, Any]] = []

        for path in image_paths[:3]:
            p = Path(path)
            if p.exists():
                ext = p.suffix.lower().lstrip(".")
                media_type = "image/png" if ext == "png" else "image/jpeg"
                b64 = base64.standard_b64encode(p.read_bytes()).decode("utf-8")
                content_blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": b64,
                        },
                    }
                )

        prompt = (
            "You are an expert Lost & Found Detective AI. Analyze the item photo(s) and report text.\n"
            f"Report description: {text}\n"
            f"Category hint: {category_hint or 'none'}\n"
            f"Private finder/owner notes: {hidden_notes or 'none'}\n\n"
            "Return ONLY valid JSON with two keys:\n"
            '1. "attributes": {"category": str, "brand": str|null, "color": str|null, '
            '"material": str|null, "size": str|null, "condition": str|null, '
            '"visible_text": [str], "unique_marks": [str]}\n'
            '2. "hidden_details": object containing sensitive or non-public verification clues '
            "(serial numbers, names on IDs, lock-screen wallpaper, pocket contents, exact markings)."
        )
        content_blocks.append({"type": "text", "text": prompt})

        resp = await client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=700,
            messages=[{"role": "user", "content": content_blocks}],
        )
        raw_text = resp.content[0].text.strip()
        # Extract JSON block if wrapped in markdown fences
        json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        parsed = json.loads(json_match.group(0) if json_match else raw_text)
        return {
            "attributes": parsed.get("attributes", {}),
            "hidden_details": parsed.get("hidden_details", {}),
            "extraction_source": "claude_vision",
        }
    except Exception:
        return _extract_local(image_paths, text, category_hint, hidden_notes)

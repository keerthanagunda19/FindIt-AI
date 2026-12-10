"""Smart Matching Engine: multi-modal scoring, configurable weights, and explanations."""

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.embeddings import cosine_similarity

settings = get_settings()


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in meters between two lat/lng coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _attribute_similarity(
    attrs_a: Dict[str, Any],
    attrs_b: Dict[str, Any],
    cat_a: str,
    cat_b: str,
) -> tuple[float, List[str]]:
    """Compare structured attributes (category, brand, color, material)."""
    reasons: List[str] = []
    score = 0.0

    # Category (0.45)
    c_a = (attrs_a.get("category") or cat_a or "other").lower()
    c_b = (attrs_b.get("category") or cat_b or "other").lower()
    if c_a == c_b and c_a != "other":
        score += 0.45
        reasons.append(f"same category ({c_a})")
    elif c_a == "other" or c_b == "other":
        score += 0.15

    # Brand (0.30)
    b_a = (attrs_a.get("brand") or "").lower().strip()
    b_b = (attrs_b.get("brand") or "").lower().strip()
    if b_a and b_b:
        if b_a == b_b:
            score += 0.30
            reasons.append(f"same brand ({attrs_a.get('brand')})")
        elif b_a in b_b or b_b in b_a:
            score += 0.18
            reasons.append("similar brand")
    else:
        score += 0.10  # Neutral when brand not specified

    # Color (0.25)
    col_a = (attrs_a.get("color") or "").lower().strip()
    col_b = (attrs_b.get("color") or "").lower().strip()
    if col_a and col_b:
        if col_a == col_b:
            score += 0.25
            reasons.append(f"matching color ({col_a})")
        elif col_a in col_b or col_b in col_a:
            score += 0.15
            reasons.append("similar color")
    else:
        score += 0.08

    return min(1.0, score), reasons


def _time_plausibility(lost_ts: datetime, found_ts: datetime) -> tuple[float, str, float]:
    """
    Score time plausibility: found item should appear after lost item (within tolerance).
    Returns (score_0_to_1, explanation_fragment, hours_delta).
    """
    l_dt = _ensure_utc(lost_ts)
    f_dt = _ensure_utc(found_ts)
    hours_delta = (f_dt - l_dt).total_seconds() / 3600.0

    # Found more than 4 hours BEFORE it was reported lost -> implausible
    if hours_delta < -4.0:
        return 0.05, "found before reported lost time", hours_delta

    # Within 0 to 4 hours before (clock skew / approximate memory)
    if hours_delta < 0:
        return 0.85, "found around the same time", hours_delta

    # Exponential decay over 14 days (336 hours)
    score = math.exp(-hours_delta / 168.0)
    if hours_delta < 1.0:
        mins = max(1, int(round(hours_delta * 60)))
        desc = f"{mins} min later"
    elif hours_delta < 48.0:
        hrs = int(round(hours_delta))
        desc = f"{hrs} hour{'s' if hrs != 1 else ''} later"
    else:
        days = int(round(hours_delta / 24.0))
        desc = f"{days} day{'s' if days != 1 else ''} later"

    return max(0.05, min(1.0, score)), desc, hours_delta


def _location_proximity(
    lat_a: float,
    lng_a: float,
    lat_b: float,
    lng_b: float,
    radius_meters: int = 500,
) -> tuple[float, str, float]:
    """
    Score location proximity with smooth distance decay.
    Returns (score_0_to_1, explanation_fragment, distance_meters).
    """
    dist = haversine_meters(lat_a, lng_a, lat_b, lng_b)
    scale = max(radius_meters * 2.0, 1000.0)
    score = math.exp(-dist / scale)

    if dist < 1000:
        desc = f"found {int(round(dist))} m from where lost"
    else:
        desc = f"found {dist / 1000.0:.1f} km from where lost"

    return max(0.0, min(1.0, score)), desc, dist


def compute_match_score(
    lost_item: Any,
    found_item: Any,
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Compute a 0-100 match score between a lost item and a found item,
    with full sub-score breakdown and natural-language explanation.
    """
    w = weights or settings.matching_weights
    total_w = sum(w.values()) or 1.0
    w = {k: v / total_w for k, v in w.items()}

    img_sim = cosine_similarity(
        getattr(lost_item, "image_embedding", None),
        getattr(found_item, "image_embedding", None),
    )
    txt_sim = cosine_similarity(
        getattr(lost_item, "text_embedding", None),
        getattr(found_item, "text_embedding", None),
    )
    attr_sim, attr_reasons = _attribute_similarity(
        getattr(lost_item, "attributes_json", {}) or {},
        getattr(found_item, "attributes_json", {}) or {},
        getattr(lost_item, "category", "other"),
        getattr(found_item, "category", "other"),
    )
    time_sim, time_desc, hours_delta = _time_plausibility(
        lost_item.timestamp, found_item.timestamp
    )
    loc_sim, loc_desc, dist_m = _location_proximity(
        lost_item.lat,
        lost_item.lng,
        found_item.lat,
        found_item.lng,
        getattr(lost_item, "radius_meters", 500) or 500,
    )

    weighted = (
        w.get("image", 0.25) * img_sim
        + w.get("text", 0.30) * txt_sim
        + w.get("attribute", 0.20) * attr_sim
        + w.get("time", 0.10) * time_sim
        + w.get("location", 0.15) * loc_sim
    )
    score = round(weighted * 100.0, 1)

    reasons = list(attr_reasons)
    if txt_sim >= 0.45:
        reasons.append("strong description similarity")
    if img_sim >= 0.60:
        reasons.append("high visual similarity")
    reasons.extend([loc_desc, time_desc])

    explanation_text = ", ".join(reasons)
    if explanation_text:
        explanation_text = explanation_text[0].upper() + explanation_text[1:]

    return {
        "score": score,
        "breakdown": {
            "image_similarity": round(img_sim * 100, 1),
            "text_similarity": round(txt_sim * 100, 1),
            "attribute_agreement": round(attr_sim * 100, 1),
            "time_plausibility": round(time_sim * 100, 1),
            "location_proximity": round(loc_sim * 100, 1),
            "distance_meters": round(dist_m, 1),
            "hours_delta": round(hours_delta, 2),
        },
        "explanation": explanation_text,
    }

"""Unit tests for the Smart Matching Engine."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.embeddings import generate_image_embedding, generate_text_embedding
from app.services.matching import compute_match_score, haversine_meters


def _make_item(
    *,
    item_type: str,
    title: str,
    description: str,
    category: str,
    brand: str,
    color: str,
    lat: float,
    lng: float,
    ts: datetime,
):
    text = f"{title} {description} {brand} {color}"
    return SimpleNamespace(
        id=f"{item_type}_1",
        type=item_type,
        title=title,
        description=description,
        category=category,
        attributes_json={"category": category, "brand": brand, "color": color},
        text_embedding=generate_text_embedding(text),
        image_embedding=generate_image_embedding([], fallback_text=text),
        lat=lat,
        lng=lng,
        radius_meters=500,
        timestamp=ts,
    )


def test_haversine_distance():
    d = haversine_meters(37.7752, -122.4189, 37.7752, -122.4189)
    assert d == 0.0
    d2 = haversine_meters(37.7752, -122.4189, 37.7772, -122.4189)
    assert 200 < d2 < 250


def test_matching_scores_true_pair_higher_than_mismatch():
    now = datetime.now(timezone.utc)
    lost_wallet = _make_item(
        item_type="lost",
        title="Brown Bellroy Leather Wallet",
        description="Lost my brown Bellroy leather wallet near Main Library",
        category="wallet",
        brand="Bellroy",
        color="brown",
        lat=37.7752,
        lng=-122.4189,
        ts=now - timedelta(hours=2),
    )
    found_wallet = _make_item(
        item_type="found",
        title="Found Brown Bellroy Wallet",
        description="Found brown leather Bellroy wallet at Main Library",
        category="wallet",
        brand="Bellroy",
        color="brown",
        lat=37.7754,
        lng=-122.4187,
        ts=now,
    )
    found_phone = _make_item(
        item_type="found",
        title="Found Black Samsung Phone",
        description="Found black Galaxy phone at Transit Hub",
        category="phone",
        brand="Samsung",
        color="black",
        lat=37.7900,
        lng=-122.4400,
        ts=now - timedelta(days=5),  # found 5 days before lost -> implausible
    )

    good_res = compute_match_score(lost_wallet, found_wallet)
    bad_res = compute_match_score(lost_wallet, found_phone)

    assert good_res["score"] > 75.0
    assert bad_res["score"] < 35.0
    assert good_res["score"] > bad_res["score"]
    assert "Bellroy" in good_res["explanation"]
    assert "found" in good_res["explanation"].lower()


def test_configurable_weights_change_score():
    now = datetime.now(timezone.utc)
    lost = _make_item(
        item_type="lost",
        title="Wallet",
        description="Brown wallet",
        category="wallet",
        brand="Fossil",
        color="brown",
        lat=37.7752,
        lng=-122.4189,
        ts=now - timedelta(hours=1),
    )
    found_far = _make_item(
        item_type="found",
        title="Wallet",
        description="Brown wallet",
        category="wallet",
        brand="Fossil",
        color="brown",
        lat=37.8500,
        lng=-122.5000,
        ts=now,
    )

    loc_heavy = compute_match_score(
        lost,
        found_far,
        weights={"image": 0.1, "text": 0.1, "attribute": 0.1, "time": 0.1, "location": 0.6},
    )
    text_heavy = compute_match_score(
        lost,
        found_far,
        weights={"image": 0.2, "text": 0.5, "attribute": 0.2, "time": 0.05, "location": 0.05},
    )
    assert text_heavy["score"] > loc_heavy["score"]

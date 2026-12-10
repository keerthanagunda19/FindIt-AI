"""End-to-end demo script: Lost Wallet -> Found Wallet -> Agent Match -> Verify -> Notify -> Handover."""

import asyncio
import io
from datetime import datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.main import app


def _make_dummy_wallet_image() -> bytes:
    img = Image.new("RGB", (200, 200), color=(110, 65, 35))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


async def run_demo() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Register Owner & Finder
        owner_reg = await client.post(
            "/auth/register",
            json={
                "email": "demo_owner@example.com",
                "name": "Demo Owner",
                "password": "password123",
                "consent_accepted": True,
            },
        )
        if owner_reg.status_code == 409:
            owner_reg = await client.post(
                "/auth/login",
                json={"email": "demo_owner@example.com", "password": "password123"},
            )
        owner_token = owner_reg.json()["access_token"]

        finder_reg = await client.post(
            "/auth/register",
            json={
                "email": "demo_finder@example.com",
                "name": "Demo Finder",
                "password": "password123",
                "consent_accepted": True,
            },
        )
        if finder_reg.status_code == 409:
            finder_reg = await client.post(
                "/auth/login",
                json={"email": "demo_finder@example.com", "password": "password123"},
            )
        finder_token = finder_reg.json()["access_token"]

        # 2. Owner reports lost wallet
        now = datetime.now(timezone.utc)
        lost_res = await client.post(
            "/items/lost?sync_agent=true",
            headers={"Authorization": f"Bearer {owner_token}"},
            data={
                "title": "Brown Bellroy Leather Wallet",
                "description": "Lost my brown leather Bellroy wallet near Main Library.",
                "category": "wallet",
                "timestamp": (now - timedelta(hours=2)).isoformat(),
                "lat": "37.7752",
                "lng": "-122.4189",
                "radius_meters": "500",
                "location_text": "Main Library",
            },
        )
        lost_item = lost_res.json()
        print(f"[1] Lost wallet reported: {lost_item['id']}")

        # 3. Finder reports found wallet with photo + hidden details
        found_res = await client.post(
            "/items/found?sync_agent=true",
            headers={"Authorization": f"Bearer {finder_token}"},
            data={
                "title": "Found Brown Bellroy Wallet",
                "description": "Found a brown leather Bellroy wallet on 2nd floor table.",
                "category": "wallet",
                "timestamp": now.isoformat(),
                "lat": "37.7755",
                "lng": "-122.4186",
                "location_text": "Main Library",
                "custody_location": "security_desk",
                "hidden_notes": "Inside: Chase Visa card and Campus Gym membership card",
            },
            files={"photos": ("wallet.jpg", _make_dummy_wallet_image(), "image/jpeg")},
        )
        found_item = found_res.json()
        print(f"[2] Found wallet reported: {found_item['id']}")

        # 4. Check autonomous DetectiveAgent matches
        matches_res = await client.get(
            f"/items/{lost_item['id']}/matches",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        matches = matches_res.json()
        match = matches[0]
        print(f"[3] Agent matched! Score={match['score']}% | Reason: {match['explanation']}")

        # 5. Start & complete ownership verification
        v_start = await client.post(
            f"/matches/{match['id']}/verify/start",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        questions = v_start.json()["questions"]
        print(f"[4] Verification started with {len(questions)} questions.")

        answers = [
            {"question_id": q["id"], "answer": "Chase Visa card and Campus Gym membership card"}
            for q in questions
        ]
        v_ans = await client.post(
            f"/matches/{match['id']}/verify/answer",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"answers": answers},
        )
        print(f"[5] Verification result: {v_ans.json()}")

        # 6. Schedule safe handover
        ho_res = await client.post(
            f"/matches/{match['id']}/handover",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={
                "location_name": "Main Library Security Desk",
                "location_address": "Ground Floor Lobby",
                "scheduled_time": (now + timedelta(hours=24)).isoformat(),
                "custody_type": "security_desk",
                "consent_share_contact": True,
            },
        )
        print(f"[6] Handover scheduled: {ho_res.json()['status']} at {ho_res.json()['location_name']}")


if __name__ == "__main__":
    asyncio.run(run_demo())

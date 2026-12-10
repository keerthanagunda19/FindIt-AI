"""Seed 32 realistic lost/found item pairs, run DetectiveAgent, and evaluate Precision@3."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.agent.detective import DetectiveAgent
from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password
from app.models.models import Item, User
from app.services.matching import compute_match_score

SEED_PAIRS = [
    ("Brown Bellroy Leather Wallet", "wallet", "Bellroy", "brown", "leather", "Main Library", 37.7752, -122.4189, "Inside: Chase Visa, Campus Gym card"),
    ("Black iPhone 15 Pro", "phone", "Apple", "black", "glass", "Student Union", 37.7765, -122.4172, "Wallpaper: Golden Retriever on beach"),
    ("Silver MacBook Air 13-inch", "laptop", "Apple", "silver", "aluminum", "Science Building", 37.7774, -122.4158, "Serial ends in 9K2P, NASA sticker inside lid"),
    ("Navy Herschel Little America Backpack", "bag", "Herschel", "navy", "canvas", "Central Transit Hub", 37.7741, -122.4205, "Inside front pocket: blue graphing calculator"),
    ("Toyota Car Key Fob with Red Lanyard", "keys", "Toyota", "black", "plastic", "Campus Cafe", 37.7736, -122.4178, "Small brass mailbox key attached"),
    ("White Apple AirPods Pro Case", "electronics", "Apple", "white", "plastic", "Main Library", 37.7753, -122.4187, "Engraved initials J.M. on back"),
    ("Blue Hydro Flask 32oz Bottle", "accessories", "Hydro Flask", "blue", "stainless steel", "Student Union", 37.7764, -122.4171, "National Parks stickers on bottom"),
    ("Black Ray-Ban Wayfarer Sunglasses", "accessories", "Ray-Ban", "black", "plastic", "Campus Cafe", 37.7738, -122.4180, "Slight scratch on right temple"),
    ("Student ID Card - Engineering Dept", "id_card", "Campus", "white", "plastic", "Science Building", 37.7772, -122.4160, "ID #44821, name Alice Chen"),
    ("Space Gray iPad Air with Apple Pencil", "laptop", "Apple", "gray", "aluminum", "Main Library", 37.7751, -122.4190, "Wallpaper: mountain sunset"),
    ("Black Sony WH-1000XM5 Headphones", "electronics", "Sony", "black", "plastic", "Central Transit Hub", 37.7740, -122.4202, "Zippered case has spare aux cable"),
    ("Tan Coach Cardholder Wallet", "wallet", "Coach", "tan", "leather", "Campus Cafe", 37.7735, -122.4175, "Contains metro transit pass"),
    ("Green Fjallraven Kanken Backpack", "bag", "Fjallraven", "green", "canvas", "Student Union", 37.7766, -122.4174, "Enamel frog pin on strap"),
    ("Samsung Galaxy S24 Ultra", "phone", "Samsung", "silver", "glass", "Central Transit Hub", 37.7743, -122.4207, "Wallpaper: abstract blue waves"),
    ("Black Lenovo ThinkPad X1 Carbon", "laptop", "Lenovo", "black", "aluminum", "Science Building", 37.7775, -122.4156, "Asset tag #8821 on bottom"),
    ("Brown Fossil Bi-fold Wallet", "wallet", "Fossil", "brown", "leather", "Central Transit Hub", 37.7742, -122.4204, "Contains library card and $20 bill"),
    ("Red Nike Duffel Gym Bag", "bag", "Nike", "red", "nylon", "Student Union", 37.7762, -122.4170, "Inside: white running shoes size 10"),
    ("Silver Garmin Forerunner Watch", "accessories", "Garmin", "silver", "silicone", "Campus Cafe", 37.7737, -122.4177, "Crack near 12 o'clock bezel"),
    ("House Keys on Blue Carabiner", "keys", "Schlage", "silver", "metal", "Main Library", 37.7754, -122.4188, "3 brass keys + gym tag"),
    ("Black Ridge Metal Wallet", "wallet", "Ridge", "black", "aluminum", "Science Building", 37.7771, -122.4159, "Contains Amex Gold card"),
    ("Clear Kindle Paperwhite E-Reader", "electronics", "Amazon", "black", "plastic", "Main Library", 37.7750, -122.4191, "Floral sticker under clear case"),
    ("Maroon Jansport Backpack", "bag", "Jansport", "maroon", "polyester", "Campus Cafe", 37.7739, -122.4179, "Inside: spiral notebook labeled CS101"),
    ("Blue Google Pixel 8 Phone", "phone", "Google", "blue", "glass", "Science Building", 37.7773, -122.4157, "Wallpaper: black cat photo"),
    ("Black Bose QuietComfort Earbuds", "electronics", "Bose", "black", "plastic", "Central Transit Hub", 37.7744, -122.4201, "Red silicone carabiner on case"),
    ("Silver Seiko Analog Watch", "accessories", "Seiko", "silver", "stainless steel", "Student Union", 37.7763, -122.4173, "Engraved 2024 on caseback"),
    ("Gray Samsonite Laptop Briefcase", "bag", "Samsonite", "gray", "nylon", "Central Transit Hub", 37.7740, -122.4206, "Inside: USB-C hub and passport"),
    ("Pink Stanley Tumbler 40oz", "accessories", "Stanley", "pink", "stainless steel", "Student Union", 37.7767, -122.4175, "Dent on lower right side"),
    ("Black Dell XPS 15 Laptop", "laptop", "Dell", "black", "aluminum", "Main Library", 37.7755, -122.4186, "Linux penguin sticker on corner"),
    ("Olive North Face Borealis Pack", "bag", "North Face", "olive", "nylon", "Science Building", 37.7770, -122.4161, "Contains yellow umbrella"),
    ("Passport in Navy Travel Holder", "id_card", "Passport", "navy", "leather", "Central Transit Hub", 37.7742, -122.4203, "Last 4 digits 7719"),
    ("Gold Apple Watch Series 9", "accessories", "Apple", "gold", "aluminum", "Campus Cafe", 37.7736, -122.4176, "Starlight sport loop band"),
    ("Honda Key Fob with Leather Tag", "keys", "Honda", "black", "leather", "Main Library", 37.7752, -122.4185, "Initials R.K. stamped on tag"),
]


async def seed() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        existing = await db.execute(select(User).where(User.email == "alice@campus.edu"))
        if existing.scalar_one_or_none():
            print("Database already seeded.")
            return

        alice = User(
            email="alice@campus.edu",
            name="Alice Chen",
            password_hash=hash_password("password123"),
            role="user",
        )
        bob = User(
            email="bob@campus.edu",
            name="Bob Patel",
            password_hash=hash_password("password123"),
            role="user",
        )
        admin = User(
            email="admin@findit.ai",
            name="Detective Staff",
            password_hash=hash_password("admin123"),
            role="admin",
        )
        db.add_all([alice, bob, admin])
        await db.flush()

        now = datetime.now(timezone.utc)
        agent = DetectiveAgent(db)
        lost_items = []
        found_items = []

        for idx, (title, cat, brand, color, mat, loc, lat, lng, secret) in enumerate(SEED_PAIRS):
            lost_ts = now - timedelta(hours=48 - idx)
            found_ts = lost_ts + timedelta(hours=2)

            lost_item = Item(
                user_id=alice.id,
                type="lost",
                status="Reported",
                title=title,
                description=f"Lost my {color} {brand} {cat} made of {mat} near {loc}.",
                category=cat,
                distinguishing_marks=f"{color} {brand}",
                lat=lat,
                lng=lng,
                radius_meters=500,
                location_text=loc,
                timestamp=lost_ts,
            )
            found_item = Item(
                user_id=bob.id,
                type="found",
                status="Reported",
                title=f"Found {color.title()} {brand} {cat.replace('_', ' ').title()}",
                description=f"Found a {color} {mat} {brand} {cat} at {loc}.",
                category=cat,
                custody_location="security_desk",
                lat=lat + 0.0005,
                lng=lng - 0.0004,
                radius_meters=250,
                location_text=loc,
                timestamp=found_ts,
                hidden_details={"finder_notes": secret},
            )
            db.add_all([lost_item, found_item])
            await db.flush()

            await agent.process_new_item(lost_item, image_paths=[])
            await agent.process_new_item(found_item, image_paths=[], hidden_notes=secret)
            lost_items.append(lost_item)
            found_items.append(found_item)

        # Evaluate Precision@3 across all 32 ground-truth pairs
        hits_at_3 = 0
        for i, l_item in enumerate(lost_items):
            target_found_id = found_items[i].id
            scored = [
                (f_item.id, compute_match_score(l_item, f_item)["score"])
                for f_item in found_items
            ]
            scored.sort(key=lambda x: x[1], reverse=True)
            top3_ids = [x[0] for x in scored[:3]]
            if target_found_id in top3_ids:
                hits_at_3 += 1

        precision_at_3 = hits_at_3 / len(lost_items) * 100.0
        print(f"Seeded {len(SEED_PAIRS)} lost/found pairs ({len(SEED_PAIRS)*2} items).")
        print(f"Evaluation Precision@3: {hits_at_3}/{len(lost_items)} ({precision_at_3:.1f}%)")


if __name__ == "__main__":
    asyncio.run(seed())

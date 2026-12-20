from __future__ import annotations

DEMO_MEMBERS = [
    {"sub": "demo:host", "displayName": "Aarav", "city": "Delhi", "isHost": True},
    {"sub": "demo:meera", "displayName": "Meera", "city": "Mumbai", "isHost": False},
    {"sub": "demo:kabir", "displayName": "Kabir", "city": "Bengaluru", "isHost": False},
    {"sub": "demo:ananya", "displayName": "Ananya", "city": "Pune", "isHost": False},
    {"sub": "demo:rohan", "displayName": "Rohan", "city": "Jaipur", "isHost": False},
    {"sub": "demo:isha", "displayName": "Isha", "city": "Hyderabad", "isHost": False},
]

DEMO_WISHLISTS = {
    "demo:meera": {
        "wishlistItems": [
            {
                "title": "Handmade ceramic mug",
                "priceInr": 450,
                "link": "https://example.com/ceramic-mug",
            },
            {"title": "Indie bookstore voucher", "priceInr": 500},
        ],
        "shippingNote": "Leave at the front desk if I am out.",
    },
    "demo:kabir": {
        "wishlistItems": [
            {"title": "Mechanical keyboard keycap set", "priceInr": 900},
            {"title": "Trail mix sampler box", "priceInr": 350},
        ],
        "shippingNote": "Please ship before Dec 20.",
    },
    "demo:rohan": {
        "wishlistItems": [
            {"title": "Rajasthani block-print notebook", "priceInr": 300},
        ],
        "shippingNote": "",
    },
}

DEMO_EXCLUSIONS = [
    ("demo:host", "demo:meera"),
    ("demo:meera", "demo:host"),
    ("demo:kabir", "demo:ananya"),
    ("demo:ananya", "demo:kabir"),
]

DEMO_HISTORY = {
    2024: {
        "demo:host": "demo:kabir",
        "demo:meera": "demo:ananya",
        "demo:kabir": "demo:rohan",
        "demo:ananya": "demo:isha",
        "demo:rohan": "demo:host",
        "demo:isha": "demo:meera",
    },
    2025: {
        "demo:host": "demo:ananya",
        "demo:meera": "demo:rohan",
        "demo:kabir": "demo:isha",
        "demo:ananya": "demo:host",
        "demo:rohan": "demo:meera",
        "demo:isha": "demo:kabir",
    },
}


def demo_personas() -> list[dict]:
    return [
        {
            "sub": m["sub"],
            "displayName": m["displayName"],
            "city": m["city"],
            "isHost": m["isHost"],
        }
        for m in DEMO_MEMBERS
    ]


def build_demo_session_items(session_id: str, now_iso: str, ttl: int) -> list[dict]:
    pk = f"DEMO#{session_id}"
    series_pk = f"DEMO_SERIES#{session_id}"
    items: list[dict] = []

    items.append(
        {
            "PK": pk,
            "SK": "META",
            "entity": "META",
            "sessionId": session_id,
            "name": "Winter Secret Santa (Demo)",
            "hostSub": "demo:host",
            "seriesId": session_id,
            "budgetInr": 1500,
            "shipByDate": "2026-12-24",
            "currency": "INR",
            "status": "OPEN",
            "drawVersion": 0,
            "banTwoCycles": False,
            "excludedYears": [],
            "memberCount": len(DEMO_MEMBERS),
            "boughtCount": 0,
            "createdAt": now_iso,
            "ttl": ttl,
        }
    )

    for member in DEMO_MEMBERS:
        wishlist = DEMO_WISHLISTS.get(member["sub"], {})
        items.append(
            {
                "PK": pk,
                "SK": f"MEMBER#{member['sub']}",
                "entity": "MEMBER",
                "sub": member["sub"],
                "displayName": member["displayName"],
                "city": member["city"],
                "isHost": member["isHost"],
                "status": "ACTIVE",
                "joinedAt": now_iso,
                "wishlistItems": wishlist.get("wishlistItems", []),
                "shippingNote": wishlist.get("shippingNote", ""),
                "addressLine": "",
                "updatedAt": now_iso,
                "ttl": ttl,
            }
        )

    for u, v in DEMO_EXCLUSIONS:
        items.append(
            {
                "PK": pk,
                "SK": f"EXCL#{u}#{v}",
                "entity": "EXCL",
                "fromSub": u,
                "toSub": v,
                "createdAt": now_iso,
                "ttl": ttl,
            }
        )

    for year, mapping in DEMO_HISTORY.items():
        for giver, receiver in mapping.items():
            items.append(
                {
                    "PK": series_pk,
                    "SK": f"HIST#{year}#{giver}",
                    "entity": "HIST",
                    "year": year,
                    "giverSub": giver,
                    "receiverSub": receiver,
                    "archivedFrom": "demo-seed",
                    "archivedAt": now_iso,
                    "ttl": ttl,
                }
            )

    return items

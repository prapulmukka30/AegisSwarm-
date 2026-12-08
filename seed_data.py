"""Pre-seeded demo dataset for PS 01: The Lost & Found Detective.

Generates 6 SVG item images in `/uploads` and seeds 6 realistic campus records
(4 Found, 2 Lost) + 3 initial weighted matches on first boot if `store.json`
does not exist, including a deliberate near-miss pair at the Library.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from agents import append_log

SVG_ASSETS: Dict[str, str] = {
    "seed_herschel_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg1" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0f172a"/><stop offset="100%" stop-color="#1e293b"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg1)"/>
  <path d="M95 36 C95 22, 145 22, 145 36" fill="none" stroke="#64748b" stroke-width="7" stroke-linecap="round"/>
  <rect x="70" y="38" width="100" height="114" rx="22" fill="#18181b" stroke="#38bdf8" stroke-width="2"/>
  <rect x="82" y="92" width="76" height="46" rx="10" fill="#27272a" stroke="#52525b" stroke-width="1.5"/>
  <rect x="96" y="42" width="10" height="52" rx="3" fill="#78350f"/>
  <rect x="134" y="42" width="10" height="52" rx="3" fill="#78350f"/>
  <rect x="108" y="64" width="24" height="14" rx="3" fill="#fafafa" opacity="0.9"/>
  <text x="120" y="74" font-family="monospace" font-size="7" font-weight="bold" fill="#09090b" text-anchor="middle">HERSCHEL</text>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#94a3b8" text-anchor="middle">Found • Library</text>
</svg>""",
    "seed_northface_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg2" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#111827"/><stop offset="100%" stop-color="#1f2937"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg2)"/>
  <path d="M98 34 C98 21, 142 21, 142 34" fill="none" stroke="#475569" stroke-width="7" stroke-linecap="round"/>
  <rect x="68" y="36" width="104" height="116" rx="24" fill="#111113" stroke="#a855f7" stroke-width="2"/>
  <path d="M74 62 Q120 76 166 62" fill="none" stroke="#38bdf8" stroke-width="1.5" opacity="0.5"/>
  <rect x="84" y="88" width="72" height="48" rx="12" fill="#1e293b" stroke="#475569" stroke-width="1.5"/>
  <text x="120" y="57" font-family="sans-serif" font-size="8" font-weight="bold" fill="#e2e8f0" text-anchor="middle">NORTH FACE</text>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#94a3b8" text-anchor="middle">Found • Library</text>
</svg>""",
    "seed_airpods_case.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg3" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0f172a"/><stop offset="100%" stop-color="#1e1b4b"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg3)"/>
  <rect x="74" y="42" width="92" height="92" rx="24" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2.5"/>
  <line x1="74" y1="74" x2="166" y2="74" stroke="#94a3b8" stroke-width="2"/>
  <rect x="104" y="70" width="32" height="5" rx="2.5" fill="#cbd5e1"/>
  <circle cx="120" cy="96" r="4" fill="#22c55e"/>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#94a3b8" text-anchor="middle">Found • Auditorium</text>
</svg>""",
    "seed_macbook_charger.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg4" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#09090b"/><stop offset="100%" stop-color="#1e293b"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg4)"/>
  <rect x="72" y="44" width="70" height="70" rx="12" fill="#e2e8f0" stroke="#94a3b8" stroke-width="2"/>
  <rect x="142" y="64" width="36" height="28" rx="5" fill="#475569" stroke="#94a3b8" stroke-width="1.5"/>
  <path d="M106 114 C106 142, 174 142, 174 114" fill="none" stroke="#cbd5e1" stroke-width="5" stroke-linecap="round"/>
  <rect x="166" y="106" width="16" height="10" rx="2" fill="#fb923c"/>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#94a3b8" text-anchor="middle">Found • Tech Block</text>
</svg>""",
    "seed_lost_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg5" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#2e1065"/><stop offset="100%" stop-color="#0f172a"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg5)"/>
  <path d="M95 36 C95 22, 145 22, 145 36" fill="none" stroke="#64748b" stroke-width="7" stroke-linecap="round"/>
  <rect x="70" y="38" width="100" height="114" rx="22" fill="#18181b" stroke="#f43f5e" stroke-width="2.5" stroke-dasharray="6 4"/>
  <text x="120" y="96" font-family="sans-serif" font-size="26" font-weight="bold" fill="#fb7185" text-anchor="middle">?</text>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#fda4af" text-anchor="middle">Lost • Library</text>
</svg>""",
    "seed_lost_airpods.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180">
  <defs><linearGradient id="bg6" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#2e1065"/><stop offset="100%" stop-color="#0f172a"/></linearGradient></defs>
  <rect width="240" height="180" rx="14" fill="url(#bg6)"/>
  <rect x="74" y="42" width="92" height="92" rx="24" fill="#e2e8f0" stroke="#f43f5e" stroke-width="2.5" stroke-dasharray="6 4"/>
  <line x1="74" y1="74" x2="166" y2="74" stroke="#94a3b8" stroke-width="2"/>
  <text x="120" y="114" font-family="sans-serif" font-size="26" font-weight="bold" fill="#f43f5e" text-anchor="middle">?</text>
  <text x="120" y="169" font-family="sans-serif" font-size="10" fill="#fda4af" text-anchor="middle">Lost • Auditorium</text>
</svg>""",
}


def ensure_seed_images(uploads_dir: Path) -> None:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    for filename, svg_content in SVG_ASSETS.items():
        path = uploads_dir / filename
        if not path.exists():
            path.write_text(svg_content, encoding="utf-8")


def build_seed_store(uploads_dir: Path) -> Dict[str, Any]:
    ensure_seed_images(uploads_dir)

    found_items = [
        {
            "id": "found-1",
            "report_type": "found",
            "title": "Matte Black Herschel Backpack",
            "description": "Black canvas backpack with brown straps found at Library 2nd floor study pods. Inside front zipper pocket is a silver HackMIT 2025 enamel pin and a red micro-SD adapter.",
            "location": "Library",
            "timestamp": "2026-12-08T10:15:00",
            "contact": "library.desk@campus.edu",
            "image_url": "/uploads/seed_herschel_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bag",
                "item_name": "Matte Black Herschel Backpack",
                "brand": "Herschel",
                "primary_colors": ["Black", "Brown"],
                "public_features": ["Matte black canvas", "Brown faux-leather straps", "Chalk scuff on base"],
                "private_verification_anchors": [
                    "Silver HackMIT 2025 enamel pin inside front zipper pocket",
                    "Red micro-SD adapter tucked in inner mesh pouch",
                ],
                "normalized_location": "Library",
                "timestamp_iso": "2026-12-08T10:15:00",
            },
        },
        {
            "id": "found-2",
            "report_type": "found",
            "title": "Matte Black North Face Backpack",
            "description": "Black padded commuter backpack found at Library quiet reading room. Has a yellow 'Code & Coffee' vinyl sticker on inner laptop flap and a blue carabiner clipped inside.",
            "location": "Library",
            "timestamp": "2026-12-08T10:45:00",
            "contact": "library.security@campus.edu",
            "image_url": "/uploads/seed_northface_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bag",
                "item_name": "Matte Black North Face Backpack",
                "brand": "The North Face",
                "primary_colors": ["Black"],
                "public_features": ["Padded black commuter shell", "Reflective front trim"],
                "private_verification_anchors": [
                    "Yellow 'Code & Coffee' vinyl sticker on inner laptop flap",
                    "Blue anodized carabiner clipped inside main pocket",
                ],
                "normalized_location": "Library",
                "timestamp_iso": "2026-12-08T10:45:00",
            },
        },
        {
            "id": "found-3",
            "report_type": "found",
            "title": "Apple AirPods Pro (2nd Gen) Case",
            "description": "White wireless charging case found under Row D Seat 14 in Auditorium. Has laser-engraved initials 'A.R.' inside lid and a tiny green moss-frog sticker on back hinge.",
            "location": "Auditorium",
            "timestamp": "2026-12-08T11:10:00",
            "contact": "auditorium.staff@campus.edu",
            "image_url": "/uploads/seed_airpods_case.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "Apple AirPods Pro Charging Case",
                "brand": "Apple",
                "primary_colors": ["White"],
                "public_features": ["Glossy white charging case", "Green LED indicator"],
                "private_verification_anchors": [
                    "Laser-engraved initials 'A.R.' inside lid",
                    "Tiny green moss-frog sticker on back hinge",
                ],
                "normalized_location": "Auditorium",
                "timestamp_iso": "2026-12-08T11:10:00",
            },
        },
        {
            "id": "found-4",
            "report_type": "found",
            "title": "Space Gray MacBook USB-C Charger & Hub",
            "description": "Apple 67W USB-C power adapter with attached aluminum hub found at Tech Block Lab 4. Has neon-orange gaffer tape wrapped near MagSafe tip with 'LAB-42' handwritten.",
            "location": "Tech Block",
            "timestamp": "2026-12-08T11:30:00",
            "contact": "techblock.admin@campus.edu",
            "image_url": "/uploads/seed_macbook_charger.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "MacBook USB-C Charger & Hub",
                "brand": "Apple",
                "primary_colors": ["White", "Space Gray"],
                "public_features": ["67W USB-C power brick", "Attached Space Gray USB-C hub"],
                "private_verification_anchors": [
                    "Neon-orange gaffer tape wrapped near MagSafe tip",
                    "Handwritten 'LAB-42' in black marker on adapter",
                ],
                "normalized_location": "Tech Block",
                "timestamp_iso": "2026-12-08T11:30:00",
            },
        },
    ]

    lost_reports = [
        {
            "id": "lost-1",
            "report_type": "lost",
            "title": "Lost Matte Black Backpack",
            "description": "Left my matte black canvas backpack with brown straps at the Library 2nd floor study pods around 9:50 AM. Has a minor chalk scuff on the base.",
            "location": "Library",
            "timestamp": "2026-12-08T09:50:00",
            "contact": "maya.lin@campus.edu",
            "image_url": "/uploads/seed_lost_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bag",
                "item_name": "Matte Black Backpack",
                "brand": "Unbranded / Generic",
                "primary_colors": ["Black", "Brown"],
                "public_features": ["Matte black canvas", "Brown straps", "Chalk scuff on base"],
                "private_verification_anchors": ["Owner will verify contents via Detective challenge"],
                "normalized_location": "Library",
                "timestamp_iso": "2026-12-08T09:50:00",
            },
        },
        {
            "id": "lost-2",
            "report_type": "lost",
            "title": "Lost White AirPods Pro Case",
            "description": "Dropped my white Apple AirPods Pro charging case in the Auditorium around Row D after the 10:30 AM seminar.",
            "location": "Auditorium",
            "timestamp": "2026-12-08T10:45:00",
            "contact": "arjun.rao@campus.edu",
            "image_url": "/uploads/seed_lost_airpods.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "Apple AirPods Pro Case",
                "brand": "Apple",
                "primary_colors": ["White"],
                "public_features": ["White wireless charging case"],
                "private_verification_anchors": ["Owner will verify custom marks via Detective challenge"],
                "normalized_location": "Auditorium",
                "timestamp_iso": "2026-12-08T10:45:00",
            },
        },
    ]

    matches = [
        {
            "id": "match-seed-3",
            "found_id": "found-3",
            "lost_id": "lost-2",
            "visual_score": 94,
            "location_score": 96,
            "time_score": 96,
            "confidence_score": 95,
            "match_rationale": "Category (Electronics), Brand (Apple), Color (White); Same campus zone (Auditorium); Logical sequence (found 0.4h after loss).",
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T11:12:00",
        },
        {
            "id": "match-seed-1",
            "found_id": "found-1",
            "lost_id": "lost-1",
            "visual_score": 92,
            "location_score": 96,
            "time_score": 96,
            "confidence_score": 94,
            "match_rationale": "Category (Bag), Colors (Black, Brown), matching canvas/strap & base scuff; Same campus zone (Library); Found 0.4h after loss.",
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T10:18:00",
        },
        {
            "id": "match-seed-2",
            "found_id": "found-2",
            "lost_id": "lost-1",
            "visual_score": 76,
            "location_score": 96,
            "time_score": 96,
            "confidence_score": 85,
            "match_rationale": "Near-miss Library pair: both Matte Black Bags at Library within 1 hour, but differing model/straps — requires Detective verification to confirm or block.",
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T10:48:00",
        },
    ]

    agent_logs = []
    append_log(
        agent_logs,
        agent="VISION",
        action="DEMO_SEED_INDEXED",
        message="Indexed 6 campus items (4 Found, 2 Lost) and sealed private_verification_anchors.",
        latency_ms=14,
        details={"found_items": 4, "lost_reports": 2},
        mode="MOCK",
    )
    append_log(
        agent_logs,
        agent="MATCHER",
        action="WEIGHTED_RUBRIC_SCORED",
        message="Ranked 3 candidate matches (≥ 55%) including a deliberate Library near-miss black backpack pair.",
        latency_ms=11,
        details={
            "match-seed-3": "95% (AirPods Pro — Auditorium)",
            "match-seed-1": "94% (Herschel Backpack — Library)",
            "match-seed-2": "85% (North Face Backpack — Library near-miss)",
        },
        mode="MOCK",
    )

    return {
        "found_items": found_items,
        "lost_reports": lost_reports,
        "matches": matches,
        "verification_sessions": {},
        "agent_logs": agent_logs,
    }

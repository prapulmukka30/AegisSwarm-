from pathlib import Path
from typing import Any, Dict, List

SVG_TEMPLATES: Dict[str, str] = {
    "seed_herschel_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <defs>
    <linearGradient id="bg1" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#1e293b"/>
    </linearGradient>
  </defs>
  <rect width="320" height="220" rx="16" fill="url(#bg1)"/>
  <path d="M128 52 C128 32, 192 32, 192 52" stroke="#475569" stroke-width="8" fill="none" stroke-linecap="round"/>
  <rect x="98" y="54" width="124" height="132" rx="22" fill="#111827" stroke="#334155" stroke-width="3"/>
  <rect x="114" y="114" width="92" height="54" rx="10" fill="#1f2937" stroke="#374151" stroke-width="2"/>
  <line x1="118" y1="126" x2="202" y2="126" stroke="#64748b" stroke-width="3" stroke-dasharray="6 4"/>
  <rect x="132" y="84" width="12" height="46" rx="4" fill="#78350f"/>
  <rect x="176" y="84" width="12" height="46" rx="4" fill="#78350f"/>
  <rect x="148" y="168" width="24" height="10" rx="2" fill="#e2e8f0"/>
  <text x="160" y="205" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">FOUND · MATTE BLACK BACKPACK (LIBRARY)</text>
</svg>""",
    "seed_northface_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <defs>
    <linearGradient id="bg2" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#090d16"/>
      <stop offset="100%" stop-color="#1e293b"/>
    </linearGradient>
  </defs>
  <rect width="320" height="220" rx="16" fill="url(#bg2)"/>
  <path d="M132 50 C132 30, 188 30, 188 50" stroke="#475569" stroke-width="7" fill="none" stroke-linecap="round"/>
  <rect x="95" y="52" width="130" height="136" rx="26" fill="#0b0f19" stroke="#334155" stroke-width="3"/>
  <path d="M110 100 L210 100 L195 170 L125 170 Z" fill="#172033" stroke="#334155" stroke-width="2"/>
  <line x1="130" y1="75" x2="190" y2="165" stroke="#475569" stroke-width="2.5"/>
  <line x1="190" y1="75" x2="130" y2="165" stroke="#475569" stroke-width="2.5"/>
  <circle cx="195" cy="78" r="10" fill="#1e293b" stroke="#64748b" stroke-width="1.5"/>
  <text x="160" y="205" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">FOUND · BLACK COMMUTER PACK (CAFETERIA)</text>
</svg>""",
    "seed_airpods_case.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <rect width="320" height="220" rx="16" fill="#0f172a"/>
  <rect x="100" y="54" width="120" height="106" rx="28" fill="#f8fafc" stroke="#cbd5e1" stroke-width="3"/>
  <line x1="100" y1="92" x2="220" y2="92" stroke="#94a3b8" stroke-width="2"/>
  <rect x="142" y="88" width="36" height="7" rx="3" fill="#cbd5e1"/>
  <circle cx="160" cy="116" r="4" fill="#22c55e"/>
  <path d="M116 135 Q128 142 138 134" stroke="#cbd5e1" stroke-width="1.5" fill="none"/>
  <text x="160" y="196" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">FOUND · AIRPODS PRO CASE (AUDITORIUM)</text>
</svg>""",
    "seed_macbook_charger.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <rect width="320" height="220" rx="16" fill="#0f172a"/>
  <rect x="76" y="64" width="78" height="78" rx="14" fill="#e2e8f0" stroke="#94a3b8" stroke-width="2"/>
  <circle cx="115" cy="103" r="14" fill="#cbd5e1"/>
  <rect x="172" y="84" width="84" height="38" rx="8" fill="#475569" stroke="#64748b" stroke-width="2"/>
  <path d="M154 115 C168 115, 162 145, 195 145 L240 145" stroke="#cbd5e1" stroke-width="5" fill="none" stroke-linecap="round"/>
  <rect x="218" y="139" width="14" height="12" rx="2" fill="#f97316"/>
  <text x="160" y="196" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">FOUND · MACBOOK CHARGER + HUB (ENG LAB)</text>
</svg>""",
    "seed_lost_backpack.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <rect width="320" height="220" rx="16" fill="#18181b"/>
  <rect x="98" y="54" width="124" height="132" rx="22" fill="#1f2937" stroke="#ef4444" stroke-width="2.5" stroke-dasharray="7 5"/>
  <path d="M132 52 C132 34, 188 34, 188 52" stroke="#6b7280" stroke-width="6" fill="none"/>
  <text x="160" y="122" text-anchor="middle" fill="#fca5a5" font-family="sans-serif" font-size="14" font-weight="700">LOST ITEM</text>
  <text x="160" y="205" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">LOST · BLACK BACKPACK (MAIN LIBRARY)</text>
</svg>""",
    "seed_lost_airpods.svg": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <rect width="320" height="220" rx="16" fill="#18181b"/>
  <rect x="106" y="58" width="108" height="98" rx="24" fill="#27272a" stroke="#ef4444" stroke-width="2.5" stroke-dasharray="7 5"/>
  <text x="160" y="112" text-anchor="middle" fill="#fca5a5" font-family="sans-serif" font-size="13" font-weight="700">LOST EARBUDS</text>
  <text x="160" y="196" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11" font-weight="600">LOST · AIRPODS PRO CASE (AUDITORIUM)</text>
</svg>""",
}


def ensure_seed_images(uploads_dir: Path) -> None:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    for filename, svg_content in SVG_TEMPLATES.items():
        target = uploads_dir / filename
        if not target.exists():
            target.write_text(svg_content, encoding="utf-8")


def build_initial_seed_data(uploads_dir: Path) -> Dict[str, List[Dict[str, Any]]]:
    ensure_seed_images(uploads_dir)

    found_items = [
        {
            "id": "found-1",
            "title": "Matte Black Herschel Backpack",
            "description": (
                "Black canvas backpack left under study table 14B. Slight scuff on the bottom leather trim. "
                "Inside the front zipper pocket is a silver HackMIT enamel pin and a red micro-SD adapter."
            ),
            "location": "Main Library (2nd Floor Study Pods)",
            "timestamp": "2026-12-08T09:15",
            "contact": "Library Desk (library-desk@campus.edu)",
            "image_url": "/uploads/seed_herschel_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bags & Backpacks",
                "item_name": "Matte Black Herschel Canvas Backpack",
                "primary_color": "Black",
                "brand": "Herschel",
                "visible_marks": [
                    "Brown faux-leather front strap details",
                    "Slight scuff on bottom trim",
                ],
                "hidden_detail": "Inside the front zipper pocket is a silver HackMIT enamel pin and a red micro-SD adapter.",
                "summary": "Black Herschel canvas backpack found at Main Library 2nd Floor Study Pods with minor bottom trim scuff.",
            },
        },
        {
            "id": "found-2",
            "title": "Black North Face Commuter Backpack",
            "description": (
                "Black commuter backpack found near the espresso bar seating. Minor chalk dust on shoulder strap. "
                "Has a yellow Code & Coffee vinyl sticker on the inner flap and a blue carabiner clipped inside."
            ),
            "location": "Student Union Cafeteria",
            "timestamp": "2026-12-08T09:40",
            "contact": "Union Staff (union-desk@campus.edu)",
            "image_url": "/uploads/seed_northface_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bags & Backpacks",
                "item_name": "Black North Face Commuter Backpack",
                "primary_color": "Black",
                "brand": "The North Face",
                "visible_marks": [
                    "Bungee cord front lacing",
                    "Minor chalk dust on shoulder strap",
                ],
                "hidden_detail": "Has a yellow Code & Coffee vinyl sticker on the inner flap and a blue carabiner clipped inside.",
                "summary": "Black North Face commuter backpack found at Student Union Cafeteria near espresso seating.",
            },
        },
        {
            "id": "found-3",
            "title": "Apple AirPods Pro (2nd Gen) Case",
            "description": (
                "White wireless earbuds charging case found under auditorium seat Row D-12. Light pocket scratches on front. "
                "Laser-engraved initials A.R. inside the lid and a tiny green frog sticker on the back hinge."
            ),
            "location": "Main Auditorium (Row D)",
            "timestamp": "2026-12-08T10:05",
            "contact": "Auditorium Usher (events@campus.edu)",
            "image_url": "/uploads/seed_airpods_case.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "Apple AirPods Pro Charging Case",
                "primary_color": "White",
                "brand": "Apple",
                "visible_marks": [
                    "Light pocket scratches on front shell",
                    "Green LED charge indicator",
                ],
                "hidden_detail": "Laser-engraved initials A.R. inside the lid and a tiny green frog sticker on the back hinge.",
                "summary": "White Apple AirPods Pro charging case recovered from Main Auditorium Row D with light surface wear.",
            },
        },
        {
            "id": "found-4",
            "title": "Space Gray MacBook Charger & USB-C Hub",
            "description": (
                "Apple 67W USB-C power adapter bundled with an Anker Space Gray USB-C hub on Bench 3. "
                "Neon-orange gaffer tape wrapped near the plug tip with LAB-42 handwritten in black marker."
            ),
            "location": "Engineering Innovation Lab",
            "timestamp": "2026-12-08T10:30",
            "contact": "Lab TA (eng-lab@campus.edu)",
            "image_url": "/uploads/seed_macbook_charger.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "MacBook USB-C Charger & Anker Hub",
                "primary_color": "White / Space Gray",
                "brand": "Apple",
                "visible_marks": [
                    "Bundled with gray multi-port USB-C hub",
                    "Coiled white charging cable",
                ],
                "hidden_detail": "Neon-orange gaffer tape wrapped near the plug tip with LAB-42 handwritten in black marker.",
                "summary": "Apple USB-C charger and Space Gray USB-C hub left on Bench 3 in the Engineering Innovation Lab.",
            },
        },
    ]

    lost_reports = [
        {
            "id": "lost-1",
            "title": "Black Backpack (Lost at Library)",
            "description": (
                "Lost my black canvas backpack after studying on the 2nd floor of the Main Library this morning. "
                "It has a slight scuff near the bottom trim and a couple small personal items in the front pocket."
            ),
            "location": "Main Library",
            "timestamp": "2026-12-08T09:50",
            "contact": "Maya Lin (maya.lin@campus.edu)",
            "image_url": "/uploads/seed_lost_backpack.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Bags & Backpacks",
                "item_name": "Black Canvas Backpack",
                "primary_color": "Black",
                "brand": "Unbranded / Unknown",
                "visible_marks": ["Slight scuff near bottom trim"],
                "hidden_detail": "Personal items kept in the front pocket.",
                "summary": "Black canvas backpack lost at Main Library 2nd floor around 09:50.",
            },
        },
        {
            "id": "lost-2",
            "title": "Apple AirPods Pro Case",
            "description": (
                "Dropped my white Apple AirPods Pro charging case during the morning keynote in Main Auditorium. "
                "Has light pocket scratches on the front."
            ),
            "location": "Main Auditorium",
            "timestamp": "2026-12-08T10:25",
            "contact": "Arjun Rao (arjun.rao@campus.edu)",
            "image_url": "/uploads/seed_lost_airpods.svg",
            "status": "OPEN",
            "extracted": {
                "category": "Electronics",
                "item_name": "Apple AirPods Pro Case",
                "primary_color": "White",
                "brand": "Apple",
                "visible_marks": ["Light pocket scratches on front"],
                "hidden_detail": "Custom personal markings on/inside case.",
                "summary": "White Apple AirPods Pro charging case lost in Main Auditorium during morning keynote.",
            },
        },
    ]

    matches = [
        {
            "id": "match-seed-1",
            "found_id": "found-1",
            "lost_id": "lost-1",
            "confidence_score": 92,
            "match_reason": (
                "Matching category (Bags & Backpacks); Color match (Black); Shared item descriptors "
                "(backpack, canvas, scuff, bottom, trim); Exact/same building match (Main Library)."
            ),
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T09:51:00",
        },
        {
            "id": "match-seed-2",
            "found_id": "found-2",
            "lost_id": "lost-1",
            "confidence_score": 73,
            "match_reason": (
                "Near-miss candidate: Matching category (Bags & Backpacks) and Black color within the same "
                "morning window, but found in Student Union Cafeteria rather than Main Library."
            ),
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T09:51:05",
        },
        {
            "id": "match-seed-3",
            "found_id": "found-3",
            "lost_id": "lost-2",
            "confidence_score": 94,
            "match_reason": (
                "Matching category (Electronics); Brand match (Apple); Color match (White); Shared descriptors "
                "(airpods, pro, charging, case, scratches); Exact/same building match (Main Auditorium)."
            ),
            "status": "PENDING_VERIFICATION",
            "created_at": "2026-12-08T10:26:00",
        },
    ]

    agent_logs = [
        {
            "id": "log-seed-1",
            "timestamp": "09:16:00",
            "iso_timestamp": "2026-12-08T09:16:00",
            "agent": "VISION AGENT",
            "action": "SEED_CATALOG_INDEXED",
            "message": "Indexed 4 Found Items and 2 Lost Reports into local vault (data.json) with sealed hidden_detail fields.",
            "details": {"found_count": 4, "lost_count": 2, "near_miss_pair": ["found-1", "found-2"]},
            "mode": "MOCK",
        },
        {
            "id": "log-seed-2",
            "timestamp": "09:51:05",
            "iso_timestamp": "2026-12-08T09:51:05",
            "agent": "MATCHER AGENT",
            "action": "CANDIDATES_RANKED",
            "message": "Flagged 3 high-confidence matches (>60%), including a deliberate near-miss pair of black backpacks (92% vs 73%) ready for Detective Verification.",
            "details": {
                "match-seed-1": "found-1 <-> lost-1 (92%)",
                "match-seed-2": "found-2 <-> lost-1 (73% near-miss)",
                "match-seed-3": "found-3 <-> lost-2 (94%)",
            },
            "mode": "MOCK",
        },
    ]

    return {
        "found_items": found_items,
        "lost_reports": lost_reports,
        "matches": matches,
        "agent_logs": agent_logs,
    }

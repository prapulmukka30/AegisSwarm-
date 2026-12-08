"""Four-agent AI pipeline for PS 01: The Lost & Found Detective.

Agents:
1. vision_agent      — Multimodal attribute & private anchor extraction
2. matcher_agent     — Weighted 55% visual / 25% location / 20% time matcher
3. detective_agent   — Blind 2-question verification & semantic rubric grader
4. coordinator_agent — Recovery Handoff Pass, DET-XXXX PIN & notification dispatch
"""

from __future__ import annotations

import json
import os
import random
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

try:
    from google import genai
    from google.genai import types
except Exception:  # pragma: no cover
    genai = None
    types = None

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

VALID_CATEGORIES = [
    "ID Card",
    "Electronics",
    "Wallet",
    "Bag",
    "Keys",
    "Accessory",
    "Book",
    "Other",
]

CAMPUS_LOCATIONS = [
    "Library",
    "Cafeteria",
    "Tech Block",
    "Auditorium",
    "Sports Complex",
    "Main Gate",
]


def _get_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here" or genai is None:
        return None
    try:
        return genai.Client(api_key=api_key)
    except Exception:
        return None


def get_ai_mode() -> str:
    return "GEMINI" if _get_client() is not None else "MOCK"


def append_log(
    logs: Optional[List[Dict[str, Any]]],
    agent: str,
    action: str,
    message: str,
    latency_ms: int = 0,
    details: Optional[Dict[str, Any]] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now()
    entry = {
        "id": f"log-{uuid.uuid4().hex[:8]}",
        "timestamp": now.strftime("%H:%M:%S"),
        "iso_timestamp": now.isoformat(timespec="seconds"),
        "agent": agent.upper(),  # VISION, MATCHER, DETECTIVE, COORDINATOR
        "action": action,
        "message": message,
        "latency_ms": max(1, int(latency_ms)) if latency_ms else 1,
        "details": details or {},
        "mode": mode or get_ai_mode(),
    }
    if logs is not None:
        logs.append(entry)
    return entry


def _extract_json_block(text: str) -> Dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        raise


def _call_gemini_json(
    prompt: str,
    image_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    client = _get_client()
    if client is None or types is None:
        return None

    contents: List[Any] = []
    if image_path:
        path_obj = Path(image_path)
        if path_obj.exists():
            suffix = path_obj.suffix.lower()
            mime_map = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".gif": "image/gif",
            }
            if suffix in mime_map:
                contents.append(
                    types.Part.from_bytes(
                        data=path_obj.read_bytes(),
                        mime_type=mime_map[suffix],
                    )
                )
            elif suffix == ".svg":
                svg_text = path_obj.read_text(encoding="utf-8", errors="ignore")
                text_hints = " ".join(re.findall(r">([^<]+)<", svg_text))
                if text_hints.strip():
                    prompt += f"\n\nVisual SVG graphic labels: {text_hints.strip()}"

    contents.append(prompt)

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.15,
        ),
    )
    if not response or not response.text:
        return None
    return _extract_json_block(response.text)


# ---------------------------------------------------------------------------
# Normalization & Deterministic Helpers
# ---------------------------------------------------------------------------

_COLOR_KEYWORDS = [
    "matte black", "space gray", "rose gold", "navy blue", "forest green",
    "black", "white", "silver", "gray", "grey", "blue", "navy", "red",
    "green", "yellow", "orange", "purple", "pink", "brown", "tan", "gold",
]

_BRAND_KEYWORDS = [
    "apple", "airpods", "macbook", "iphone", "ipad", "samsung", "sony",
    "bose", "herschel", "north face", "the north face", "jansport", "fjallraven",
    "hydro flask", "anker", "logitech", "dell", "hp", "lenovo", "casio", "nike",
]

_CATEGORY_RULES = [
    ("ID Card", ["id card", "student id", "campus id", "badge", "passport", "license"]),
    ("Electronics", ["airpods", "earbuds", "headphones", "laptop", "macbook", "phone", "iphone", "charger", "hub", "usb", "tablet", "ipad", "watch", "kindle"]),
    ("Wallet", ["wallet", "cardholder", "purse", "money clip"]),
    ("Bag", ["backpack", "bag", "tote", "duffel", "satchel", "pouch", "sleeve"]),
    ("Keys", ["key", "keys", "keychain", "fob", "lanyard"]),
    ("Book", ["book", "textbook", "notebook", "binder", "journal"]),
    ("Accessory", ["bottle", "flask", "glasses", "sunglasses", "umbrella", "cap", "watch"]),
]

_ANCHOR_TRIGGERS = [
    "inside", "inner", "pocket", "sticker", "engraved", "engraving", "initials",
    "wallpaper", "lock screen", "lock-screen", "keychain", "pin", "label",
    "written", "tape", "flap", "hinge", "underneath", "zipper", "tag", "serial",
    "charm", "carabiner", "issuer", "bank", "scratch", "crack", "boot",
]

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "near", "have", "has",
    "was", "were", "are", "is", "in", "on", "at", "to", "of", "a", "an", "it",
    "its", "my", "our", "your", "there", "inside", "outside", "small", "tiny",
    "little", "item", "found", "lost", "something", "looks", "like", "one",
    "two", "also", "very", "just", "about", "into", "onto", "left", "right",
    "top", "bottom", "front", "back", "side", "pocket", "feature", "detail",
}


def _normalize_location(location: str) -> str:
    loc = location.strip()
    lower = loc.lower()
    for canonical in CAMPUS_LOCATIONS:
        if canonical.lower() in lower:
            return canonical
    if "eng" in lower or "innovation" in lower or "lab" in lower or "cs" in lower:
        return "Tech Block"
    if "union" in lower or "food" in lower or "canteen" in lower:
        return "Cafeteria"
    if "gym" in lower or "court" in lower or "field" in lower:
        return "Sports Complex"
    if "gate" in lower or "entrance" in lower:
        return "Main Gate"
    return loc or "Campus"


def _normalize_iso(ts: str) -> str:
    cleaned = (ts or "").strip()
    if not cleaned:
        return datetime.now().isoformat(timespec="seconds")
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt.replace(tzinfo=None).isoformat(timespec="seconds")
    except Exception:
        return datetime.now().isoformat(timespec="seconds")


def _tokenize(text: str) -> set:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _mock_vision_extract(
    title: str,
    description: str,
    location: str,
    timestamp: str,
    report_type: str,
) -> Dict[str, Any]:
    combined = f"{title} {description}".strip()
    lower = combined.lower()

    category = "Other"
    for cat, keywords in _CATEGORY_RULES:
        if any(kw in lower for kw in keywords):
            category = cat
            break

    colors: List[str] = []
    for color in _COLOR_KEYWORDS:
        if re.search(rf"\b{re.escape(color)}\b", lower):
            titled = color.title()
            if not any(titled in c or c in titled for c in colors):
                colors.append(titled)
    if not colors:
        colors = ["Unspecified"]

    brand = "Unbranded / Generic"
    for b in _BRAND_KEYWORDS:
        if re.search(rf"\b{re.escape(b)}\b", lower):
            brand = "The North Face" if b in ("north face", "the north face") else (
                "Apple" if b in ("airpods", "macbook", "iphone", "ipad") else b.title()
            )
            break

    sentences = [s.strip() for s in re.split(r"[.;\n]+", description) if s.strip()]
    anchor_clauses = [s for s in sentences if any(t in s.lower() for t in _ANCHOR_TRIGGERS)]
    public_clauses = [s for s in sentences if s not in anchor_clauses]

    if not public_clauses:
        public_clauses = [f"{', '.join(colors)} {brand} {title.strip()}".strip()]

    if anchor_clauses:
        anchors = anchor_clauses[:3]
    elif report_type == "found" and sentences:
        anchors = [sentences[-1]]
    else:
        anchors = ["No private verification anchor disclosed publicly."]

    return {
        "category": category,
        "item_name": title.strip() or f"{colors[0]} {category}",
        "brand": brand,
        "primary_colors": colors[:3],
        "public_features": public_clauses[:3],
        "private_verification_anchors": anchors,
        "normalized_location": _normalize_location(location),
        "timestamp_iso": _normalize_iso(timestamp),
    }


# ---------------------------------------------------------------------------
# Agent 1: Intake & Vision Intelligence Agent
# ---------------------------------------------------------------------------

def vision_agent(
    image_path: Optional[str],
    title: str,
    description: str,
    location: str,
    timestamp: str,
    contact: str,
    report_type: str,
    logs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Extracts structured multimodal item profile & private verification anchors."""
    t0 = time.perf_counter()
    norm_loc = _normalize_location(location)
    ts_iso = _normalize_iso(timestamp)

    prompt = f"""
You are Agent 1 (Intake & Vision Intelligence Agent) for "The Lost & Found Detective".
Analyze the attached item image (if provided) and metadata below. Return ONLY valid JSON with these exact keys:
- "category": one of {json.dumps(VALID_CATEGORIES)}
- "item_name": concise canonical item name (string)
- "brand": brand name or "Unbranded / Generic" (string)
- "primary_colors": array of 1-3 color strings
- "public_features": array of 1-3 short strings describing outward visible traits/wear (do NOT include private hidden secrets here)
- "private_verification_anchors": array of 2-3 specific hidden or subtle details visible in the photo or noted by the finder that ONLY the true owner would know (e.g., wallpaper image, sticker text, keychain charm, card issuer bank, inner pocket item, scratch location)
- "normalized_location": closest campus zone from {json.dumps(CAMPUS_LOCATIONS)} or concise building name
- "timestamp_iso": ISO-8601 timestamp string (default "{ts_iso}")

Report Type: {report_type}
Title: {title}
Description: {description}
Location: {location}
Timestamp: {ts_iso}
Contact: {contact}
""".strip()

    extracted = None
    mode_used = "MOCK"
    if _get_client() is not None:
        try:
            extracted = _call_gemini_json(prompt, image_path=image_path)
            if extracted:
                mode_used = "GEMINI"
        except Exception as exc:
            append_log(
                logs,
                agent="VISION",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini vision call failed ({type(exc).__name__}); switching to deterministic extractor.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
                details={"error": str(exc)[:180]},
                mode="MOCK",
            )

    if not extracted:
        extracted = _mock_vision_extract(title, description, location, ts_iso, report_type)
        mode_used = "MOCK"

    cat = str(extracted.get("category") or "Other")
    if cat not in VALID_CATEGORIES:
        cat = "Other"

    colors = extracted.get("primary_colors") or ["Unspecified"]
    if isinstance(colors, str):
        colors = [c.strip() for c in colors.split(",") if c.strip()] or ["Unspecified"]

    pub_feats = extracted.get("public_features") or []
    if isinstance(pub_feats, str):
        pub_feats = [pub_feats] if pub_feats.strip() else []

    anchors = extracted.get("private_verification_anchors") or []
    if isinstance(anchors, str):
        anchors = [anchors] if anchors.strip() else []

    normalized = {
        "category": cat,
        "item_name": str(extracted.get("item_name") or title.strip()),
        "brand": str(extracted.get("brand") or "Unbranded / Generic"),
        "primary_colors": [str(c) for c in colors[:3]],
        "public_features": [str(f) for f in pub_feats[:4]],
        "private_verification_anchors": [str(a) for a in anchors[:3]],
        "normalized_location": _normalize_location(str(extracted.get("normalized_location") or norm_loc)),
        "timestamp_iso": _normalize_iso(str(extracted.get("timestamp_iso") or ts_iso)),
    }

    latency_ms = int((time.perf_counter() - t0) * 1000)
    append_log(
        logs,
        agent="VISION",
        action="EXTRACTED_PROFILE",
        message=(
            f"Classified {report_type.upper()} '{normalized['item_name']}' "
            f"[{normalized['category']} · {', '.join(normalized['primary_colors'])}] "
            f"with {len(normalized['private_verification_anchors'])} verification anchor(s)."
        ),
        latency_ms=latency_ms,
        details={k: v for k, v in normalized.items() if k != "private_verification_anchors"}
        | {"anchors_sealed": len(normalized["private_verification_anchors"])},
        mode=mode_used,
    )
    return normalized


# ---------------------------------------------------------------------------
# Agent 2: Multi-Factor Matcher Agent (55% Visual / 25% Location / 20% Time)
# ---------------------------------------------------------------------------

def _compute_location_subscore(found_item: Dict[str, Any], lost_report: Dict[str, Any]) -> Tuple[int, str]:
    f_norm = found_item.get("extracted", {}).get("normalized_location", "").lower()
    l_norm = lost_report.get("extracted", {}).get("normalized_location", "").lower()
    f_raw = found_item.get("location", "").lower()
    l_raw = lost_report.get("location", "").lower()

    if f_norm and l_norm and f_norm == l_norm:
        return 96, f"Same campus zone ({found_item.get('extracted', {}).get('normalized_location')})"
    if f_raw and l_raw and (f_raw in l_raw or l_raw in f_raw):
        return 90, f"Exact location overlap ({found_item.get('location')})"
    if _tokenize(f"{f_norm} {f_raw}") & _tokenize(f"{l_norm} {l_raw}"):
        return 74, "Adjacent campus area"
    return 35, f"Different zones ({l_norm or l_raw} vs {f_norm or f_raw})"


def _compute_time_subscore(found_item: Dict[str, Any], lost_report: Dict[str, Any]) -> Tuple[int, str]:
    f_iso = found_item.get("extracted", {}).get("timestamp_iso") or found_item.get("timestamp", "")
    l_iso = lost_report.get("extracted", {}).get("timestamp_iso") or lost_report.get("timestamp", "")
    try:
        f_dt = datetime.fromisoformat(f_iso.replace("Z", "+00:00")).replace(tzinfo=None)
        l_dt = datetime.fromisoformat(l_iso.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return 75, "Timestamps within same reporting window"

    diff_hours = (f_dt - l_dt).total_seconds() / 3600.0
    if -1.0 <= diff_hours <= 6.0:
        return 96, f"Logical sequence (found {max(0.0, diff_hours):.1f}h after loss)"
    if 6.0 < diff_hours <= 48.0:
        return 82, f"Found {diff_hours:.1f}h after loss"
    if diff_hours > 48.0:
        return 62, f"Found {diff_hours / 24.0:.1f} days after loss"
    # Found significantly before lost -> illogical unless minor clock skew
    return 25, f"Temporal mismatch (found {abs(diff_hours):.1f}h before reported loss)"


def _mock_multifactor_score(found_item: Dict[str, Any], lost_report: Dict[str, Any]) -> Dict[str, Any]:
    f_ext = found_item.get("extracted", {})
    l_ext = lost_report.get("extracted", {})

    # Visual & Semantic Similarity (0-100)
    vis = 15
    reasons = []

    if f_ext.get("category") == l_ext.get("category") and f_ext.get("category"):
        vis += 30
        reasons.append(f"Category match ({f_ext.get('category')})")
    else:
        vis -= 10

    f_cols = {c.lower() for c in f_ext.get("primary_colors", [])}
    l_cols = {c.lower() for c in l_ext.get("primary_colors", [])}
    if f_cols & l_cols:
        vis += 20
        reasons.append(f"Color match ({', '.join(sorted(f_cols & l_cols))})")

    f_brand = f_ext.get("brand", "").lower()
    l_brand = l_ext.get("brand", "").lower()
    if f_brand and l_brand and "generic" not in f_brand and "generic" not in l_brand:
        if f_brand == l_brand:
            vis += 18
            reasons.append(f"Brand match ({f_ext.get('brand')})")
        else:
            vis -= 12

    f_pub = f"{found_item.get('title', '')} {f_ext.get('item_name', '')} {' '.join(f_ext.get('public_features', []))}"
    l_pub = f"{lost_report.get('title', '')} {lost_report.get('description', '')} {l_ext.get('item_name', '')} {' '.join(l_ext.get('public_features', []))}"
    f_tok = _tokenize(f_pub)
    l_tok = _tokenize(l_pub)
    common = f_tok & l_tok
    if common:
        ratio = len(common) / max(1, min(len(f_tok), len(l_tok)))
        vis += min(22, int(round(ratio * 28)))
        reasons.append(f"Shared traits ({', '.join(sorted(common)[:4])})")

    visual_score = max(0, min(99, vis))
    location_score, loc_note = _compute_location_subscore(found_item, lost_report)
    time_score, time_note = _compute_time_subscore(found_item, lost_report)

    confidence_score = int(round(0.55 * visual_score + 0.25 * location_score + 0.20 * time_score))
    rationale = "; ".join(reasons + [loc_note, time_note]) + "."
    return {
        "visual_score": visual_score,
        "location_score": location_score,
        "time_score": time_score,
        "confidence_score": confidence_score,
        "match_rationale": rationale,
    }


def matcher_agent(
    new_item: Dict[str, Any],
    report_type: str,
    opposite_pool: List[Dict[str, Any]],
    logs: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Evaluates new item against active opposite pool using 55/25/20 weighted rubric."""
    t0 = time.perf_counter()
    active_pool = [item for item in opposite_pool if item.get("status", "OPEN") != "RECOVERED"]
    if not active_pool:
        append_log(
            logs,
            agent="MATCHER",
            action="POOL_EMPTY",
            message=f"No active opposite-pool items to compare against '{new_item.get('title')}'.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
        return []

    candidates: List[Dict[str, Any]] = []
    mode_used = "MOCK"

    if _get_client() is not None:
        try:
            def _public_view(item: Dict[str, Any]) -> Dict[str, Any]:
                ext = item.get("extracted", {})
                return {
                    "id": item["id"],
                    "title": item["title"],
                    "location": item["location"],
                    "timestamp_iso": ext.get("timestamp_iso", item.get("timestamp")),
                    "category": ext.get("category"),
                    "item_name": ext.get("item_name"),
                    "brand": ext.get("brand"),
                    "primary_colors": ext.get("primary_colors"),
                    "public_features": ext.get("public_features"),
                    "normalized_location": ext.get("normalized_location"),
                }

            prompt = f"""
You are Agent 2 (Multi-Factor Matcher Agent) for "The Lost & Found Detective".
Compare the newly submitted {report_type.upper()} item against each item in the opposite pool using this weighted rubric:
- Visual & Semantic Similarity (55% weight): visual_score 0-100
- Location Proximity (25% weight): location_score 0-100 (same campus zone = 85-100, nearby = 60-80, different = 20-50)
- Temporal Consistency (20% weight): time_score 0-100 (Found timestamp at or logically after Lost timestamp = 80-100; Found significantly before Lost = 15-40)
NEVER mention or leak private hidden details.
Return ONLY valid JSON:
{{
  "matches": [
    {{
      "candidate_id": "string",
      "visual_score": integer 0-100,
      "location_score": integer 0-100,
      "time_score": integer 0-100,
      "match_rationale": "concise 1-2 sentence rationale"
    }}
  ]
}}

New Item:
{json.dumps(_public_view(new_item), indent=2)}

Opposite Pool:
{json.dumps([_public_view(i) for i in active_pool], indent=2)}
""".strip()

            res = _call_gemini_json(prompt)
            if res and isinstance(res.get("matches"), list):
                mode_used = "GEMINI"
                pool_map = {i["id"]: i for i in active_pool}
                for m in res["matches"]:
                    cid = m.get("candidate_id")
                    if cid not in pool_map:
                        continue
                    v_s = int(max(0, min(100, int(float(m.get("visual_score", 0))))))
                    l_s = int(max(0, min(100, int(float(m.get("location_score", 0))))))
                    t_s = int(max(0, min(100, int(float(m.get("time_score", 0))))))
                    weighted = int(round(0.55 * v_s + 0.25 * l_s + 0.20 * t_s))
                    if weighted < 55:
                        continue
                    found_id = new_item["id"] if report_type == "found" else cid
                    lost_id = cid if report_type == "found" else new_item["id"]
                    candidates.append(
                        {
                            "id": f"match-{uuid.uuid4().hex[:8]}",
                            "found_id": found_id,
                            "lost_id": lost_id,
                            "visual_score": v_s,
                            "location_score": l_s,
                            "time_score": t_s,
                            "confidence_score": weighted,
                            "match_rationale": str(m.get("match_rationale") or "Weighted multi-factor match."),
                            "status": "PENDING_VERIFICATION",
                            "created_at": datetime.now().isoformat(timespec="seconds"),
                        }
                    )
        except Exception as exc:
            append_log(
                logs,
                agent="MATCHER",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini matcher failed ({type(exc).__name__}); using deterministic 55/25/20 rubric.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
                details={"error": str(exc)[:180]},
                mode="MOCK",
            )
            candidates = []

    if mode_used == "MOCK":
        for item in active_pool:
            found_obj = new_item if report_type == "found" else item
            lost_obj = item if report_type == "found" else new_item
            scored = _mock_multifactor_score(found_obj, lost_obj)
            if scored["confidence_score"] >= 55:
                candidates.append(
                    {
                        "id": f"match-{uuid.uuid4().hex[:8]}",
                        "found_id": found_obj["id"],
                        "lost_id": lost_obj["id"],
                        "visual_score": scored["visual_score"],
                        "location_score": scored["location_score"],
                        "time_score": scored["time_score"],
                        "confidence_score": scored["confidence_score"],
                        "match_rationale": scored["match_rationale"],
                        "status": "PENDING_VERIFICATION",
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                )

    candidates.sort(key=lambda x: x["confidence_score"], reverse=True)
    top_candidates = candidates[:5]
    latency_ms = int((time.perf_counter() - t0) * 1000)

    append_log(
        logs,
        agent="MATCHER",
        action="RANKED_CANDIDATES",
        message=(
            f"Scanned {len(active_pool)} item(s) → found {len(top_candidates)} match(es) ≥ 55% "
            f"(top: {top_candidates[0]['confidence_score']}%)."
            if top_candidates
            else f"Scanned {len(active_pool)} item(s) → no matches reached the 55% threshold."
        ),
        latency_ms=latency_ms,
        details={
            "matches": [
                {
                    "id": c["id"],
                    "confidence_score": c["confidence_score"],
                    "visual": c["visual_score"],
                    "location": c["location_score"],
                    "time": c["time_score"],
                }
                for c in top_candidates
            ]
        },
        mode=mode_used,
    )
    return top_candidates


# ---------------------------------------------------------------------------
# Agent 3: Verification Detective Agent
# ---------------------------------------------------------------------------

def _mock_generate_questions(found_item: Dict[str, Any]) -> List[str]:
    ext = found_item.get("extracted", {})
    anchors = ext.get("private_verification_anchors") or []
    joined = " ".join(anchors).lower()
    item_name = ext.get("item_name") or found_item.get("title", "this item")

    q1 = f"What specific hidden sticker, pin, engraving, or personal mark distinguishes your {item_name}?"
    if any(w in joined for w in ("pocket", "zipper", "inside", "flap", "compartment")):
        q1 = f"What specific personal item, pin, or accessory is stored inside a zipper pocket or inner flap of your {item_name}?"
    elif any(w in joined for w in ("engraved", "initials", "lid", "hinge")):
        q1 = f"Are there any custom initials, engraving, or small decal on or inside the lid/hinge of your {item_name}?"
    elif any(w in joined for w in ("wallpaper", "lock", "screen")):
        q1 = f"What image appears on the lock-screen wallpaper or custom back case of your {item_name}?"
    elif any(w in joined for w in ("issuer", "bank", "card")):
        q1 = f"Which specific card issuer/bank or secondary card is tucked inside your {item_name}?"

    q2 = f"Can you name a second distinguishing detail (such as an attached keychain, carabiner, tape label, or exact scratch location) on your {item_name}?"
    return [q1, q2]


def _mock_grade_answers(found_item: Dict[str, Any], answers: List[str]) -> Dict[str, Any]:
    anchors = found_item.get("extracted", {}).get("private_verification_anchors") or []
    anchor_text = " ".join(anchors).lower()
    combined = " ".join(answers).strip().lower()

    if not combined or len(combined) < 4:
        return {
            "is_verified": False,
            "verification_score": 10,
            "verdict_reason": "Empty or insufficient verification answers provided. Claim rejected.",
        }

    negative_cues = ("don't know", "idk", "nothing", "none", "no idea", "normal", "standard", "guess")
    if any(cue in combined for cue in negative_cues) and len(combined) < 35:
        return {
            "is_verified": False,
            "verification_score": 18,
            "verdict_reason": "Claimant could not recall any sealed private verification anchor. Impostor blocked.",
        }

    raw_tokens = re.findall(r"[a-z0-9]+", anchor_text)
    gt_tokens = {t for t in raw_tokens if t not in _STOPWORDS and (len(t) >= 3 or t.isdigit())}
    for a, b in re.findall(r"\b([a-z])\.([a-z])\.?", anchor_text):
        gt_tokens.add(f"{a}{b}")
        gt_tokens.add(f"{a}.{b}")

    ans_clean = combined.replace(".", "")
    ans_tokens = set(re.findall(r"[a-z0-9]+", combined))

    hits = []
    for tok in gt_tokens:
        tok_clean = tok.replace(".", "")
        if tok in combined or tok_clean in ans_clean or tok_clean in ans_tokens:
            hits.append(tok)

    synonyms = {
        "sticker": ["decal", "vinyl", "label"],
        "pin": ["badge", "enamel"],
        "engraved": ["engraving", "etched", "initials"],
        "initials": ["engraved", "letters", "monogram"],
        "carabiner": ["clip", "hook", "keychain"],
        "adapter": ["dongle", "microsd", "sd", "card"],
        "frog": ["toad", "amphibian"],
        "coffee": ["cafe", "espresso"],
        "tape": ["gaffer", "duct", "band"],
    }
    for tok in list(gt_tokens):
        for syn in synonyms.get(tok, []):
            if syn in combined and tok not in hits:
                hits.append(f"{tok}~{syn}")

    coverage = len(hits) / max(1, len(gt_tokens))
    if len(hits) >= 2 or coverage >= 0.34:
        score = min(98, 76 + len(hits) * 6)
        return {
            "is_verified": True,
            "verification_score": score,
            "verdict_reason": f"Claimant accurately matched sealed verification anchors ({', '.join(sorted(hits)[:5])}). Ownership confirmed.",
        }

    return {
        "is_verified": False,
        "verification_score": max(15, min(42, int(round(coverage * 100)))),
        "verdict_reason": "Submitted answers contradicted or missed the Found Item's sealed private_verification_anchors. Claim rejected.",
    }


def detective_agent(
    found_item: Dict[str, Any],
    lost_report: Dict[str, Any],
    match: Dict[str, Any],
    logs: Optional[List[Dict[str, Any]]] = None,
    answers: Optional[List[str]] = None,
    questions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Generates 2 blind verification questions or grades claimant answers."""
    t0 = time.perf_counter()
    anchors = found_item.get("extracted", {}).get("private_verification_anchors") or []

    if answers is None:
        qs: Optional[List[str]] = None
        mode_used = "MOCK"
        if _get_client() is not None:
            try:
                prompt = f"""
You are Agent 3 (Verification Detective Agent) for "The Lost & Found Detective".
Read the Found Item's private_verification_anchors and generate EXACTLY 2 sharp, unambiguous ownership verification questions.
CRITICAL RULE: NEVER reveal, hint at, or leak any answer words from the anchors inside your questions!
Found Item: {found_item.get('title')}
Private Verification Anchors (SECRET): {json.dumps(anchors)}

Return ONLY valid JSON:
{{
  "questions": ["Question 1...", "Question 2..."]
}}
""".strip()
                res = _call_gemini_json(prompt)
                if res and isinstance(res.get("questions"), list) and len(res["questions"]) >= 2:
                    qs = [str(res["questions"][0]), str(res["questions"][1])]
                    mode_used = "GEMINI"
            except Exception as exc:
                append_log(
                    logs,
                    agent="DETECTIVE",
                    action="FALLBACK_TRIGGERED",
                    message=f"Gemini question synthesis failed ({type(exc).__name__}); using local challenge generator.",
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                    mode="MOCK",
                )

        if not qs:
            qs = _mock_generate_questions(found_item)
            mode_used = "MOCK"

        append_log(
            logs,
            agent="DETECTIVE",
            action="CHALLENGE_ISSUED",
            message=f"Generated 2 blind ownership questions for '{found_item.get('title')}' (anchors sealed).",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            details={"match_id": match.get("id"), "questions": qs},
            mode=mode_used,
        )
        return {"questions": qs}

    # Stage 2: Semantic Rubric Grading
    verdict: Optional[Dict[str, Any]] = None
    mode_used = "MOCK"
    if _get_client() is not None:
        try:
            prompt = f"""
You are Agent 3 (Verification Detective Agent) grading a Lost & Found ownership claim.
Evaluate the claimant's answers against the Found Item's private_verification_anchors using semantic rubric grading:
- Allow natural paraphrasing from a real owner.
- STRICTLY reject guesses, vague replies, or conflicting details (impostors / wrong-item claims).
Found Item: {found_item.get('title')}
Private Verification Anchors: {json.dumps(anchors)}
Questions Asked: {json.dumps(questions or [])}
Claimant Answers: {json.dumps(answers)}

Return ONLY valid JSON:
{{
  "is_verified": true or false,
  "verification_score": integer 0-100,
  "verdict_reason": "concise 1-2 sentence rubric explanation"
}}
""".strip()
            res = _call_gemini_json(prompt)
            if res and "is_verified" in res:
                verdict = {
                    "is_verified": bool(res.get("is_verified")),
                    "verification_score": int(max(0, min(100, int(float(res.get("verification_score", 50)))))),
                    "verdict_reason": str(res.get("verdict_reason") or "Verification rubric completed."),
                }
                mode_used = "GEMINI"
        except Exception as exc:
            append_log(
                logs,
                agent="DETECTIVE",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini grading failed ({type(exc).__name__}); using local semantic rubric.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
                mode="MOCK",
            )

    if not verdict:
        verdict = _mock_grade_answers(found_item, answers)
        mode_used = "MOCK"

    append_log(
        logs,
        agent="DETECTIVE",
        action="VERIFIED" if verdict["is_verified"] else "CLAIM_REJECTED",
        message=(
            f"PASS ({verdict['verification_score']}%): {verdict['verdict_reason']}"
            if verdict["is_verified"]
            else f"REJECTED ({verdict['verification_score']}%): {verdict['verdict_reason']}"
        ),
        latency_ms=int((time.perf_counter() - t0) * 1000),
        details=verdict,
        mode=mode_used,
    )
    return verdict


# ---------------------------------------------------------------------------
# Agent 4: Recovery Coordinator Agent
# ---------------------------------------------------------------------------

def _mask_contact(contact: str) -> str:
    c = (contact or "").strip()
    if "@" in c:
        local, domain = c.split("@", 1)
        masked_local = local[:2] + "***" if len(local) > 2 else local[0] + "***"
        return f"{masked_local}@{domain}"
    if len(c) > 4:
        return c[:2] + "***" + c[-2:]
    return "Verified Campus User"


def _pickup_desk_for(location: str) -> str:
    loc = location.lower()
    if "library" in loc:
        return "Main Library — 1st Floor Circulation & Lost/Found Desk"
    if "cafeteria" in loc or "union" in loc:
        return "Cafeteria — Student Union Security Kiosk"
    if "tech" in loc or "lab" in loc or "eng" in loc:
        return "Tech Block — Ground Floor Reception & Security Locker"
    if "auditorium" in loc:
        return "Auditorium — Box Office Concierge Counter"
    if "sports" in loc:
        return "Sports Complex — Front Equipment & Safety Desk"
    if "gate" in loc:
        return "Main Gate — Campus Security Booth A"
    return f"Central Campus Lost & Found Hub (near {location})"


def coordinator_agent(
    found_item: Dict[str, Any],
    lost_report: Dict[str, Any],
    match: Dict[str, Any],
    logs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Marks both records RECOVERED, issues DET-XXXX PIN, and dispatches Email/SMS preview."""
    t0 = time.perf_counter()
    handoff_pin = f"DET-{random.randint(1000, 9999)}"
    pickup_desk = _pickup_desk_for(
        found_item.get("extracted", {}).get("normalized_location") or found_item.get("location", "Campus")
    )
    finder_masked = _mask_contact(found_item.get("contact", ""))
    owner_masked = _mask_contact(lost_report.get("contact", ""))
    issued_at = datetime.now().isoformat(timespec="seconds")

    mode_used = "MOCK"
    email_preview = None
    sms_preview = None

    if _get_client() is not None:
        try:
            prompt = f"""
You are Agent 4 (Recovery Coordinator Agent) for "The Lost & Found Detective".
Ownership has been verified! Write two concise notification previews:
1. "email_preview": 2-3 sentence pickup email mentioning Handoff PIN {handoff_pin}, pickup desk ({pickup_desk}), and bringing a Campus ID.
2. "sms_preview": 1 short SMS (<150 chars) with PIN {handoff_pin} and desk name.
Return ONLY valid JSON:
{{
  "email_preview": "string",
  "sms_preview": "string"
}}
Item: {found_item.get('title')}
""".strip()
            res = _call_gemini_json(prompt)
            if res and res.get("email_preview") and res.get("sms_preview"):
                email_preview = str(res["email_preview"])
                sms_preview = str(res["sms_preview"])
                mode_used = "GEMINI"
        except Exception:
            email_preview = None

    if not email_preview or not sms_preview:
        email_preview = (
            f"Subject: [Verified] Your '{found_item.get('title')}' is ready for pickup! "
            f"Present Handoff PIN {handoff_pin} and your Campus ID at {pickup_desk}. "
            f"Finder contact ({finder_masked}) has been notified."
        )
        sms_preview = f"[Lost&Found Detective] Verified! Pickup '{found_item.get('title')}' at {pickup_desk}. PIN: {handoff_pin}"
        mode_used = "MOCK"

    handoff_pass = {
        "status": "RECOVERED",
        "handoff_pin": handoff_pin,
        "pickup_desk": pickup_desk,
        "finder_contact_masked": finder_masked,
        "owner_contact_masked": owner_masked,
        "issued_at": issued_at,
        "email_preview": email_preview,
        "sms_preview": sms_preview,
    }

    found_item["status"] = "RECOVERED"
    lost_report["status"] = "RECOVERED"
    match["status"] = "RECOVERED"
    match["handoff_pass"] = handoff_pass

    append_log(
        logs,
        agent="COORDINATOR",
        action="HANDOFF_ISSUED",
        message=f"Marked '{found_item.get('title')}' RECOVERED · PIN {handoff_pin} · Dispatched Email & SMS alerts.",
        latency_ms=int((time.perf_counter() - t0) * 1000),
        details={"handoff_pin": handoff_pin, "pickup_desk": pickup_desk},
        mode=mode_used,
    )
    return handoff_pass

import json
import os
import random
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()

try:
    from google import genai
    from google.genai import types
except Exception:  # pragma: no cover - safe fallback if SDK unavailable
    genai = None
    types = None

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"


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
    details: Optional[Dict[str, Any]] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now()
    entry = {
        "id": f"log-{uuid.uuid4().hex[:8]}",
        "timestamp": now.strftime("%H:%M:%S"),
        "iso_timestamp": now.isoformat(timespec="seconds"),
        "agent": agent,
        "action": action,
        "message": message,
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
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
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
                # Strip XML noise to give clean text hints from SVG placeholders
                text_hints = " ".join(re.findall(r">([^<]+)<", svg_text))
                if text_hints.strip():
                    prompt += f"\n\nImage SVG visual labels: {text_hints.strip()}"

    contents.append(prompt)

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    if not response or not response.text:
        return None
    return _extract_json_block(response.text)


# ---------------------------------------------------------------------------
# Heuristic / Smart Mock Helpers (Zero-crash Demo Fallback)
# ---------------------------------------------------------------------------

_COLOR_KEYWORDS = [
    "matte black", "space gray", "rose gold", "navy blue", "forest green",
    "black", "white", "silver", "gray", "grey", "blue", "navy", "red",
    "green", "yellow", "orange", "purple", "pink", "brown", "tan", "beige", "gold",
]

_BRAND_KEYWORDS = [
    "apple", "airpods", "macbook", "iphone", "ipad", "samsung", "sony",
    "bose", "herschel", "north face", "the north face", "jansport", "fjallraven",
    "hydro flask", "yeti", "stanley", "nike", "adidas", "dell", "lenovo",
    "hp", "logitech", "anker", "nintendo", "casio", "seiko", "ray-ban",
]

_CATEGORY_RULES = [
    ("Electronics", ["airpods", "earbuds", "headphones", "laptop", "macbook", "phone", "iphone", "charger", "hub", "usb", "tablet", "ipad", "mouse", "kindle", "camera", "watch"]),
    ("Bags & Backpacks", ["backpack", "bag", "tote", "duffel", "pouch", "satchel", "briefcase", "sleeve"]),
    ("Keys & IDs", ["key", "keys", "keychain", "id card", "student id", "badge", "lanyard", "fob", "wallet", "cardholder"]),
    ("Drinkware", ["bottle", "flask", "tumbler", "mug", "thermos"]),
    ("Apparel", ["jacket", "hoodie", "coat", "scarf", "hat", "cap", "glasses", "sunglasses"]),
    ("Books & Stationery", ["notebook", "textbook", "binder", "book", "calculator", "pen", "pencil"]),
]

_HIDDEN_TRIGGERS = [
    "inside", "inner", "pocket", "sticker", "engraved", "engraving", "initials",
    "wallpaper", "lock screen", "lock-screen", "keychain", "pin", "label",
    "written", "tape", "flap", "hinge", "underneath", "zipper", "tag", "serial",
    "charm", "carabiner", "scratched", "crack", "note",
]

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "near", "have", "has",
    "was", "were", "are", "is", "in", "on", "at", "to", "of", "a", "an", "it",
    "its", "my", "our", "your", "there", "inside", "outside", "small", "tiny",
    "little", "item", "found", "lost", "something", "looks", "like", "one",
    "two", "also", "very", "just", "about", "into", "onto", "left", "right",
    "top", "bottom", "front", "back", "side", "pocket", "visible", "mark",
}


def _mock_vision_extract(
    title: str,
    description: str,
    location: str,
    report_type: str,
) -> Dict[str, Any]:
    combined = f"{title} {description}".strip()
    lower = combined.lower()

    category = "Accessories"
    for cat, keywords in _CATEGORY_RULES:
        if any(kw in lower for kw in keywords):
            category = cat
            break

    primary_color = "Unspecified"
    for color in _COLOR_KEYWORDS:
        if re.search(rf"\b{re.escape(color)}\b", lower):
            primary_color = color.title()
            break

    brand = "Unbranded / Unknown"
    for b in _BRAND_KEYWORDS:
        if re.search(rf"\b{re.escape(b)}\b", lower):
            brand = "The North Face" if b in ("north face", "the north face") else (
                "Apple" if b in ("airpods", "macbook", "iphone", "ipad") else b.title()
            )
            break

    sentences = [s.strip() for s in re.split(r"[.;\n]+", description) if s.strip()]
    hidden_clauses = [s for s in sentences if any(t in s.lower() for t in _HIDDEN_TRIGGERS)]
    visible_clauses = [s for s in sentences if s not in hidden_clauses]

    if hidden_clauses:
        hidden_detail = "; ".join(hidden_clauses)
    elif report_type == "found" and sentences:
        hidden_detail = sentences[-1]
    else:
        hidden_detail = "No unique hidden identifier specified by reporter."

    visible_marks = visible_clauses[:3] if visible_clauses else [f"Reported as {title.strip()}"]
    item_name = title.strip() or f"{primary_color} {category}"

    summary = (
        f"{primary_color} {brand + ' ' if brand != 'Unbranded / Unknown' else ''}{item_name} "
        f"({category}) {'found at' if report_type == 'found' else 'lost near'} {location}."
    )

    return {
        "category": category,
        "item_name": item_name,
        "primary_color": primary_color,
        "brand": brand,
        "visible_marks": visible_marks,
        "hidden_detail": hidden_detail,
        "summary": summary,
    }


def _tokenize(text: str) -> set:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _location_score(loc_a: str, loc_b: str) -> tuple[int, str]:
    a = loc_a.lower().strip()
    b = loc_b.lower().strip()
    if not a or not b:
        return 5, "Location data partial"
    if a == b or a in b or b in a:
        return 22, f"Exact/same building match ({loc_a})"
    tokens_a = _tokenize(a)
    tokens_b = _tokenize(b)
    overlap = tokens_a & tokens_b
    if overlap:
        return 16, f"Adjacent campus zone match ({', '.join(sorted(overlap))})"
    return 6, f"Different campus buildings ({loc_a} vs {loc_b})"


def _mock_score_pair(found_item: Dict[str, Any], lost_report: Dict[str, Any]) -> Dict[str, Any]:
    f_ext = found_item.get("extracted", {})
    l_ext = lost_report.get("extracted", {})

    score = 10
    reasons = []

    # 1. Category alignment (up to 25)
    f_cat = f_ext.get("category", "")
    l_cat = l_ext.get("category", "")
    if f_cat and l_cat and f_cat == l_cat:
        score += 25
        reasons.append(f"Matching category ({f_cat})")

    # 2. Color alignment (up to 18)
    f_col = f_ext.get("primary_color", "").lower()
    l_col = l_ext.get("primary_color", "").lower()
    if f_col and l_col and f_col != "unspecified" and l_col != "unspecified":
        if f_col == l_col or f_col in l_col or l_col in f_col:
            score += 18
            reasons.append(f"Color match ({f_ext.get('primary_color')})")

    # 3. Brand alignment (up to 15)
    f_brand = f_ext.get("brand", "").lower()
    l_brand = l_ext.get("brand", "").lower()
    if f_brand and l_brand and "unknown" not in f_brand and "unknown" not in l_brand:
        if f_brand == l_brand:
            score += 15
            reasons.append(f"Brand match ({f_ext.get('brand')})")
        else:
            score -= 6

    # 4. Semantic token overlap on title + public summary (excluding hidden_detail)
    f_public = f"{found_item.get('title', '')} {f_ext.get('item_name', '')} {f_ext.get('summary', '')} {' '.join(f_ext.get('visible_marks', []))}"
    l_public = f"{lost_report.get('title', '')} {lost_report.get('description', '')} {l_ext.get('item_name', '')} {l_ext.get('summary', '')}"
    f_tok = _tokenize(f_public)
    l_tok = _tokenize(l_public)
    common = f_tok & l_tok
    if common:
        overlap_ratio = len(common) / max(1, min(len(f_tok), len(l_tok)))
        semantic_pts = min(22, int(round(overlap_ratio * 28)))
        score += semantic_pts
        reasons.append(f"Shared item descriptors ({', '.join(sorted(list(common))[:4])})")

    # 5. Location proximity (up to 22)
    loc_pts, loc_msg = _location_score(
        found_item.get("location", ""),
        lost_report.get("location", ""),
    )
    score += loc_pts
    reasons.append(loc_msg)

    score = max(0, min(98, score))
    return {
        "confidence_score": score,
        "match_reason": "; ".join(reasons) if reasons else "Low visual/textual overlap.",
    }


# ---------------------------------------------------------------------------
# 1. Intake & Vision Agent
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
    """Extracts structured multimodal attributes and a hidden verification detail."""
    append_log(
        logs,
        agent="VISION AGENT",
        action="INTAKE_STARTED",
        message=f"Analyzing {report_type.upper()} report '{title}' from {location}.",
        details={
            "has_image": bool(image_path),
            "location": location,
            "timestamp": timestamp,
        },
    )

    prompt = f"""
You are the Intake & Vision Agent for "The Lost & Found Detective", an AI campus lost-and-found system.
Analyze the provided item image (if attached) and metadata below, and return ONLY valid JSON with these exact keys:
- "category": string (e.g. "Electronics", "Bags & Backpacks", "Keys & IDs", "Drinkware", "Apparel", "Books & Stationery", "Accessories")
- "item_name": string (concise canonical name of the item)
- "primary_color": string
- "brand": string (or "Unbranded / Unknown")
- "visible_marks": array of 1-3 short strings describing outward visible marks or wear
- "hidden_detail": string — a specific detail visible in the image or mentioned in the description that only the true owner would know (e.g., a sticker, lock-screen wallpaper, keychain, inner label, engraving, or small pocket item). Keep it concise and factual.
- "summary": string (1-2 sentence neutral summary)

Report Type: {report_type}
Title: {title}
Description: {description}
Location: {location}
Timestamp: {timestamp}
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
                agent="VISION AGENT",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini multimodal call failed ({type(exc).__name__}); switching to local heuristic Vision extractor.",
                details={"error": str(exc)[:180]},
                mode="MOCK",
            )

    if not extracted:
        extracted = _mock_vision_extract(title, description, location, report_type)
        mode_used = "MOCK"

    # Normalize schema defensively
    visible_marks = extracted.get("visible_marks", [])
    if isinstance(visible_marks, str):
        visible_marks = [visible_marks] if visible_marks.strip() else []

    normalized = {
        "category": str(extracted.get("category") or "Accessories"),
        "item_name": str(extracted.get("item_name") or title),
        "primary_color": str(extracted.get("primary_color") or "Unspecified"),
        "brand": str(extracted.get("brand") or "Unbranded / Unknown"),
        "visible_marks": [str(m) for m in visible_marks],
        "hidden_detail": str(extracted.get("hidden_detail") or "No unique hidden detail provided."),
        "summary": str(extracted.get("summary") or f"{title} reported at {location}."),
    }

    append_log(
        logs,
        agent="VISION AGENT",
        action="ATTRIBUTES_EXTRACTED",
        message=f"Extracted structured profile for '{normalized['item_name']}' ({normalized['category']}, {normalized['primary_color']}).",
        details=normalized,
        mode=mode_used,
    )
    return normalized


# ---------------------------------------------------------------------------
# 2. Matcher Agent
# ---------------------------------------------------------------------------

def matcher_agent(
    new_item: Dict[str, Any],
    report_type: str,
    opposite_pool: List[Dict[str, Any]],
    logs: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Compares a newly submitted item against the active opposite pool."""
    active_pool = [item for item in opposite_pool if item.get("status", "OPEN") != "RECOVERED"]
    target_label = "Lost Reports" if report_type == "found" else "Found Items"

    append_log(
        logs,
        agent="MATCHER AGENT",
        action="POOL_SCAN_STARTED",
        message=f"Comparing '{new_item.get('title')}' against {len(active_pool)} active {target_label}.",
        details={"source_id": new_item.get("id"), "pool_size": len(active_pool)},
    )

    if not active_pool:
        append_log(
            logs,
            agent="MATCHER AGENT",
            action="NO_CANDIDATES",
            message=f"No active {target_label} available to compare yet.",
            details={},
        )
        return []

    candidates: List[Dict[str, Any]] = []
    mode_used = "MOCK"

    if _get_client() is not None:
        try:
            source_public = {
                "id": new_item["id"],
                "title": new_item["title"],
                "location": new_item["location"],
                "timestamp": new_item["timestamp"],
                "extracted_public": {
                    k: v for k, v in new_item.get("extracted", {}).items() if k != "hidden_detail"
                },
            }
            pool_public = [
                {
                    "id": item["id"],
                    "title": item["title"],
                    "location": item["location"],
                    "timestamp": item["timestamp"],
                    "extracted_public": {
                        k: v for k, v in item.get("extracted", {}).items() if k != "hidden_detail"
                    },
                }
                for item in active_pool
            ]
            prompt = f"""
You are the Matcher Agent for "The Lost & Found Detective".
Compare the newly submitted {report_type.upper()} item against each item in the opposite pool using visual attributes (category, color, brand, visible marks), semantic similarity, and campus location/time proximity.
IMPORTANT: Do NOT reveal or guess private hidden details in match_reason.
Return ONLY valid JSON:
{{
  "matches": [
    {{
      "candidate_id": "string",
      "confidence_score": integer 0-100,
      "match_reason": "concise 1-2 sentence explanation"
    }}
  ]
}}

New Item:
{json.dumps(source_public, indent=2)}

Opposite Pool:
{json.dumps(pool_public, indent=2)}
""".strip()

            llm_result = _call_gemini_json(prompt)
            if llm_result and isinstance(llm_result.get("matches"), list):
                mode_used = "GEMINI"
                pool_by_id = {item["id"]: item for item in active_pool}
                for m in llm_result["matches"]:
                    cid = m.get("candidate_id")
                    if cid not in pool_by_id:
                        continue
                    score = int(max(0, min(100, int(m.get("confidence_score", 0)))))
                    if score < 35:
                        continue
                    found_id = new_item["id"] if report_type == "found" else cid
                    lost_id = cid if report_type == "found" else new_item["id"]
                    candidates.append(
                        {
                            "id": f"match-{uuid.uuid4().hex[:8]}",
                            "found_id": found_id,
                            "lost_id": lost_id,
                            "confidence_score": score,
                            "match_reason": str(m.get("match_reason") or "Semantic and location match."),
                            "status": "PENDING_VERIFICATION",
                            "created_at": datetime.now().isoformat(timespec="seconds"),
                        }
                    )
        except Exception as exc:
            append_log(
                logs,
                agent="MATCHER AGENT",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini matcher call failed ({type(exc).__name__}); using local attribute & proximity scorer.",
                details={"error": str(exc)[:180]},
                mode="MOCK",
            )
            candidates = []

    if mode_used == "MOCK":
        for item in active_pool:
            found_obj = new_item if report_type == "found" else item
            lost_obj = item if report_type == "found" else new_item
            scored = _mock_score_pair(found_obj, lost_obj)
            if scored["confidence_score"] >= 35:
                candidates.append(
                    {
                        "id": f"match-{uuid.uuid4().hex[:8]}",
                        "found_id": found_obj["id"],
                        "lost_id": lost_obj["id"],
                        "confidence_score": scored["confidence_score"],
                        "match_reason": scored["match_reason"],
                        "status": "PENDING_VERIFICATION",
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                )

    candidates.sort(key=lambda x: x["confidence_score"], reverse=True)
    top_candidates = candidates[:4]

    append_log(
        logs,
        agent="MATCHER AGENT",
        action="CANDIDATES_RANKED",
        message=(
            f"Identified {len(top_candidates)} candidate match(es); top confidence: "
            f"{top_candidates[0]['confidence_score']}%."
            if top_candidates
            else "No candidates exceeded the 35% similarity threshold."
        ),
        details={
            "matches": [
                {
                    "found_id": c["found_id"],
                    "lost_id": c["lost_id"],
                    "confidence_score": c["confidence_score"],
                    "match_reason": c["match_reason"],
                }
                for c in top_candidates
            ]
        },
        mode=mode_used,
    )
    return top_candidates


# ---------------------------------------------------------------------------
# 3. Verification Detective Agent
# ---------------------------------------------------------------------------

def _mock_generate_questions(found_item: Dict[str, Any]) -> List[str]:
    ext = found_item.get("extracted", {})
    hidden = ext.get("hidden_detail", "")
    lower = hidden.lower()
    item_name = ext.get("item_name") or found_item.get("title", "this item")

    q1 = f"What specific personal mark, sticker, pin, engraving, or label is on or inside your {item_name}?"
    if any(w in lower for w in ("pocket", "zipper", "inside", "flap", "compartment")):
        q1 = f"Can you describe any distinctive item, pin, sticker, or accessory tucked inside a pocket or inner compartment of this {item_name}?"
    elif any(w in lower for w in ("engraved", "initials", "lid", "hinge")):
        q1 = f"Is there any custom engraving, initials, or small decal on or inside the casing/lid of your {item_name}? If so, what does it show?"
    elif any(w in lower for w in ("wallpaper", "lock", "screen")):
        q1 = f"What appears on the lock-screen wallpaper or custom case/back of your {item_name}?"
    elif any(w in lower for w in ("tape", "written", "handwritten", "cable", "tip")):
        q1 = f"Is there any colored tape, handwritten label, or custom tag attached to your {item_name}? Describe its color or text."

    q2 = f"Can you name a secondary unique detail (such as an attached accessory, color accent, adapter, carabiner, or handwritten text) that distinguishes your {item_name} from an identical model?"
    return [q1, q2]


def _mock_evaluate_answers(
    found_item: Dict[str, Any],
    answers: List[str],
) -> Dict[str, Any]:
    hidden = found_item.get("extracted", {}).get("hidden_detail", "")
    combined_answer = " ".join(answers).strip().lower()

    if not combined_answer or len(combined_answer) < 4:
        return {
            "verified": False,
            "confidence": 12,
            "explanation": "Claimant provided empty or insufficient verification details. Ownership rejected.",
        }

    negative_phrases = ("i don't know", "idk", "nothing", "none", "no sticker", "no idea", "normal", "standard")
    if any(p in combined_answer for p in negative_phrases) and len(combined_answer) < 35:
        return {
            "verified": False,
            "confidence": 18,
            "explanation": "Claimant denied or could not recall any distinguishing hidden detail on record. Impostor/mismatch blocked.",
        }

    # Extract meaningful ground-truth keywords from hidden_detail
    # Include short alphanumeric tokens like "a.r" or "42"
    raw_tokens = re.findall(r"[a-z0-9]+", hidden.lower())
    gt_tokens = {t for t in raw_tokens if t not in _STOPWORDS and (len(t) >= 3 or t.isdigit())}
    # Capture two-letter initials like A.R. -> "a", "r", "ar"
    initials = re.findall(r"\b([a-z])\.([a-z])\.?", hidden.lower())
    for a, b in initials:
        gt_tokens.add(f"{a}{b}")
        gt_tokens.add(f"{a}.{b}")

    ans_clean = combined_answer.replace(".", "")
    ans_tokens = set(re.findall(r"[a-z0-9]+", combined_answer))

    hits = []
    for tok in gt_tokens:
        tok_clean = tok.replace(".", "")
        if tok in combined_answer or tok_clean in ans_clean or tok_clean in ans_tokens:
            hits.append(tok)

    # Synonym boosts for realistic phrasing
    synonyms = {
        "sticker": ["decal", "vinyl", "label"],
        "decal": ["sticker", "vinyl"],
        "pin": ["badge", "enamel", "brooch"],
        "engraved": ["engraving", "etched", "initials", "monogram"],
        "initials": ["engraved", "letters", "monogram"],
        "carabiner": ["clip", "hook", "keychain"],
        "adapter": ["dongle", "card", "microsd", "sd"],
        "frog": ["amphibian", "toad"],
        "coffee": ["cafe", "espresso"],
        "tape": ["gaffer", "duct", "band"],
    }
    for gt_tok in list(gt_tokens):
        for syn in synonyms.get(gt_tok, []):
            if syn in combined_answer and gt_tok not in hits:
                hits.append(f"{gt_tok}~{syn}")

    match_ratio = len(hits) / max(1, len(gt_tokens))
    if len(hits) >= 2 or match_ratio >= 0.34:
        conf = min(98, 76 + len(hits) * 6)
        return {
            "verified": True,
            "confidence": conf,
            "explanation": (
                f"Claimant accurately identified distinguishing hidden detail(s) "
                f"(matched concepts: {', '.join(sorted(hits)[:5])}). Ownership verified."
            ),
        }

    return {
        "verified": False,
        "confidence": max(15, min(42, int(round(match_ratio * 100)))),
        "explanation": (
            "Claimant's answers did not match the sealed hidden detail recorded on the Found Item. "
            "Claim blocked to protect true owner."
        ),
    }


def detective_agent(
    found_item: Dict[str, Any],
    lost_report: Dict[str, Any],
    match: Dict[str, Any],
    logs: Optional[List[Dict[str, Any]]] = None,
    answers: Optional[List[str]] = None,
    questions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Two-stage Verification Detective Agent:
    - If answers is None: generates 2 targeted ownership questions from hidden_detail without leaking the answer.
    - If answers is provided: evaluates claimant's answers against ground-truth hidden_detail.
    """
    hidden_detail = found_item.get("extracted", {}).get("hidden_detail", "")

    if answers is None:
        append_log(
            logs,
            agent="DETECTIVE AGENT",
            action="INSPECTING_HIDDEN_DETAIL",
            message=f"Inspecting sealed hidden_detail on Found Item '{found_item.get('title')}' to craft anti-impostor questions.",
            details={
                "match_id": match.get("id"),
                "confidence_score": match.get("confidence_score"),
                "found_id": found_item.get("id"),
            },
        )

        generated_qs: Optional[List[str]] = None
        mode_used = "MOCK"
        if _get_client() is not None:
            try:
                prompt = f"""
You are the Verification Detective Agent for "The Lost & Found Detective".
Your job is to verify whether the claimant truly owns the Found Item below.
Inspect the Ground-Truth Hidden Detail and generate EXACTLY 2 targeted ownership verification questions.
CRITICAL RULE: NEVER reveal, hint at, or leak the hidden detail's answer inside your questions! Ask open-ended specific questions so only the real owner can answer accurately.

Found Item: {found_item.get('title')}
Category: {found_item.get('extracted', {}).get('category')}
Ground-Truth Hidden Detail (SECRET - DO NOT LEAK): {hidden_detail}

Return ONLY valid JSON:
{{
  "questions": [
    "Question 1...",
    "Question 2..."
  ]
}}
""".strip()
                res = _call_gemini_json(prompt)
                if res and isinstance(res.get("questions"), list) and len(res["questions"]) >= 2:
                    generated_qs = [str(res["questions"][0]), str(res["questions"][1])]
                    mode_used = "GEMINI"
            except Exception as exc:
                append_log(
                    logs,
                    agent="DETECTIVE AGENT",
                    action="FALLBACK_TRIGGERED",
                    message=f"Gemini question generation failed ({type(exc).__name__}); using Detective question synthesizer.",
                    details={"error": str(exc)[:180]},
                    mode="MOCK",
                )

        if not generated_qs:
            generated_qs = _mock_generate_questions(found_item)
            mode_used = "MOCK"

        append_log(
            logs,
            agent="DETECTIVE AGENT",
            action="CHALLENGE_GENERATED",
            message="Generated 2 blind ownership verification questions (ground-truth detail sealed).",
            details={"questions": generated_qs},
            mode=mode_used,
        )
        return {"questions": generated_qs}

    # Stage 2: Evaluate answers
    append_log(
        logs,
        agent="DETECTIVE AGENT",
        action="EVALUATING_ANSWERS",
        message=f"Cross-checking claimant responses against ground-truth hidden_detail for '{found_item.get('title')}'.",
        details={"questions": questions or [], "answers": answers},
    )

    verdict: Optional[Dict[str, Any]] = None
    mode_used = "MOCK"
    if _get_client() is not None:
        try:
            prompt = f"""
You are the Verification Detective Agent evaluating a Lost & Found ownership claim.
Compare the claimant's answers against the Ground-Truth Hidden Detail of the Found Item.
Be fair to natural paraphrasing or partial accurate specifics from a real owner, but STRICTLY reject generic guesses, wrong details, or contradictions (impostors).

Found Item: {found_item.get('title')}
Ground-Truth Hidden Detail: {hidden_detail}
Questions Asked: {json.dumps(questions or [])}
Claimant Answers: {json.dumps(answers)}

Return ONLY valid JSON:
{{
  "verified": true or false,
  "confidence": integer 0-100,
  "explanation": "clear 1-2 sentence detective verdict"
}}
""".strip()
            res = _call_gemini_json(prompt)
            if res and "verified" in res:
                verdict = {
                    "verified": bool(res.get("verified")),
                    "confidence": int(max(0, min(100, int(res.get("confidence", 50))))),
                    "explanation": str(res.get("explanation") or "Evaluation completed."),
                }
                mode_used = "GEMINI"
        except Exception as exc:
            append_log(
                logs,
                agent="DETECTIVE AGENT",
                action="FALLBACK_TRIGGERED",
                message=f"Gemini evaluation failed ({type(exc).__name__}); running local semantic keyword verifier.",
                details={"error": str(exc)[:180]},
                mode="MOCK",
            )

    if not verdict:
        verdict = _mock_evaluate_answers(found_item, answers)
        mode_used = "MOCK"

    append_log(
        logs,
        agent="DETECTIVE AGENT",
        action="OWNERSHIP_VERIFIED" if verdict["verified"] else "IMPOSTOR_BLOCKED",
        message=(
            f"VERIFIED ({verdict['confidence']}%): {verdict['explanation']}"
            if verdict["verified"]
            else f"VERIFICATION FAILED ({verdict['confidence']}%): {verdict['explanation']}"
        ),
        details={
            "verified": verdict["verified"],
            "confidence": verdict["confidence"],
            "ground_truth_checked": hidden_detail,
        },
        mode=mode_used,
    )
    return verdict


# ---------------------------------------------------------------------------
# 4. Recovery Coordinator Agent
# ---------------------------------------------------------------------------

def _resolve_pickup_desk(found_location: str) -> str:
    loc = found_location.lower()
    if "library" in loc:
        return "Main Library — 1st Floor Circulation & Lost-and-Found Desk"
    if "cafeteria" in loc or "union" in loc:
        return "Student Union — Ground Floor Security Kiosk"
    if "auditorium" in loc:
        return "Main Auditorium — Box Office & Concierge Counter"
    if "lab" in loc or "engineering" in loc:
        return "Engineering Hall — Room 101 Security Locker"
    return f"Central Campus Safety Office (near {found_location})"


def coordinator_agent(
    found_item: Dict[str, Any],
    lost_report: Dict[str, Any],
    match: Dict[str, Any],
    logs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Marks recovery complete, issues LFD-XXXX handoff code, and crafts pickup notification."""
    handoff_code = f"LFD-{random.randint(1000, 9999)}"
    pickup_location = _resolve_pickup_desk(found_item.get("location", "Campus Hub"))

    mode_used = "MOCK"
    notification_message = None

    if _get_client() is not None:
        try:
            prompt = f"""
You are the Recovery Coordinator Agent for "The Lost & Found Detective".
Ownership has been verified! Write a concise, friendly simulated instant notification message (3-4 sentences) for the owner confirming recovery, stating the Pickup Handoff Code ({handoff_code}), the pickup location ({pickup_location}), and reminding them to bring a student/photo ID.
Return ONLY valid JSON:
{{
  "notification_message": "string"
}}
Item: {found_item.get('title')}
Claimant Contact: {lost_report.get('contact')}
Finder Contact: {found_item.get('contact')}
""".strip()
            res = _call_gemini_json(prompt)
            if res and res.get("notification_message"):
                notification_message = str(res["notification_message"])
                mode_used = "GEMINI"
        except Exception:
            notification_message = None

    if not notification_message:
        notification_message = (
            f"Good news {lost_report.get('contact', 'Owner')}! Your '{found_item.get('title')}' "
            f"has been verified and cleared for pickup at {pickup_location}. "
            f"Present Pickup Handoff Code {handoff_code} and your Campus ID within 48 hours. "
            f"(Finder {found_item.get('contact', 'Campus Staff')} has been notified of successful return.)"
        )
        mode_used = "MOCK"

    # Mutate records to RECOVERED state
    found_item["status"] = "RECOVERED"
    lost_report["status"] = "RECOVERED"
    match["status"] = "RECOVERED"
    match["handoff_code"] = handoff_code
    match["pickup_location"] = pickup_location
    match["notification_message"] = notification_message

    result = {
        "status": "RECOVERED",
        "handoff_code": handoff_code,
        "pickup_location": pickup_location,
        "notification_message": notification_message,
    }

    append_log(
        logs,
        agent="COORDINATOR AGENT",
        action="RECOVERY_COORDINATED",
        message=f"Marked '{found_item.get('title')}' as RECOVERED and issued handoff code {handoff_code}.",
        details=result,
        mode=mode_used,
    )
    return result

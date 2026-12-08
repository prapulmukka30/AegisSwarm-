import json
import re
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents import (
    GEMINI_MODEL,
    coordinator_agent,
    detective_agent,
    get_ai_mode,
    matcher_agent,
    vision_agent,
)
from seed_data import build_initial_seed_data, ensure_seed_images

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data.json"
UPLOADS_DIR = BASE_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"

_DB_LOCK = threading.Lock()


def _ensure_dirs() -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)


def _save_db(db: Dict[str, Any]) -> None:
    DATA_FILE.write_text(json.dumps(db, indent=2), encoding="utf-8")


def load_db() -> Dict[str, Any]:
    _ensure_dirs()
    ensure_seed_images(UPLOADS_DIR)

    if not DATA_FILE.exists():
        seeded = build_initial_seed_data(UPLOADS_DIR)
        _save_db(seeded)
        return seeded

    raw = DATA_FILE.read_text(encoding="utf-8").strip()
    if not raw:
        seeded = build_initial_seed_data(UPLOADS_DIR)
        _save_db(seeded)
        return seeded

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        seeded = build_initial_seed_data(UPLOADS_DIR)
        _save_db(seeded)
        return seeded

    if (
        not isinstance(data, dict)
        or (not data.get("found_items") and not data.get("lost_reports"))
    ):
        seeded = build_initial_seed_data(UPLOADS_DIR)
        _save_db(seeded)
        return seeded

    data.setdefault("found_items", [])
    data.setdefault("lost_reports", [])
    data.setdefault("matches", [])
    data.setdefault("agent_logs", [])
    return data


def _sanitize_public_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Return an item copy safe for match cards without exposing hidden_detail."""
    copied = dict(item)
    extracted = dict(item.get("extracted", {}))
    extracted.pop("hidden_detail", None)
    copied["extracted"] = extracted
    return copied


def _build_state_payload(db: Dict[str, Any]) -> Dict[str, Any]:
    found_map = {item["id"]: item for item in db.get("found_items", [])}
    lost_map = {item["id"]: item for item in db.get("lost_reports", [])}

    enriched_matches = []
    for m in db.get("matches", []):
        f_item = found_map.get(m.get("found_id"))
        l_item = lost_map.get(m.get("lost_id"))
        if not f_item or not l_item:
            continue
        enriched_matches.append(
            {
                **m,
                "found_item": _sanitize_public_item(f_item),
                "lost_report": _sanitize_public_item(l_item),
            }
        )

    # Sort matches: actionable high-confidence first, then recovered/lower
    enriched_matches.sort(
        key=lambda x: (
            0 if x.get("status") == "RECOVERED" else 1,
            x.get("confidence_score", 0),
        ),
        reverse=True,
    )

    return {
        "ai_mode": get_ai_mode(),
        "model": GEMINI_MODEL,
        "found_items": db.get("found_items", []),
        "lost_reports": db.get("lost_reports", []),
        "matches": enriched_matches,
        "agent_logs": db.get("agent_logs", []),
    }


def _create_fallback_svg(title: str, report_type: str) -> str:
    filename = f"upload_{uuid.uuid4().hex[:8]}.svg"
    accent = "#10b981" if report_type == "found" else "#f43f5e"
    label = "FOUND ITEM" if report_type == "found" else "LOST REPORT"
    safe_title = re.sub(r"[<>&\"']", "", title)[:28]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">
  <rect width="320" height="220" rx="16" fill="#0f172a"/>
  <rect x="24" y="24" width="272" height="172" rx="14" fill="#1e293b" stroke="{accent}" stroke-width="2" stroke-dasharray="6 4"/>
  <text x="160" y="96" text-anchor="middle" fill="{accent}" font-family="sans-serif" font-size="13" font-weight="700">{label}</text>
  <text x="160" y="124" text-anchor="middle" fill="#e2e8f0" font-family="sans-serif" font-size="14" font-weight="600">{safe_title}</text>
  <text x="160" y="152" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="11">No photo uploaded · Text intake analyzed</text>
</svg>"""
    (UPLOADS_DIR / filename).write_text(svg, encoding="utf-8")
    return f"/uploads/{filename}"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    with _DB_LOCK:
        load_db()
    yield


app = FastAPI(
    title="The Lost & Found Detective",
    description="Multi-Agent AI Lost & Found Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_ensure_dirs()
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class VerifyStartRequest(BaseModel):
    match_id: str


class VerifySubmitRequest(BaseModel):
    match_id: str
    answers: List[str]


@app.get("/")
async def serve_dashboard():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend static/index.html not found.")
    return FileResponse(index_path)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "ai_mode": get_ai_mode(),
        "model": GEMINI_MODEL,
    }


@app.get("/api/state")
async def get_state():
    with _DB_LOCK:
        db = load_db()
        return _build_state_payload(db)


@app.post("/api/report")
async def submit_report(
    report_type: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    contact: str = Form(...),
    timestamp: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
):
    rtype = report_type.strip().lower()
    if rtype not in ("found", "lost"):
        raise HTTPException(status_code=400, detail="report_type must be 'found' or 'lost'.")

    ts = (timestamp or "").strip() or datetime.now().strftime("%Y-%m-%dT%H:%M")

    with _DB_LOCK:
        db = load_db()

        saved_disk_path: Optional[Path] = None
        if image and image.filename:
            ext = Path(image.filename).suffix.lower() or ".png"
            if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}:
                ext = ".png"
            safe_name = f"{rtype}_{uuid.uuid4().hex[:10]}{ext}"
            saved_disk_path = UPLOADS_DIR / safe_name
            content = await image.read()
            if content:
                saved_disk_path.write_bytes(content)
                image_url = f"/uploads/{safe_name}"
            else:
                saved_disk_path = None
                image_url = _create_fallback_svg(title, rtype)
        else:
            image_url = _create_fallback_svg(title, rtype)

        extracted = vision_agent(
            image_path=str(saved_disk_path) if saved_disk_path else None,
            title=title.strip(),
            description=description.strip(),
            location=location.strip(),
            timestamp=ts,
            contact=contact.strip(),
            report_type=rtype,
            logs=db["agent_logs"],
        )

        new_item = {
            "id": f"{rtype}-{uuid.uuid4().hex[:8]}",
            "title": title.strip(),
            "description": description.strip(),
            "location": location.strip(),
            "timestamp": ts,
            "contact": contact.strip(),
            "image_url": image_url,
            "status": "OPEN",
            "extracted": extracted,
        }

        if rtype == "found":
            db["found_items"].insert(0, new_item)
            opposite_pool = db["lost_reports"]
        else:
            db["lost_reports"].insert(0, new_item)
            opposite_pool = db["found_items"]

        new_matches = matcher_agent(
            new_item=new_item,
            report_type=rtype,
            opposite_pool=opposite_pool,
            logs=db["agent_logs"],
        )

        existing_pairs = {(m["found_id"], m["lost_id"]) for m in db["matches"]}
        added_matches = []
        for cand in new_matches:
            pair = (cand["found_id"], cand["lost_id"])
            if pair not in existing_pairs:
                db["matches"].append(cand)
                existing_pairs.add(pair)
                added_matches.append(cand)

        _save_db(db)
        return {
            "item": new_item,
            "new_matches": added_matches,
            "state": _build_state_payload(db),
        }


@app.post("/api/verify/start")
async def start_verification(payload: VerifyStartRequest):
    with _DB_LOCK:
        db = load_db()
        match = next((m for m in db["matches"] if m["id"] == payload.match_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="Match not found.")
        if match.get("confidence_score", 0) <= 60:
            raise HTTPException(
                status_code=400,
                detail="Match confidence must be above 60% to initiate Detective Verification.",
            )
        if match.get("status") == "RECOVERED":
            raise HTTPException(status_code=400, detail="This item has already been recovered.")

        found_item = next((f for f in db["found_items"] if f["id"] == match["found_id"]), None)
        lost_report = next((l for l in db["lost_reports"] if l["id"] == match["lost_id"]), None)
        if not found_item or not lost_report:
            raise HTTPException(status_code=404, detail="Linked Found/Lost record missing.")
        if found_item.get("status") == "RECOVERED":
            raise HTTPException(
                status_code=400,
                detail="The Found Item in this match has already been claimed and recovered.",
            )

        res = detective_agent(
            found_item=found_item,
            lost_report=lost_report,
            match=match,
            logs=db["agent_logs"],
        )
        match["verification_questions"] = res["questions"]
        _save_db(db)
        return {
            "match_id": match["id"],
            "questions": res["questions"],
            "state": _build_state_payload(db),
        }


@app.post("/api/verify/submit")
async def submit_verification(payload: VerifySubmitRequest):
    with _DB_LOCK:
        db = load_db()
        match = next((m for m in db["matches"] if m["id"] == payload.match_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="Match not found.")

        found_item = next((f for f in db["found_items"] if f["id"] == match["found_id"]), None)
        lost_report = next((l for l in db["lost_reports"] if l["id"] == match["lost_id"]), None)
        if not found_item or not lost_report:
            raise HTTPException(status_code=404, detail="Linked Found/Lost record missing.")
        if found_item.get("status") == "RECOVERED":
            raise HTTPException(status_code=400, detail="Item already recovered.")

        questions = match.get("verification_questions", [])
        verdict = detective_agent(
            found_item=found_item,
            lost_report=lost_report,
            match=match,
            logs=db["agent_logs"],
            answers=payload.answers,
            questions=questions,
        )

        recovery = None
        if verdict["verified"]:
            recovery = coordinator_agent(
                found_item=found_item,
                lost_report=lost_report,
                match=match,
                logs=db["agent_logs"],
            )
            match["verification_result"] = verdict
            # Mark competing matches on the same found_item or lost_report as closed
            for other in db["matches"]:
                if other["id"] != match["id"] and (
                    other["found_id"] == found_item["id"]
                    or other["lost_id"] == lost_report["id"]
                ):
                    if other.get("status") != "RECOVERED":
                        other["status"] = "CLOSED_ITEM_RECOVERED"
        else:
            match["last_failed_attempt"] = {
                "confidence": verdict["confidence"],
                "explanation": verdict["explanation"],
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            }

        _save_db(db)
        return {
            "match_id": match["id"],
            "verified": verdict["verified"],
            "confidence": verdict["confidence"],
            "explanation": verdict["explanation"],
            "recovery": recovery,
            "state": _build_state_payload(db),
        }


@app.post("/api/reset-demo")
async def reset_demo():
    with _DB_LOCK:
        seeded = build_initial_seed_data(UPLOADS_DIR)
        _save_db(seeded)
        return {"status": "reset", "state": _build_state_payload(seeded)}

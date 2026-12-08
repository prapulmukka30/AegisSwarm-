"""FastAPI backend for PS 01: The Lost & Found Detective."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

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
from seed_data import build_seed_store

BASE_DIR = Path(__file__).resolve().parent
STORE_FILE = BASE_DIR / "store.json"
UPLOADS_DIR = BASE_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="PS 01: The Lost & Found Detective", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def load_store() -> Dict[str, Any]:
    if not STORE_FILE.exists():
        seeded = build_seed_store(UPLOADS_DIR)
        save_store(seeded)
        return seeded
    try:
        raw = STORE_FILE.read_text(encoding="utf-8").strip()
        if not raw:
            raise ValueError("Empty store.json")
        data = json.loads(raw)
        if not data.get("found_items") and not data.get("lost_reports"):
            raise ValueError("Empty collections")
        data.setdefault("found_items", [])
        data.setdefault("lost_reports", [])
        data.setdefault("matches", [])
        data.setdefault("verification_sessions", {})
        data.setdefault("agent_logs", [])
        return data
    except Exception:
        seeded = build_seed_store(UPLOADS_DIR)
        save_store(seeded)
        return seeded


def save_store(data: Dict[str, Any]) -> None:
    STORE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _find_by_id(records: List[Dict[str, Any]], record_id: str) -> Dict[str, Any] | None:
    for rec in records:
        if rec.get("id") == record_id:
            return rec
    return None


def _sanitize_found_public(item: Dict[str, Any]) -> Dict[str, Any]:
    ext = item.get("extracted", {})
    return {
        **item,
        "extracted": {k: v for k, v in ext.items() if k != "private_verification_anchors"},
        "anchors_sealed": len(ext.get("private_verification_anchors", [])),
    }


def _public_state(data: Dict[str, Any]) -> Dict[str, Any]:
    found_map = {f["id"]: f for f in data.get("found_items", [])}
    lost_map = {l["id"]: l for l in data.get("lost_reports", [])}
    sessions = data.get("verification_sessions", {})

    enriched_matches = []
    for m in data.get("matches", []):
        f_obj = found_map.get(m.get("found_id"))
        l_obj = lost_map.get(m.get("lost_id"))
        if not f_obj or not l_obj:
            continue
        enriched_matches.append(
            {
                **m,
                "found_item": _sanitize_found_public(f_obj),
                "lost_report": l_obj,
                "session": sessions.get(m["id"]),
            }
        )

    enriched_matches.sort(
        key=lambda x: (x.get("status") == "RECOVERED", -x.get("confidence_score", 0))
    )

    return {
        "ai_mode": get_ai_mode(),
        "model": GEMINI_MODEL,
        "found_items": [_sanitize_found_public(f) for f in data.get("found_items", [])],
        "lost_reports": data.get("lost_reports", []),
        "matches": enriched_matches,
        "agent_logs": data.get("agent_logs", [])[-150:],
    }


@app.on_event("startup")
def on_startup() -> None:
    load_store()


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="static/index.html not found")
    return FileResponse(index_path)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "ai_mode": get_ai_mode(), "model": GEMINI_MODEL}


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    return _public_state(load_store())


@app.post("/api/reset-demo")
def reset_demo() -> Dict[str, Any]:
    seeded = build_seed_store(UPLOADS_DIR)
    save_store(seeded)
    return {"status": "reset", "state": _public_state(seeded)}


@app.post("/api/report")
async def submit_report(
    report_type: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    contact: str = Form(...),
    timestamp: str = Form(""),
    image: UploadFile | None = File(None),
) -> Dict[str, Any]:
    rtype = report_type.strip().lower()
    if rtype not in {"found", "lost"}:
        raise HTTPException(status_code=400, detail="report_type must be 'found' or 'lost'")

    data = load_store()
    ts = timestamp.strip() or datetime.now().isoformat(timespec="seconds")

    saved_path: str | None = None
    image_url = "/uploads/seed_herschel_backpack.svg" if rtype == "found" else "/uploads/seed_lost_backpack.svg"

    if image is not None and image.filename:
        ext = Path(image.filename).suffix.lower() or ".png"
        safe_name = f"upload_{rtype}_{uuid.uuid4().hex[:8]}{ext}"
        dest = UPLOADS_DIR / safe_name
        raw_bytes = await image.read()
        if raw_bytes:
            dest.write_bytes(raw_bytes)
            saved_path = str(dest)
            image_url = f"/uploads/{safe_name}"

    extracted = vision_agent(
        image_path=saved_path,
        title=title.strip(),
        description=description.strip(),
        location=location.strip(),
        timestamp=ts,
        contact=contact.strip(),
        report_type=rtype,
        logs=data["agent_logs"],
    )

    new_id = f"{rtype}-{uuid.uuid4().hex[:6]}"
    record = {
        "id": new_id,
        "report_type": rtype,
        "title": title.strip(),
        "description": description.strip(),
        "location": location.strip(),
        "timestamp": extracted.get("timestamp_iso", ts),
        "contact": contact.strip(),
        "image_url": image_url,
        "status": "OPEN",
        "extracted": extracted,
    }

    if rtype == "found":
        data["found_items"].insert(0, record)
        opposite_pool = data["lost_reports"]
    else:
        data["lost_reports"].insert(0, record)
        opposite_pool = data["found_items"]

    new_matches = matcher_agent(
        new_item=record,
        report_type=rtype,
        opposite_pool=opposite_pool,
        logs=data["agent_logs"],
    )
    data["matches"] = new_matches + data["matches"]
    save_store(data)

    return {
        "item": _sanitize_found_public(record) if rtype == "found" else record,
        "new_matches": new_matches,
        "state": _public_state(data),
    }


class VerifyStartPayload(BaseModel):
    match_id: str


@app.post("/api/verify/start")
def start_verification(payload: VerifyStartPayload) -> Dict[str, Any]:
    data = load_store()
    match = _find_by_id(data["matches"], payload.match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    found_item = _find_by_id(data["found_items"], match["found_id"])
    lost_report = _find_by_id(data["lost_reports"], match["lost_id"])
    if not found_item or not lost_report:
        raise HTTPException(status_code=404, detail="Linked item missing")
    if found_item.get("status") == "RECOVERED":
        raise HTTPException(status_code=400, detail="Item already recovered")

    challenge = detective_agent(
        found_item=found_item,
        lost_report=lost_report,
        match=match,
        logs=data["agent_logs"],
        answers=None,
    )

    data["verification_sessions"][payload.match_id] = {
        "match_id": payload.match_id,
        "questions": challenge["questions"],
        "status": "AWAITING_ANSWERS",
        "verdict": None,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    save_store(data)
    return {
        "match_id": payload.match_id,
        "questions": challenge["questions"],
        "state": _public_state(data),
    }


class VerifySubmitPayload(BaseModel):
    match_id: str
    answers: List[str]


@app.post("/api/verify/submit")
def submit_verification(payload: VerifySubmitPayload) -> Dict[str, Any]:
    data = load_store()
    match = _find_by_id(data["matches"], payload.match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    found_item = _find_by_id(data["found_items"], match["found_id"])
    lost_report = _find_by_id(data["lost_reports"], match["lost_id"])
    if not found_item or not lost_report:
        raise HTTPException(status_code=404, detail="Linked item missing")

    session = data["verification_sessions"].get(payload.match_id, {})
    questions = session.get("questions") or []
    if not questions:
        challenge = detective_agent(
            found_item=found_item,
            lost_report=lost_report,
            match=match,
            logs=data["agent_logs"],
            answers=None,
        )
        questions = challenge["questions"]

    verdict = detective_agent(
        found_item=found_item,
        lost_report=lost_report,
        match=match,
        logs=data["agent_logs"],
        answers=payload.answers,
        questions=questions,
    )

    handoff_pass = None
    if verdict["is_verified"]:
        handoff_pass = coordinator_agent(
            found_item=found_item,
            lost_report=lost_report,
            match=match,
            logs=data["agent_logs"],
        )
        for other in data["matches"]:
            if other["id"] != match["id"] and (
                other["found_id"] == found_item["id"] or other["lost_id"] == lost_report["id"]
            ):
                if other.get("status") != "RECOVERED":
                    other["status"] = "CLOSED_ITEM_RECOVERED"
        data["verification_sessions"][payload.match_id] = {
            "match_id": payload.match_id,
            "questions": questions,
            "answers": payload.answers,
            "status": "VERIFIED",
            "verdict": verdict,
            "handoff_pass": handoff_pass,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
    else:
        data["verification_sessions"][payload.match_id] = {
            "match_id": payload.match_id,
            "questions": questions,
            "answers": payload.answers,
            "status": "REJECTED",
            "verdict": verdict,
            "handoff_pass": None,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }

    save_store(data)
    return {
        "match_id": payload.match_id,
        "is_verified": verdict["is_verified"],
        "verification_score": verdict["verification_score"],
        "verdict_reason": verdict["verdict_reason"],
        "handoff_pass": handoff_pass,
        "state": _public_state(data),
    }

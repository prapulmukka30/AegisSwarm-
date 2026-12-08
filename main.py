"""FastAPI backend for PS 02 — 100% Real Geospatial APIs, OSRM & ChromaDB."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db_chroma
from live_feeds import fetch_global_disasters, fetch_open_meteo, fetch_overpass_infrastructure
from swarm_agents import (
    dispatch_real_mission,
    emit_swarm_event,
    sentinel_evaluate_weather,
    sentinel_inject_map_hazard,
    supervisor_sitrep,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
if not STATIC_DIR.exists():
    STATIC_DIR.mkdir(parents=True, exist_ok=True)

PRESET_CITIES: Dict[str, Dict[str, Any]] = {
    "hyderabad": {"name": "Hyderabad, India", "lat": 17.3850, "lng": 78.4867},
    "bengaluru": {"name": "Bengaluru, India", "lat": 12.9716, "lng": 77.5946},
    "mumbai": {"name": "Mumbai, India", "lat": 19.0760, "lng": 72.8777},
    "chennai": {"name": "Chennai, India", "lat": 13.0827, "lng": 80.2707},
    "delhi": {"name": "New Delhi, India", "lat": 28.6139, "lng": 77.2090},
}

# Active runtime state (all infrastructure & memory persisted in ChromaDB)
RUNTIME: Dict[str, Any] = {
    "city_key": "hyderabad",
    "city": PRESET_CITIES["hyderabad"],
    "weather": {},
    "global_disasters": [],
    "local_hazards": [],
    "vehicles": [],
    "manifests": [],
    "reroutes_executed": 0,
    "people_served": 0,
    "latest_sitrep": "Initializing live geospatial feeds...",
}

_INIT_LOCK = asyncio.Lock()


async def ensure_initialized() -> None:
    counts = db_chroma.get_collection_counts()
    if counts["suppliers"] > 0 and counts["shelters"] > 0 and RUNTIME.get("weather"):
        return
    async with _INIT_LOCK:
        counts = db_chroma.get_collection_counts()
        if counts["suppliers"] == 0 or counts["shelters"] == 0 or not RUNTIME.get("weather"):
            await initialize_region(RUNTIME.get("city_key", "hyderabad"), force_overpass=False)


async def initialize_region(city_key: str = "hyderabad", force_overpass: bool = False) -> None:
    city = PRESET_CITIES.get(city_key.lower(), PRESET_CITIES["hyderabad"])
    RUNTIME["city_key"] = city_key.lower() if city_key.lower() in PRESET_CITIES else "hyderabad"
    RUNTIME["city"] = city
    RUNTIME["local_hazards"] = []
    RUNTIME["vehicles"] = []
    RUNTIME["manifests"] = []
    RUNTIME["reroutes_executed"] = 0

    if force_overpass:
        db_chroma.clear_infrastructure_collections()

    counts = db_chroma.get_collection_counts()
    if counts["suppliers"] == 0 or counts["shelters"] == 0:
        suppliers, shelters = await fetch_overpass_infrastructure(city["lat"], city["lng"])
        db_chroma.upsert_suppliers(suppliers)
        db_chroma.upsert_shelters(shelters)
        emit_swarm_event(
            agent_name="SUPPLY",
            handoff="OVERPASS -> CHROMADB",
            event_type="INFRASTRUCTURE_INDEXED",
            severity="INFO",
            reasoning=f"Fetched {len(suppliers)} real suppliers & {len(shelters)} real shelters around {city['name']} via Overpass OSM into ChromaDB.",
        )

    weather_task = fetch_open_meteo(city["lat"], city["lng"])
    disasters_task = fetch_global_disasters()
    weather, disasters = await asyncio.gather(weather_task, disasters_task, return_exceptions=True)

    if isinstance(weather, dict):
        RUNTIME["weather"] = weather
        await sentinel_evaluate_weather(weather, city["name"])

    if isinstance(disasters, list):
        RUNTIME["global_disasters"] = disasters
        for ev in disasters[:5]:
            db_chroma.upsert_incident(ev)

    # Dispatch 1 initial real OSRM mission if shelters exist
    shelters = db_chroma.get_all_shelters()
    if shelters and not RUNTIME["vehicles"]:
        try:
            await dispatch_real_mission(
                RUNTIME,
                shelter_id=shelters[0]["id"],
                supply_query="trauma medical kits and emergency supplies",
                item_type="Medical Kits",
                quantity=25,
            )
        except Exception:
            pass

    await supervisor_sitrep(RUNTIME, trigger="Region initialized")


async def _gps_loop() -> None:
    while True:
        await asyncio.sleep(1.5)
        for v in RUNTIME["vehicles"]:
            if v.get("status") not in ("IN_TRANSIT", "REROUTED"):
                continue
            coords = v.get("coords") or []
            if not coords:
                continue
            # Advance 2 polyline vertices per tick for smooth road-snapped progress
            step = max(1, len(coords) // 25)
            idx = min(len(coords) - 1, int(v.get("step_index", 0)) + step)
            v["step_index"] = idx
            v["lat"], v["lng"] = coords[idx][0], coords[idx][1]
            if idx == len(coords) - 1:
                v["status"] = "DELIVERED"
                RUNTIME["people_served"] += 150
                for m in RUNTIME["manifests"]:
                    if m["vehicle_id"] == v["id"] and m["status"] != "DELIVERED":
                        m["status"] = "DELIVERED"
                emit_swarm_event(
                    agent_name="DISPATCH",
                    handoff="DISPATCH -> SUPERVISOR",
                    event_type="DELIVERY_COMPLETE",
                    severity="SUCCESS",
                    reasoning=f"{v['id']} arrived at {v['dest_name']} via OSRM road network and delivered {v['cargo']}.",
                )


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await asyncio.wait_for(initialize_region("hyderabad", force_overpass=False), timeout=18.0)
    except Exception:
        pass
    task = None if os.getenv("VERCEL") else asyncio.create_task(_gps_loop())
    try:
        yield
    finally:
        if task:
            task.cancel()


app = FastAPI(title="PS 02: Real Geospatial Emergency Logistics Swarm", version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _build_state_payload() -> Dict[str, Any]:
    return {
        "city": RUNTIME["city"],
        "weather": RUNTIME["weather"],
        "global_disasters": RUNTIME["global_disasters"],
        "local_hazards": RUNTIME["local_hazards"],
        "suppliers": db_chroma.get_all_suppliers(),
        "shelters": db_chroma.get_all_shelters(),
        "vehicles": RUNTIME["vehicles"],
        "manifests": RUNTIME["manifests"],
        "reroutes_executed": RUNTIME["reroutes_executed"],
        "people_served": RUNTIME["people_served"],
        "latest_sitrep": RUNTIME["latest_sitrep"],
        "chroma_counts": db_chroma.get_collection_counts(),
        "swarm_logs": db_chroma.get_swarm_memory(limit=80),
    }


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="static/index.html not found")
    return FileResponse(index_path)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "chroma_counts": db_chroma.get_collection_counts()}


@app.get("/api/state")
async def get_state() -> Dict[str, Any]:
    await ensure_initialized()
    return _build_state_payload()


class RegionPayload(BaseModel):
    city_key: str


@app.post("/api/region/switch")
async def switch_region(payload: RegionPayload) -> Dict[str, Any]:
    if payload.city_key.lower() not in PRESET_CITIES:
        raise HTTPException(status_code=400, detail="Unsupported city key")
    await initialize_region(payload.city_key.lower(), force_overpass=True)
    return {"status": "switched", "state": _build_state_payload()}


class HazardClickPayload(BaseModel):
    lat: float
    lng: float
    radius_m: float = 700.0
    title: str = "Road Disruption / Flood Zone"


@app.post("/api/hazards/place")
async def place_hazard(payload: HazardClickPayload) -> Dict[str, Any]:
    await ensure_initialized()
    res = await sentinel_inject_map_hazard(
        RUNTIME, lat=payload.lat, lng=payload.lng, radius_m=payload.radius_m, title=payload.title
    )
    return {"result": res, "state": _build_state_payload()}


@app.post("/api/hazards/clear")
async def clear_hazards() -> Dict[str, Any]:
    RUNTIME["local_hazards"] = []
    emit_swarm_event(
        agent_name="SENTINEL",
        handoff="SENTINEL -> ROUTING",
        event_type="HAZARDS_CLEARED",
        severity="SUCCESS",
        reasoning="Cleared all localized road disruption zones.",
    )
    return {"status": "cleared", "state": _build_state_payload()}


class OrderPayload(BaseModel):
    shelter_id: str
    supply_query: str
    item_type: str
    quantity: int


@app.post("/api/orders")
async def create_order(payload: OrderPayload) -> Dict[str, Any]:
    if payload.quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be positive")
    await ensure_initialized()
    try:
        manifest = await dispatch_real_mission(
            RUNTIME,
            shelter_id=payload.shelter_id,
            supply_query=payload.supply_query,
            item_type=payload.item_type,
            quantity=payload.quantity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OSRM/API error: {exc}")
    return {"manifest": manifest, "state": _build_state_payload()}


@app.post("/api/weather/refresh")
async def refresh_weather() -> Dict[str, Any]:
    city = RUNTIME["city"]
    weather = await fetch_open_meteo(city["lat"], city["lng"])
    RUNTIME["weather"] = weather
    await sentinel_evaluate_weather(weather, city["name"])
    return {"weather": weather, "state": _build_state_payload()}

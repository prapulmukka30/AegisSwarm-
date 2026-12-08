"""FastAPI backend for PS 02: Autonomous Emergency Response & Supply Chain Logistics Swarm."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from swarm_agents import (
    advance_fleet_tick,
    append_swarm_log,
    dispatch_agent,
    hazard_agent,
    inventory_agent,
    routing_agent,
)

BASE_DIR = Path(__file__).resolve().parent
WORLD_FILE = Path("/tmp/world_state.json") if os.getenv("VERCEL") else (BASE_DIR / "world_state.json")
STATIC_DIR = BASE_DIR / "static"
if not STATIC_DIR.exists():
    STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="PS 02: Emergency Logistics Swarm", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def build_initial_world_state() -> Dict[str, Any]:
    """Build deterministic regional crisis map, 4 warehouses, 4 camps, road graph, and active convoy."""
    road_nodes = [
        {"id": "n-west-wh", "label": "West Water Depot", "lat": 17.432, "lng": 78.415, "kind": "warehouse"},
        {"id": "n-central-wh", "label": "Central Med Hub", "lat": 17.428, "lng": 78.442, "kind": "warehouse"},
        {"id": "n-south-wh", "label": "South Ration Depot", "lat": 17.398, "lng": 78.445, "kind": "warehouse"},
        {"id": "n-north-wh", "label": "North Power Yard", "lat": 17.462, "lng": 78.432, "kind": "warehouse"},
        {"id": "n-junction-w", "label": "West Ring Junction", "lat": 17.416, "lng": 78.430, "kind": "junction"},
        {"id": "n-junction-s", "label": "South Bypass Hub", "lat": 17.404, "lng": 78.472, "kind": "junction"},
        {"id": "n-camp-river", "label": "Riverside Shelter", "lat": 17.426, "lng": 78.476, "kind": "camp"},
        {"id": "n-camp-east", "label": "Eastside High School", "lat": 17.438, "lng": 78.494, "kind": "camp"},
        {"id": "n-camp-north", "label": "North Ridge Camp", "lat": 17.456, "lng": 78.478, "kind": "camp"},
        {"id": "n-camp-stadium", "label": "Stadium Relief Zone", "lat": 17.408, "lng": 78.492, "kind": "camp"},
    ]

    road_edges = [
        {"id": "e-west-central", "name": "West-Central Expressway", "from": "n-west-wh", "to": "n-central-wh", "distance_km": 3.1, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-west-junc", "name": "West Ring Road", "from": "n-west-wh", "to": "n-junction-w", "distance_km": 2.6, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-central-junc", "name": "Midtown Connector", "from": "n-central-wh", "to": "n-junction-w", "distance_km": 2.1, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-junc-south", "name": "South Link Blvd", "from": "n-junction-w", "to": "n-south-wh", "distance_km": 2.8, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-south-bypass", "name": "South Elevated Bypass", "from": "n-south-wh", "to": "n-junction-s", "distance_km": 3.2, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-bypass-river", "name": "South River Embankment", "from": "n-junction-s", "to": "n-camp-river", "distance_km": 2.7, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-bypass-stadium", "name": "Stadium Causeway", "from": "n-junction-s", "to": "n-camp-stadium", "distance_km": 2.4, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-bridge-main", "name": "Main River Bridge", "from": "n-central-wh", "to": "n-camp-river", "distance_km": 3.5, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-river-east", "name": "East River Crossing", "from": "n-camp-river", "to": "n-camp-east", "distance_km": 2.4, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-stadium-east", "name": "Outer Ring East", "from": "n-camp-stadium", "to": "n-camp-east", "distance_km": 3.6, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-north-central", "name": "North-Central Arterial", "from": "n-north-wh", "to": "n-central-wh", "distance_km": 4.0, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-north-pass", "name": "North Ridge Highway", "from": "n-north-wh", "to": "n-camp-north", "distance_km": 4.8, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-hill-bypass", "name": "Hilltop Bypass", "from": "n-central-wh", "to": "n-camp-north", "distance_km": 5.1, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
        {"id": "e-east-north", "name": "East-North Corridor", "from": "n-camp-east", "to": "n-camp-north", "distance_km": 2.9, "base_risk": 1.0, "flood_risk": 1.0, "status": "OPEN"},
    ]

    warehouses = [
        {
            "id": "wh-central",
            "name": "Central Med Hub",
            "node_id": "n-central-wh",
            "lat": 17.428,
            "lng": 78.442,
            "stock": {"Medical Kits": 240, "Clean Water (L)": 1200, "Food Rations": 350, "Power Generators": 8},
        },
        {
            "id": "wh-west",
            "name": "West Water Depot",
            "node_id": "n-west-wh",
            "lat": 17.432,
            "lng": 78.415,
            "stock": {"Medical Kits": 90, "Clean Water (L)": 4500, "Food Rations": 600, "Power Generators": 4},
        },
        {
            "id": "wh-south",
            "name": "South Ration Depot",
            "node_id": "n-south-wh",
            "lat": 17.398,
            "lng": 78.445,
            "stock": {"Medical Kits": 110, "Clean Water (L)": 2200, "Food Rations": 1500, "Power Generators": 10},
        },
        {
            "id": "wh-north",
            "name": "North Power Yard",
            "node_id": "n-north-wh",
            "lat": 17.462,
            "lng": 78.432,
            "stock": {"Medical Kits": 60, "Clean Water (L)": 900, "Food Rations": 400, "Power Generators": 22},
        },
    ]

    camps = [
        {
            "id": "camp-river",
            "name": "Riverside Shelter",
            "node_id": "n-camp-river",
            "lat": 17.426,
            "lng": 78.476,
            "urgency": "CRITICAL",
            "deficits": {"Medical Kits": 40, "Clean Water (L)": 500, "Food Rations": 150, "Power Generators": 2},
        },
        {
            "id": "camp-east",
            "name": "Eastside High School",
            "node_id": "n-camp-east",
            "lat": 17.438,
            "lng": 78.494,
            "urgency": "HIGH",
            "deficits": {"Medical Kits": 25, "Clean Water (L)": 800, "Food Rations": 200, "Power Generators": 1},
        },
        {
            "id": "camp-north",
            "name": "North Ridge Camp",
            "node_id": "n-camp-north",
            "lat": 17.456,
            "lng": 78.478,
            "urgency": "HIGH",
            "deficits": {"Medical Kits": 15, "Clean Water (L)": 300, "Food Rations": 120, "Power Generators": 4},
        },
        {
            "id": "camp-stadium",
            "name": "Stadium Relief Zone",
            "node_id": "n-camp-stadium",
            "lat": 17.408,
            "lng": 78.492,
            "urgency": "MEDIUM",
            "deficits": {"Medical Kits": 20, "Clean Water (L)": 400, "Food Rations": 300, "Power Generators": 2},
        },
    ]

    trucks = [
        {"id": "TRK-01", "callsign": "Alpha Med-1", "status": "IDLE", "lat": 17.428, "lng": 78.442, "current_node": "n-central-wh"},
        {"id": "TRK-02", "callsign": "Bravo Aqua-2", "status": "IDLE", "lat": 17.432, "lng": 78.415, "current_node": "n-west-wh"},
        {"id": "TRK-03", "callsign": "Charlie Ration-3", "status": "IDLE", "lat": 17.398, "lng": 78.445, "current_node": "n-south-wh"},
        {"id": "TRK-04", "callsign": "Delta Volt-4", "status": "IDLE", "lat": 17.462, "lng": 78.432, "current_node": "n-north-wh"},
    ]

    world: Dict[str, Any] = {
        "road_nodes": road_nodes,
        "road_edges": road_edges,
        "warehouses": warehouses,
        "camps": camps,
        "trucks": trucks,
        "hazard_zones": [],
        "manifests": [],
        "swarm_logs": [],
    }

    append_swarm_log(
        world["swarm_logs"],
        agent="HAZARD",
        action="TELEMETRY_ONLINE",
        message="Regional sensor grid online: 14 road segments OPEN across 4 warehouses & 4 relief camps.",
        latency_ms=4,
    )

    # Seed 1 active convoy crossing Main River Bridge so triggering Flash Flood demonstrates live mid-transit reroute!
    alloc = inventory_agent(world, camp_id="camp-river", item_type="Medical Kits", quantity=40)
    route = routing_agent(world, origin_node=alloc["origin_node"], dest_node=alloc["dest_node"], reason="Initial critical dispatch")
    dispatch_agent(world, alloc, route)

    return world


def load_world() -> Dict[str, Any]:
    if not WORLD_FILE.exists():
        w = build_initial_world_state()
        save_world(w)
        return w
    try:
        raw = WORLD_FILE.read_text(encoding="utf-8").strip()
        if not raw:
            raise ValueError("Empty world_state.json")
        return json.loads(raw)
    except Exception:
        w = build_initial_world_state()
        save_world(w)
        return w


def save_world(world: Dict[str, Any]) -> None:
    WORLD_FILE.write_text(json.dumps(world, indent=2), encoding="utf-8")


@app.on_event("startup")
def on_startup() -> None:
    load_world()


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="static/index.html not found")
    return FileResponse(index_path)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "PS 02 Emergency Logistics Swarm"}


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    w = load_world()
    return {**w, "swarm_logs": w.get("swarm_logs", [])[-120:]}


@app.post("/api/reset-demo")
def reset_demo() -> Dict[str, Any]:
    w = build_initial_world_state()
    save_world(w)
    return {"status": "reset", "state": w}


class HazardRequest(BaseModel):
    scenario: str  # flash_flood_bridge | landslide_north | clear_all
    world_state: Dict[str, Any] | None = None


@app.post("/api/hazard/trigger")
def trigger_hazard(payload: HazardRequest) -> Dict[str, Any]:
    w = payload.world_state if payload.world_state else load_world()
    try:
        result = hazard_agent(w, payload.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    save_world(w)
    return {"result": result, "state": {**w, "swarm_logs": w["swarm_logs"][-120:]}}


class DispatchRequest(BaseModel):
    camp_id: str
    item_type: str
    quantity: int
    world_state: Dict[str, Any] | None = None


@app.post("/api/dispatch/request")
def create_dispatch(payload: DispatchRequest) -> Dict[str, Any]:
    if payload.quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be positive")
    w = payload.world_state if payload.world_state else load_world()
    try:
        alloc = inventory_agent(w, payload.camp_id, payload.item_type, payload.quantity)
        route = routing_agent(w, alloc["origin_node"], alloc["dest_node"], reason="Requested relief dispatch")
        if not route["reachable"]:
            raise HTTPException(status_code=400, detail="No safe unblocked route available to destination")
        manifest = dispatch_agent(w, alloc, route)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    save_world(w)
    return {"manifest": manifest, "state": {**w, "swarm_logs": w["swarm_logs"][-120:]}}


class StatePayload(BaseModel):
    world_state: Dict[str, Any] | None = None


@app.post("/api/dispatch/auto-fulfill")
def auto_fulfill_deficits(payload: StatePayload | None = None) -> Dict[str, Any]:
    w = payload.world_state if (payload and payload.world_state) else load_world()
    dispatched = []
    for camp in w["camps"]:
        for item_type, deficit in list(camp.get("deficits", {}).items()):
            if deficit > 0:
                try:
                    alloc = inventory_agent(w, camp["id"], item_type, deficit)
                    route = routing_agent(w, alloc["origin_node"], alloc["dest_node"], reason=f"Auto-fulfill {camp['urgency']} deficit")
                    if route["reachable"]:
                        dispatched.append(dispatch_agent(w, alloc, route))
                        break  # 1 primary dispatch per camp per click for clear visualization
                except ValueError:
                    continue
    save_world(w)
    return {"dispatched_count": len(dispatched), "state": {**w, "swarm_logs": w["swarm_logs"][-120:]}}


@app.post("/api/fleet/tick")
def fleet_tick(payload: StatePayload | None = None) -> Dict[str, Any]:
    w = payload.world_state if (payload and payload.world_state) else load_world()
    res = advance_fleet_tick(w)
    save_world(w)
    return {"tick": res, "state": {**w, "swarm_logs": w["swarm_logs"][-120:]}}

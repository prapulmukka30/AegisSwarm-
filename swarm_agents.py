"""5-Agent Real-Data Swarm Engine for PS 02.

Powered by:
- ChromaDB vector search & persistence (db_chroma.py)
- Live Open-Meteo + NASA EONET + USGS + Overpass OSM (live_feeds.py)
- Live OSRM road-snapped GeoJSON routing & detours (real_router.py)
- Optional Gemini AI sitrep synthesis (GEMINI_API_KEY in .env)
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

import db_chroma
from real_router import fetch_osrm_route, route_intersects_hazards

load_dotenv()

try:
    from google import genai
except Exception:  # pragma: no cover
    genai = None

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"


def _get_client():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key == "your_gemini_api_key_here" or genai is None:
        return None
    try:
        return genai.Client(api_key=key)
    except Exception:
        return None


def emit_swarm_event(
    agent_name: str,
    handoff: str,
    event_type: str,
    severity: str,
    reasoning: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    entry = {
        "id": f"sw-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "agent_name": agent_name.upper(),
        "handoff": handoff,
        "event_type": event_type,
        "severity": severity.upper(),
        "reasoning": reasoning,
        "payload": payload or {},
    }
    db_chroma.log_swarm_memory(entry)
    return entry


# ---------------------------------------------------------------------------
# 1. Weather & Hazard Sentinel Agent (SENTINEL)
# ---------------------------------------------------------------------------

async def sentinel_evaluate_weather(weather: Dict[str, Any], city_name: str) -> Dict[str, Any]:
    precip = float(weather.get("precipitation_mm") or 0.0)
    wind = float(weather.get("wind_speed_kmh") or 0.0)
    temp = weather.get("temperature_c")
    cond = weather.get("condition", "Unknown")

    if precip >= 15.0 or wind >= 55.0:
        severity = "CRITICAL"
        msg = (
            f"Live Open-Meteo alert for {city_name}: {cond} "
            f"({precip} mm precip, {wind} km/h wind, {temp}°C). High flood/disruption risk."
        )
    elif precip >= 3.0 or wind >= 35.0:
        severity = "WARNING"
        msg = (
            f"Live Open-Meteo advisory for {city_name}: {cond} "
            f"({precip} mm precip, {wind} km/h wind, {temp}°C). Monitoring road surfaces."
        )
    else:
        severity = "INFO"
        msg = (
            f"Live Open-Meteo telemetry for {city_name}: {cond} "
            f"({temp}°C, {precip} mm precip, {wind} km/h wind). Corridors nominal."
        )

    return emit_swarm_event(
        agent_name="SENTINEL",
        handoff="SENTINEL -> ROUTING",
        event_type="LIVE_WEATHER_TELEMETRY",
        severity=severity,
        reasoning=msg,
        payload=weather,
    )


async def sentinel_inject_map_hazard(
    runtime: Dict[str, Any],
    lat: float,
    lng: float,
    radius_m: float = 700.0,
    title: str = "Localized Road Disruption / Flood Zone",
) -> Dict[str, Any]:
    hazard = {
        "id": f"haz-{uuid.uuid4().hex[:6]}",
        "title": title,
        "category": "Localized Flood / Roadblock",
        "source": "Tactical Map Trigger",
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "radius_m": float(radius_m),
        "created_at": datetime.now().strftime("%H:%M:%S"),
    }
    runtime["local_hazards"].append(hazard)
    db_chroma.upsert_incident(hazard)

    similar = db_chroma.query_similar_incidents(title, n_results=2)
    emit_swarm_event(
        agent_name="SENTINEL",
        handoff="SENTINEL -> ROUTING",
        event_type="HAZARD_ZONE_PLACED",
        severity="CRITICAL",
        reasoning=(
            f"Placed {int(radius_m)}m disruption zone at ({hazard['lat']}, {hazard['lng']}). "
            f"Queried ChromaDB incidents_collection ({len(similar)} similar historical record(s))."
        ),
        payload={"hazard": hazard, "similar_incidents": similar},
    )

    rerouted = await routing_intercept_vehicles(runtime)
    await supervisor_sitrep(runtime, trigger=f"Hazard placed at ({hazard['lat']}, {hazard['lng']})")
    return {"hazard": hazard, "rerouted_count": rerouted}


# ---------------------------------------------------------------------------
# 2. Regional Supply & Demand Optimizer Agent (SUPPLY)
# ---------------------------------------------------------------------------

def supply_semantic_match(supply_query: str, item_type: str, quantity: int) -> Dict[str, Any]:
    """Query ChromaDB suppliers_collection semantically and reserve stock from best supplier."""
    matches = db_chroma.query_suppliers_semantic(supply_query, n_results=5)
    if not matches:
        raise ValueError("No suppliers indexed in ChromaDB")

    chosen = None
    for s in matches:
        if int(s["stock"].get(item_type, 0)) >= quantity:
            chosen = s
            break
    if not chosen:
        # Fallback to highest stock supplier
        matches.sort(key=lambda x: int(x["stock"].get(item_type, 0)), reverse=True)
        chosen = matches[0]
        avail = int(chosen["stock"].get(item_type, 0))
        if avail <= 0:
            raise ValueError(f"Zero stock remaining for {item_type} across Overpass suppliers")
        quantity = avail

    chosen["stock"][item_type] = max(0, int(chosen["stock"].get(item_type, 0)) - quantity)
    db_chroma.update_supplier_stock(chosen["id"], chosen["stock"])

    emit_swarm_event(
        agent_name="SUPPLY",
        handoff="SUPPLY -> ROUTING",
        event_type="CHROMA_SEMANTIC_MATCH",
        severity="INFO",
        reasoning=(
            f"ChromaDB semantic query '{supply_query}' matched {chosen['name']} ({chosen['kind']}, "
            f"distance={chosen.get('semantic_distance')}). Reserved {quantity}x {item_type}."
        ),
        payload={"supplier_id": chosen["id"], "item_type": item_type, "quantity": quantity},
    )
    return {"supplier": chosen, "quantity": quantity, "item_type": item_type}


# ---------------------------------------------------------------------------
# 3. Safe-Route Pathfinder Agent (ROUTING via Live OSRM)
# ---------------------------------------------------------------------------

async def routing_compute_osrm(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    hazards: List[Dict[str, Any]],
    context: str = "OSRM real road routing",
) -> Dict[str, Any]:
    route = await fetch_osrm_route(origin_lat, origin_lng, dest_lat, dest_lng, hazards=hazards)
    emit_swarm_event(
        agent_name="ROUTING",
        handoff="ROUTING -> DISPATCH",
        event_type="OSRM_DETOUR_COMPUTED" if route["rerouted"] else "OSRM_ROUTE_COMPUTED",
        severity="WARNING" if route["rerouted"] else "INFO",
        reasoning=(
            f"{context}: OSRM road path {route['distance_km']} km ({route['duration_min']} min)"
            + (
                f" — DETOURED around '{route['avoided_hazard']}' (baseline was {route['baseline_distance_km']} km / {route['baseline_duration_min']} min)."
                if route["rerouted"]
                else "."
            )
        ),
        payload={
            "distance_km": route["distance_km"],
            "duration_min": route["duration_min"],
            "rerouted": route["rerouted"],
        },
    )
    return route


async def routing_intercept_vehicles(runtime: Dict[str, Any]) -> int:
    rerouted = 0
    hazards = runtime["local_hazards"]
    for v in runtime["vehicles"]:
        if v.get("status") not in ("IN_TRANSIT", "REROUTED"):
            continue
        coords = v.get("coords") or []
        idx = int(v.get("step_index", 0))
        remaining_coords = coords[idx:]
        if route_intersects_hazards(remaining_coords, hazards):
            cur_lat, cur_lng = v["lat"], v["lng"]
            new_route = await routing_compute_osrm(
                cur_lat,
                cur_lng,
                v["dest_lat"],
                v["dest_lng"],
                hazards=hazards,
                context=f"Mid-transit OSRM reroute for {v['id']}",
            )
            v["coords"] = new_route["coords"]
            v["geojson"] = new_route["geojson"]
            v["step_index"] = 0
            v["distance_km"] = new_route["distance_km"]
            v["duration_min"] = new_route["duration_min"]
            v["status"] = "REROUTED"
            runtime["reroutes_executed"] += 1

            for m in runtime["manifests"]:
                if m["vehicle_id"] == v["id"] and m["status"] != "DELIVERED":
                    m["status"] = "REROUTED"
                    m["distance_km"] = new_route["distance_km"]
                    m["duration_min"] = new_route["duration_min"]
            rerouted += 1
    return rerouted


# ---------------------------------------------------------------------------
# 4. Fleet Dispatch & Logistics Coordinator Agent (DISPATCH)
# ---------------------------------------------------------------------------

async def dispatch_real_mission(
    runtime: Dict[str, Any],
    shelter_id: str,
    supply_query: str,
    item_type: str,
    quantity: int,
) -> Dict[str, Any]:
    shelters = db_chroma.get_all_shelters()
    shelter = next((s for s in shelters if s["id"] == shelter_id), None)
    if not shelter:
        raise ValueError(f"Shelter '{shelter_id}' not found in ChromaDB")

    alloc = supply_semantic_match(supply_query, item_type, quantity)
    sup = alloc["supplier"]
    actual_qty = alloc["quantity"]

    route = await routing_compute_osrm(
        sup["lat"],
        sup["lng"],
        shelter["lat"],
        shelter["lng"],
        hazards=runtime["local_hazards"],
        context=f"Dispatch {sup['name']} -> {shelter['name']}",
    )

    veh_id = f"VEH-{len(runtime['vehicles']) + 1:02d}"
    coords = route["coords"]
    vehicle = {
        "id": veh_id,
        "callsign": f"Relief Unit {len(runtime['vehicles']) + 1}",
        "origin_name": sup["name"],
        "dest_name": shelter["name"],
        "dest_lat": shelter["lat"],
        "dest_lng": shelter["lng"],
        "lat": coords[0][0],
        "lng": coords[0][1],
        "coords": coords,
        "geojson": route["geojson"],
        "baseline_geojson": route["baseline_geojson"],
        "step_index": 0,
        "distance_km": route["distance_km"],
        "duration_min": route["duration_min"],
        "cargo": f"{actual_qty}x {item_type}",
        "status": "REROUTED" if route["rerouted"] else "IN_TRANSIT",
    }
    runtime["vehicles"].append(vehicle)

    manifest = {
        "order_id": f"ORD-{uuid.uuid4().hex[:6].upper()}",
        "vehicle_id": veh_id,
        "supplier_name": sup["name"],
        "shelter_name": shelter["name"],
        "cargo": vehicle["cargo"],
        "distance_km": route["distance_km"],
        "duration_min": route["duration_min"],
        "baseline_duration_min": route["baseline_duration_min"],
        "rerouted": route["rerouted"],
        "status": vehicle["status"],
        "dispatched_at": datetime.now().strftime("%H:%M:%S"),
    }
    runtime["manifests"].insert(0, manifest)

    emit_swarm_event(
        agent_name="DISPATCH",
        handoff="DISPATCH -> FLEET",
        event_type="MISSION_DISPATCHED",
        severity="SUCCESS",
        reasoning=(
            f"Dispatched {veh_id} with {manifest['cargo']} from {sup['name']} → {shelter['name']} "
            f"via OSRM ({route['distance_km']} km, {route['duration_min']} min)."
        ),
        payload=manifest,
    )
    return manifest


# ---------------------------------------------------------------------------
# 5. Swarm Supervisor Agent (SUPERVISOR)
# ---------------------------------------------------------------------------

async def supervisor_sitrep(runtime: Dict[str, Any], trigger: str = "Live telemetry sync") -> str:
    counts = db_chroma.get_collection_counts()
    w = runtime.get("weather", {})
    active = sum(1 for v in runtime["vehicles"] if v["status"] in ("IN_TRANSIT", "REROUTED"))
    hazards_cnt = len(runtime["local_hazards"])

    sitrep = (
        f"{runtime['city']['name']} ({w.get('condition', 'Live')}, {w.get('temperature_c', '--')}°C): "
        f"{active} active OSRM convoy(s), {hazards_cnt} localized disruption(s), "
        f"{counts['suppliers']} Overpass suppliers & {counts['shelters']} shelters indexed in ChromaDB."
    )

    client = _get_client()
    if client is not None:
        try:
            resp = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=GEMINI_MODEL,
                    contents=f"In 1 concise sentence (<30 words), summarize this live emergency sitrep ({trigger}): {sitrep}",
                ),
                timeout=4.0,
            )
            if resp and resp.text:
                sitrep = resp.text.strip()
        except Exception:
            pass

    runtime["latest_sitrep"] = sitrep
    emit_swarm_event(
        agent_name="SUPERVISOR",
        handoff="SUPERVISOR -> COMMAND",
        event_type="SITREP_UPDATED",
        severity="WARNING" if hazards_cnt > 0 else "INFO",
        reasoning=sitrep,
        payload={"chroma_counts": counts},
    )
    return sitrep

"""PS 02: Autonomous Emergency Response & Supply Chain Logistics Swarm.

Four specialized agents communicating via structured JSON messages and
appending step-by-step decisions to `swarm_logs`:
1. hazard_agent    — Monitors disaster telemetry, blocks affected edges, emits HAZARD_ALERT
2. inventory_agent — Matches shelter deficits to nearest warehouse with stock & reserves qty
3. routing_agent   — Dijkstra shortest-path weighted by distance, flood risk & bridge status
4. dispatch_agent  — Assigns truck, tracks live coordinates, generates Relief Dispatch Manifest
"""

from __future__ import annotations

import heapq
import os
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

try:
    from google import genai
except Exception:  # pragma: no cover
    genai = None

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"


def _get_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here" or genai is None:
        return None
    try:
        return genai.Client(api_key=api_key)
    except Exception:
        return None


def append_swarm_log(
    logs: Optional[List[Dict[str, Any]]],
    agent: str,
    action: str,
    message: str,
    latency_ms: int = 1,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    now = datetime.now()
    entry = {
        "id": f"swlog-{uuid.uuid4().hex[:8]}",
        "timestamp": now.strftime("%H:%M:%S"),
        "agent": agent.upper(),  # HAZARD, INVENTORY, ROUTING, DISPATCH
        "action": action,
        "message": message,
        "latency_ms": max(1, int(latency_ms)),
        "payload": payload or {},
    }
    if logs is not None:
        logs.append(entry)
    return entry


# ---------------------------------------------------------------------------
# Agent 1: Hazard & Telemetry Monitor Agent
# ---------------------------------------------------------------------------

DISASTER_PRESETS: Dict[str, Dict[str, Any]] = {
    "flash_flood_bridge": {
        "id": "haz-flood-bridge",
        "title": "Flash Flood — Main River Bridge",
        "severity": "CRITICAL",
        "blocked_edges": ["e-bridge-main", "e-river-east"],
        "polygon": [
            [17.425, 78.448],
            [17.434, 78.458],
            [17.428, 78.472],
            [17.417, 78.464],
        ],
        "center": [17.426, 78.460],
        "alert_text": "FLASH FLOOD WARNING: River surge submerged Main Bridge & East River Crossing. Edges marked BLOCKED.",
    },
    "landslide_north": {
        "id": "haz-landslide-north",
        "title": "Landslide — North Ridge Highway",
        "severity": "HIGH",
        "blocked_edges": ["e-north-pass", "e-hill-bypass"],
        "polygon": [
            [17.452, 78.442],
            [17.462, 78.455],
            [17.454, 78.470],
            [17.445, 78.456],
        ],
        "center": [17.453, 78.456],
        "alert_text": "LANDSLIDE TELEMETRY: Debris blocked North Ridge Highway & Hill Bypass. Rerouting northern convoys.",
    },
}


def hazard_agent(
    world: Dict[str, Any],
    scenario: str,
) -> Dict[str, Any]:
    """Triggers or clears disaster polygons, marks road edges BLOCKED, and broadcasts HAZARD_ALERT."""
    t0 = time.perf_counter()
    logs = world["swarm_logs"]

    if scenario == "clear_all":
        for edge in world["road_edges"]:
            edge["status"] = "OPEN"
            edge["flood_risk"] = edge.get("base_risk", 1.0)
        world["hazard_zones"] = []
        append_swarm_log(
            logs,
            agent="HAZARD",
            action="ALL_CLEAR",
            message="All flood/landslide barriers cleared. All road segments restored to OPEN.",
            latency_ms=int((time.perf_counter() - t0) * 1000) + 2,
            payload={"blocked_edges": 0},
        )
        return {"status": "CLEARED", "blocked_edges": [], "rerouted_trucks": 0}

    preset = DISASTER_PRESETS.get(scenario)
    if not preset:
        raise ValueError(f"Unknown hazard scenario: {scenario}")

    # Idempotently add hazard polygon
    existing_ids = {h["id"] for h in world["hazard_zones"]}
    if preset["id"] not in existing_ids:
        world["hazard_zones"].append(
            {
                "id": preset["id"],
                "title": preset["title"],
                "severity": preset["severity"],
                "polygon": preset["polygon"],
                "center": preset["center"],
                "blocked_edges": preset["blocked_edges"],
                "triggered_at": datetime.now().strftime("%H:%M:%S"),
            }
        )

    blocked_names = []
    for edge in world["road_edges"]:
        if edge["id"] in preset["blocked_edges"]:
            edge["status"] = "BLOCKED"
            edge["flood_risk"] = 999.0
            blocked_names.append(edge["name"])

    alert_payload = {
        "event": "HAZARD_ALERT",
        "severity": preset["severity"],
        "hazard_id": preset["id"],
        "blocked_edge_ids": preset["blocked_edges"],
        "blocked_roads": blocked_names,
    }
    append_swarm_log(
        logs,
        agent="HAZARD",
        action="HAZARD_ALERT",
        message=preset["alert_text"],
        latency_ms=int((time.perf_counter() - t0) * 1000) + 3,
        payload=alert_payload,
    )

    # Check if any active trucks in transit are using newly blocked edges -> mid-transit reroute!
    rerouted_count = 0
    for truck in world["trucks"]:
        if truck.get("status") not in ("IN_TRANSIT", "DISPATCHED", "REROUTED"):
            continue
        if any(eid in preset["blocked_edges"] for eid in truck.get("edge_ids", [])):
            current_node = truck.get("current_node") or truck["origin_node"]
            dest_node = truck["dest_node"]
            new_route = routing_agent(
                world,
                origin_node=current_node,
                dest_node=dest_node,
                baseline_eta_min=truck.get("original_eta_min"),
                reason=f"Mid-transit detour avoiding {preset['title']}",
            )
            if new_route["reachable"]:
                truck["path_nodes"] = new_route["path_nodes"]
                truck["path_coords"] = new_route["path_coords"]
                truck["edge_ids"] = new_route["edge_ids"]
                truck["step_index"] = 0
                truck["safe_eta_min"] = new_route["safe_eta_min"]
                truck["status"] = "REROUTED"
                # Update linked manifest
                for m in world["manifests"]:
                    if m["truck_id"] == truck["id"] and m["status"] != "DELIVERED":
                        m["status"] = "REROUTED"
                        m["safe_eta_min"] = new_route["safe_eta_min"]
                        m["waypoints"] = new_route["waypoints"]
                        m["detour_note"] = f"Rerouted around {preset['title']}"
                rerouted_count += 1

    return {
        "status": "HAZARD_ACTIVE",
        "hazard": preset["title"],
        "blocked_edges": preset["blocked_edges"],
        "rerouted_trucks": rerouted_count,
    }


# ---------------------------------------------------------------------------
# Agent 2: Regional Inventory & Supplier Agent
# ---------------------------------------------------------------------------

def inventory_agent(
    world: Dict[str, Any],
    camp_id: str,
    item_type: str,
    quantity: int,
) -> Dict[str, Any]:
    """Matches a relief camp deficit to the optimal warehouse with sufficient stock and reserves it."""
    t0 = time.perf_counter()
    logs = world["swarm_logs"]

    camp = next((c for c in world["camps"] if c["id"] == camp_id), None)
    if not camp:
        raise ValueError(f"Relief camp '{camp_id}' not found")

    # Find warehouses with sufficient stock, ranked by shortest safe route ETA (or straight distance)
    eligible: List[Tuple[float, Dict[str, Any], Dict[str, Any]]] = []
    for wh in world["warehouses"]:
        avail = wh["stock"].get(item_type, 0)
        if avail >= quantity:
            route_preview = routing_agent(
                world,
                origin_node=wh["node_id"],
                dest_node=camp["node_id"],
                log_result=False,
            )
            if route_preview["reachable"]:
                eligible.append((route_preview["safe_eta_min"], wh, route_preview))

    if not eligible:
        append_swarm_log(
            logs,
            agent="INVENTORY",
            action="STOCK_SHORTAGE",
            message=f"No reachable warehouse has {quantity}x {item_type} for {camp['name']}.",
            latency_ms=int((time.perf_counter() - t0) * 1000) + 2,
            payload={"camp_id": camp_id, "item": item_type, "requested": quantity},
        )
        raise ValueError(f"No reachable warehouse has {quantity} units of {item_type}")

    eligible.sort(key=lambda x: x[0])
    best_eta, chosen_wh, _ = eligible[0]

    # Reserve inventory
    chosen_wh["stock"][item_type] -= quantity
    camp["deficits"][item_type] = max(0, camp["deficits"].get(item_type, 0) - quantity)

    allocation = {
        "warehouse_id": chosen_wh["id"],
        "warehouse_name": chosen_wh["name"],
        "origin_node": chosen_wh["node_id"],
        "camp_id": camp["id"],
        "camp_name": camp["name"],
        "dest_node": camp["node_id"],
        "item_type": item_type,
        "quantity": quantity,
        "remaining_stock": chosen_wh["stock"][item_type],
        "estimated_eta_min": best_eta,
    }

    append_swarm_log(
        logs,
        agent="INVENTORY",
        action="STOCK_RESERVED",
        message=(
            f"Allocated {quantity}x {item_type} from {chosen_wh['name']} → {camp['name']} "
            f"(remaining stock: {chosen_wh['stock'][item_type]})."
        ),
        latency_ms=int((time.perf_counter() - t0) * 1000) + 4,
        payload=allocation,
    )
    return allocation


# ---------------------------------------------------------------------------
# Agent 3: Safe-Route Pathfinder Agent (Weighted Dijkstra)
# ---------------------------------------------------------------------------

def _dijkstra_path(
    nodes: Dict[str, Dict[str, Any]],
    edges: List[Dict[str, Any]],
    origin: str,
    dest: str,
    ignore_blocks: bool = False,
) -> Optional[Dict[str, Any]]:
    adj: Dict[str, List[Tuple[str, float, Dict[str, Any]]]] = {nid: [] for nid in nodes}
    for e in edges:
        if not ignore_blocks and e.get("status") == "BLOCKED":
            continue
        risk = 1.0 if ignore_blocks else float(e.get("flood_risk", 1.0))
        weight = float(e["distance_km"]) * risk
        adj[e["from"]].append((e["to"], weight, e))
        adj[e["to"]].append((e["from"], weight, e))

    dist: Dict[str, float] = {origin: 0.0}
    prev_node: Dict[str, str] = {}
    prev_edge: Dict[str, Dict[str, Any]] = {}
    pq: List[Tuple[float, str]] = [(0.0, origin)]

    while pq:
        cost, u = heapq.heappop(pq)
        if cost > dist.get(u, float("inf")):
            continue
        if u == dest:
            break
        for v, w, edge in adj.get(u, []):
            nc = cost + w
            if nc < dist.get(v, float("inf")):
                dist[v] = nc
                prev_node[v] = u
                prev_edge[v] = edge
                heapq.heappush(pq, (nc, v))

    if dest not in dist:
        return None

    path_nodes = []
    edge_ids = []
    total_km = 0.0
    cur = dest
    while cur != origin:
        path_nodes.append(cur)
        e = prev_edge[cur]
        edge_ids.append(e["id"])
        total_km += float(e["distance_km"])
        cur = prev_node[cur]
    path_nodes.append(origin)
    path_nodes.reverse()
    edge_ids.reverse()

    # Assume average emergency convoy speed 36 km/h -> 1.67 min/km
    eta_min = round(total_km * 1.65, 1)
    coords = [[nodes[n]["lat"], nodes[n]["lng"]] for n in path_nodes]
    waypoints = [nodes[n]["label"] for n in path_nodes]
    return {
        "path_nodes": path_nodes,
        "path_coords": coords,
        "waypoints": waypoints,
        "edge_ids": edge_ids,
        "distance_km": round(total_km, 2),
        "eta_min": eta_min,
    }


def routing_agent(
    world: Dict[str, Any],
    origin_node: str,
    dest_node: str,
    baseline_eta_min: Optional[float] = None,
    reason: str = "Initial safe route calculation",
    log_result: bool = True,
) -> Dict[str, Any]:
    """Computes shortest safe Dijkstra path avoiding all BLOCKED edges and compares Original vs Safe ETA."""
    t0 = time.perf_counter()
    nodes = {n["id"]: n for n in world["road_nodes"]}
    edges = world["road_edges"]

    unblocked_baseline = _dijkstra_path(nodes, edges, origin_node, dest_node, ignore_blocks=True)
    safe_route = _dijkstra_path(nodes, edges, origin_node, dest_node, ignore_blocks=False)

    orig_eta = baseline_eta_min or (unblocked_baseline["eta_min"] if unblocked_baseline else 0.0)

    if not safe_route:
        if log_result:
            append_swarm_log(
                world["swarm_logs"],
                agent="ROUTING",
                action="NO_SAFE_PATH",
                message=f"All paths from {origin_node} to {dest_node} are currently BLOCKED.",
                latency_ms=int((time.perf_counter() - t0) * 1000) + 2,
            )
        return {"reachable": False, "original_eta_min": orig_eta, "safe_eta_min": None}

    detour_delta = round(safe_route["eta_min"] - orig_eta, 1)
    if log_result:
        append_swarm_log(
            world["swarm_logs"],
            agent="ROUTING",
            action="SAFE_PATH_COMPUTED",
            message=(
                f"{reason}: {' → '.join(safe_route['waypoints'])} "
                f"({safe_route['distance_km']} km | Original ETA: {orig_eta}m → Safe ETA: {safe_route['eta_min']}m)."
            ),
            latency_ms=int((time.perf_counter() - t0) * 1000) + 3,
            payload={
                "waypoints": safe_route["waypoints"],
                "distance_km": safe_route["distance_km"],
                "original_eta_min": orig_eta,
                "safe_eta_min": safe_route["eta_min"],
                "detour_added_min": max(0.0, detour_delta),
            },
        )

    return {
        "reachable": True,
        "path_nodes": safe_route["path_nodes"],
        "path_coords": safe_route["path_coords"],
        "waypoints": safe_route["waypoints"],
        "edge_ids": safe_route["edge_ids"],
        "distance_km": safe_route["distance_km"],
        "original_eta_min": orig_eta,
        "safe_eta_min": safe_route["eta_min"],
    }


# ---------------------------------------------------------------------------
# Agent 4: Fleet Dispatch & Recovery Coordinator Agent
# ---------------------------------------------------------------------------

def dispatch_agent(
    world: Dict[str, Any],
    allocation: Dict[str, Any],
    route: Dict[str, Any],
) -> Dict[str, Any]:
    """Assigns the best available supply truck and generates a Relief Dispatch Manifest."""
    t0 = time.perf_counter()
    logs = world["swarm_logs"]

    idle_trucks = [t for t in world["trucks"] if t.get("status") in ("IDLE", "DELIVERED")]
    if idle_trucks:
        truck = idle_trucks[0]
    else:
        # Reuse a truck or spawn an overflow reserve unit
        truck = {
            "id": f"TRK-{len(world['trucks']) + 1:02d}",
            "callsign": f"Relief Unit {len(world['trucks']) + 1}",
            "capacity": 500,
        }
        world["trucks"].append(truck)

    truck["status"] = "IN_TRANSIT"
    truck["origin_node"] = allocation["origin_node"]
    truck["dest_node"] = allocation["dest_node"]
    truck["current_node"] = allocation["origin_node"]
    truck["path_nodes"] = route["path_nodes"]
    truck["path_coords"] = route["path_coords"]
    truck["edge_ids"] = route["edge_ids"]
    truck["step_index"] = 0
    truck["lat"] = route["path_coords"][0][0]
    truck["lng"] = route["path_coords"][0][1]
    truck["original_eta_min"] = route["original_eta_min"]
    truck["safe_eta_min"] = route["safe_eta_min"]
    truck["cargo"] = f"{allocation['quantity']}x {allocation['item_type']}"
    truck["destination_name"] = allocation["camp_name"]

    manifest_id = f"MAN-{uuid.uuid4().hex[:6].upper()}"
    manifest = {
        "id": manifest_id,
        "truck_id": truck["id"],
        "callsign": truck["callsign"],
        "warehouse_name": allocation["warehouse_name"],
        "camp_name": allocation["camp_name"],
        "item_type": allocation["item_type"],
        "quantity": allocation["quantity"],
        "original_eta_min": route["original_eta_min"],
        "safe_eta_min": route["safe_eta_min"],
        "waypoints": route["waypoints"],
        "status": "IN_TRANSIT",
        "detour_note": "Standard optimal path" if route["safe_eta_min"] <= route["original_eta_min"] else "Safe hazard-avoidance detour",
        "dispatched_at": datetime.now().strftime("%H:%M:%S"),
    }
    world["manifests"].insert(0, manifest)

    append_swarm_log(
        logs,
        agent="DISPATCH",
        action="TRUCK_DISPATCHED",
        message=(
            f"Assigned {truck['callsign']} ({truck['id']}) for {truck['cargo']} "
            f"from {manifest['warehouse_name']} → {manifest['camp_name']} (Manifest {manifest_id})."
        ),
        latency_ms=int((time.perf_counter() - t0) * 1000) + 2,
        payload=manifest,
    )
    return manifest


def advance_fleet_tick(world: Dict[str, Any]) -> Dict[str, Any]:
    """Advances all active trucks by 1 waypoint along their safe route coordinates."""
    moved = 0
    delivered = 0
    for truck in world["trucks"]:
        if truck.get("status") not in ("IN_TRANSIT", "REROUTED"):
            continue
        coords = truck.get("path_coords") or []
        nodes = truck.get("path_nodes") or []
        idx = int(truck.get("step_index", 0))
        if idx + 1 < len(coords):
            idx += 1
            truck["step_index"] = idx
            truck["lat"] = coords[idx][0]
            truck["lng"] = coords[idx][1]
            if idx < len(nodes):
                truck["current_node"] = nodes[idx]
            moved += 1
            if idx == len(coords) - 1:
                truck["status"] = "DELIVERED"
                delivered += 1
                for m in world["manifests"]:
                    if m["truck_id"] == truck["id"] and m["status"] != "DELIVERED":
                        m["status"] = "DELIVERED"
                append_swarm_log(
                    world["swarm_logs"],
                    agent="DISPATCH",
                    action="CARGO_DELIVERED",
                    message=f"{truck['callsign']} ({truck['id']}) arrived at {truck.get('destination_name')} and delivered {truck.get('cargo')}.",
                    latency_ms=2,
                    payload={"truck_id": truck["id"], "cargo": truck.get("cargo")},
                )
    return {"moved": moved, "delivered": delivered}

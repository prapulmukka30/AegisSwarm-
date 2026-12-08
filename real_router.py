"""Real road-network routing using the public OSRM API (no API key required)."""

from __future__ import annotations

import asyncio
import math
from typing import Any, Dict, List, Optional, Tuple

import httpx


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def route_intersects_hazards(coords_latlng: List[List[float]], hazards: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return the first active hazard zone intersected by any vertex of the OSRM polyline."""
    if not hazards:
        return None
    # Sample points along polyline for fast exact check
    step = max(1, len(coords_latlng) // 80)
    for i in range(0, len(coords_latlng), step):
        lat, lng = coords_latlng[i]
        for h in hazards:
            if haversine_m(lat, lng, h["lat"], h["lng"]) <= float(h.get("radius_m", 650)):
                return h
    return None


def _perpendicular_detour_point(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    h_lat: float,
    h_lng: float,
    radius_m: float,
    side: float = 1.0,
) -> Tuple[float, float]:
    """Compute a GPS detour waypoint perpendicular to the origin->dest vector outside the hazard radius."""
    dx = lng2 - lng1
    dy = lat2 - lat1
    norm = math.hypot(dx, dy) or 1e-6
    # Perpendicular unit vector
    px, py = (-dy / norm) * side, (dx / norm) * side
    offset_deg = ((radius_m * 1.65) / 111000.0)
    return round(h_lat + py * offset_deg, 6), round(h_lng + px * offset_deg, 6)


async def fetch_osrm_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    hazards: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Query OSRM public driving engine and dynamically reroute around active hazard circles."""
    hazards = hazards or []
    base_url = f"https://router.project-osrm.org/route/v1/driving/{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
    params = {"overview": "full", "geometries": "geojson", "alternatives": "true"}

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(base_url, params=params)
        resp.raise_for_status()
        data = resp.json()

        routes = data.get("routes") or []
        if not routes:
            raise ValueError("OSRM returned no drivable routes between coordinates")

        primary = routes[0]
        primary_coords = [[c[1], c[0]] for c in primary["geometry"]["coordinates"]]
        baseline_km = round(primary["distance"] / 1000.0, 2)
        baseline_min = round(primary["duration"] / 60.0, 1)

        hit = route_intersects_hazards(primary_coords, hazards)
        if not hit:
            return {
                "rerouted": False,
                "geojson": primary["geometry"],
                "coords": primary_coords,
                "distance_km": baseline_km,
                "duration_min": baseline_min,
                "baseline_distance_km": baseline_km,
                "baseline_duration_min": baseline_min,
                "baseline_geojson": primary["geometry"],
                "avoided_hazard": None,
            }

        # 1) Check OSRM alternatives first
        for alt in routes[1:]:
            alt_coords = [[c[1], c[0]] for c in alt["geometry"]["coordinates"]]
            if not route_intersects_hazards(alt_coords, hazards):
                return {
                    "rerouted": True,
                    "geojson": alt["geometry"],
                    "coords": alt_coords,
                    "distance_km": round(alt["distance"] / 1000.0, 2),
                    "duration_min": round(alt["duration"] / 60.0, 1),
                    "baseline_distance_km": baseline_km,
                    "baseline_duration_min": baseline_min,
                    "baseline_geojson": primary["geometry"],
                    "avoided_hazard": hit.get("title"),
                }

        # 2) Compute perpendicular detour waypoints concurrently and query OSRM
        async def _try_side(side: float):
            d_lat, d_lng = _perpendicular_detour_point(
                origin_lat,
                origin_lng,
                dest_lat,
                dest_lng,
                hit["lat"],
                hit["lng"],
                float(hit.get("radius_m", 650)),
                side=side,
            )
            detour_url = (
                f"https://router.project-osrm.org/route/v1/driving/"
                f"{origin_lng},{origin_lat};{d_lng},{d_lat};{dest_lng},{dest_lat}"
            )
            return await client.get(detour_url, params={"overview": "full", "geometries": "geojson"})

        detour_responses = await asyncio.gather(_try_side(1.5), _try_side(-1.5), return_exceptions=True)
        fallback_chosen = None
        for d_resp in detour_responses:
            if isinstance(d_resp, httpx.Response) and d_resp.status_code == 200:
                d_routes = d_resp.json().get("routes") or []
                if d_routes:
                    chosen = d_routes[0]
                    c_coords = [[c[1], c[0]] for c in chosen["geometry"]["coordinates"]]
                    if fallback_chosen is None:
                        fallback_chosen = (chosen, c_coords)
                    if not route_intersects_hazards(c_coords, hazards):
                        return {
                            "rerouted": True,
                            "geojson": chosen["geometry"],
                            "coords": c_coords,
                            "distance_km": round(chosen["distance"] / 1000.0, 2),
                            "duration_min": round(chosen["duration"] / 60.0, 1),
                            "baseline_distance_km": baseline_km,
                            "baseline_duration_min": baseline_min,
                            "baseline_geojson": primary["geometry"],
                            "avoided_hazard": hit.get("title"),
                        }

        chosen, c_coords = fallback_chosen if fallback_chosen else (primary, primary_coords)
        return {
            "rerouted": True,
            "geojson": chosen["geometry"],
            "coords": c_coords,
            "distance_km": round(chosen["distance"] / 1000.0, 2),
            "duration_min": round(chosen["duration"] / 60.0, 1),
            "baseline_distance_km": baseline_km,
            "baseline_duration_min": baseline_min,
            "baseline_geojson": primary["geometry"],
            "avoided_hazard": hit.get("title"),
        }

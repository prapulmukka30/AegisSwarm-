"""Real geospatial & telemetry feeds via free, zero-key public APIs (httpx).

1. Open-Meteo API        — Live meteorological readings for active region coordinates
2. NASA EONET + USGS     — Live global open disasters & M4.5+ earthquakes
3. Overpass OSM API      — Real civic hospitals, fire stations, depots, stadiums & schools
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Tuple

import httpx

WMO_CODES = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    61: "Slight Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    80: "Rain Showers",
    81: "Moderate Showers",
    82: "Violent Showers",
    95: "Thunderstorm",
    96: "Thunderstorm w/ Hail",
}


async def fetch_open_meteo(lat: float, lng: float) -> Dict[str, Any]:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lng,
        "current": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code",
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    cur = data.get("current", {})
    code = int(cur.get("weather_code", 0) or 0)
    return {
        "source": "Open-Meteo Live API",
        "latitude": data.get("latitude", lat),
        "longitude": data.get("longitude", lng),
        "temperature_c": cur.get("temperature_2m"),
        "precipitation_mm": cur.get("precipitation", 0.0),
        "rain_mm": cur.get("rain", 0.0),
        "wind_speed_kmh": cur.get("wind_speed_10m", 0.0),
        "weather_code": code,
        "condition": WMO_CODES.get(code, f"Weather Code {code}"),
        "observed_at": cur.get("time") or datetime.utcnow().isoformat(timespec="seconds"),
    }


async def fetch_global_disasters() -> List[Dict[str, Any]]:
    eonet_url = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=10"
    usgs_url = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"

    events: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=12.0) as client:
        eonet_res, usgs_res = await asyncio.gather(
            client.get(eonet_url),
            client.get(usgs_url),
            return_exceptions=True,
        )

    if isinstance(eonet_res, httpx.Response) and eonet_res.status_code == 200:
        for ev in eonet_res.json().get("events", []):
            geoms = ev.get("geometry") or []
            if not geoms:
                continue
            coords = geoms[-1].get("coordinates")
            if not isinstance(coords, list) or len(coords) < 2 or not isinstance(coords[0], (int, float)):
                continue
            cats = [c.get("title", "Hazard") for c in (ev.get("categories") or [])]
            events.append(
                {
                    "id": ev.get("id"),
                    "source": "NASA EONET",
                    "title": ev.get("title"),
                    "category": cats[0] if cats else "Natural Event",
                    "lng": float(coords[0]),
                    "lat": float(coords[1]),
                    "date": geoms[-1].get("date", ""),
                    "url": ev.get("link", ""),
                }
            )

    if isinstance(usgs_res, httpx.Response) and usgs_res.status_code == 200:
        for feat in usgs_res.json().get("features", [])[:10]:
            geom = feat.get("geometry", {})
            props = feat.get("properties", {})
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            events.append(
                {
                    "id": feat.get("id"),
                    "source": "USGS Seismic",
                    "title": props.get("title") or f"M{props.get('mag')} Earthquake",
                    "category": f"Earthquake M{props.get('mag')}",
                    "lng": float(coords[0]),
                    "lat": float(coords[1]),
                    "date": str(props.get("time", "")),
                    "url": props.get("url", ""),
                }
            )

    return events


async def fetch_overpass_infrastructure(lat: float, lng: float) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Query Overpass OSM for real hospitals, fire stations, depots, stadiums, and community centers."""
    # ~0.065 deg bounding box (~7km radius)
    south, west, north, east = lat - 0.065, lng - 0.065, lat + 0.065, lng + 0.065
    query = f"""
    [out:json][timeout:18];
    (
      node["amenity"~"hospital|fire_station"]({south},{west},{north},{east});
      way["amenity"~"hospital|fire_station"]({south},{west},{north},{east});
      node["building"="warehouse"]({south},{west},{north},{east});
      way["building"="warehouse"]({south},{west},{north},{east});
      node["leisure"="stadium"]({south},{west},{north},{east});
      way["leisure"="stadium"]({south},{west},{north},{east});
      node["amenity"~"community_centre|college"]({south},{west},{north},{east});
      way["amenity"~"community_centre|college"]({south},{west},{north},{east});
    );
    out center 60;
    """.strip()

    headers = {
        "User-Agent": "EmergencyLogisticsSwarm/1.0 (https://github.com/hackathon-ps02)",
        "Accept": "*/*",
    }
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]
    elements: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=25.0, headers=headers) as client:
        for ep in endpoints:
            try:
                resp = await client.post(ep, data={"data": query})
                if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
                    elements = resp.json().get("elements", [])
                    if elements:
                        break
            except Exception:
                continue

        # Fallback to real OpenStreetMap Nominatim search if Overpass is rate-limited
        if not elements:
            viewbox = f"{west},{north},{east},{south}"
            nom_queries = [
                ("hospital", "hospital"),
                ("fire station", "fire_station"),
                ("stadium", "stadium"),
                ("college", "college"),
            ]
            for q_word, tag_val in nom_queries:
                try:
                    nr = await client.get(
                        "https://nominatim.openstreetmap.org/search",
                        params={"q": q_word, "format": "json", "bounded": 1, "viewbox": viewbox, "limit": 5},
                    )
                    if nr.status_code == 200:
                        for idx, item in enumerate(nr.json()):
                            tags = {}
                            if tag_val in ("hospital", "fire_station", "college"):
                                tags["amenity"] = tag_val
                            else:
                                tags["leisure"] = tag_val
                            tags["name"] = (item.get("display_name") or "").split(",")[0].strip()
                            elements.append(
                                {
                                    "id": item.get("osm_id") or f"{tag_val}-{idx}",
                                    "lat": float(item["lat"]),
                                    "lon": float(item["lon"]),
                                    "tags": tags,
                                }
                            )
                except Exception:
                    continue

    suppliers: List[Dict[str, Any]] = []
    shelters: List[Dict[str, Any]] = []
    seen_names = set()

    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name or name.lower() in seen_names:
            continue
        el_lat = el.get("lat") or (el.get("center") or {}).get("lat")
        el_lng = el.get("lon") or (el.get("center") or {}).get("lon")
        if el_lat is None or el_lng is None:
            continue
        seen_names.add(name.lower())

        amenity = tags.get("amenity", "")
        building = tags.get("building", "")
        leisure = tags.get("leisure", "")

        if amenity in ("hospital", "fire_station") or building == "warehouse":
            if len(suppliers) >= 6:
                continue
            if amenity == "hospital":
                cap_text = f"{name} — hospital trauma medical kits, insulin, sterile bandages, oxygen cylinders"
                stock = {"Medical Kits": 180, "Clean Water (L)": 900, "Food Rations": 200, "Power Generators": 4}
                kind = "Hospital Supply Hub"
            elif amenity == "fire_station":
                cap_text = f"{name} — fire & rescue station portable water filtration, power generators, rescue gear, shelter tents"
                stock = {"Medical Kits": 75, "Clean Water (L)": 2400, "Food Rations": 450, "Power Generators": 12}
                kind = "Fire & Rescue Depot"
            else:
                cap_text = f"{name} — regional logistics warehouse bulk food rations, clean water tanks, shelter tents"
                stock = {"Medical Kits": 90, "Clean Water (L)": 3500, "Food Rations": 1200, "Power Generators": 8}
                kind = "Logistics Warehouse"

            suppliers.append(
                {
                    "id": f"sup-{el.get('id')}",
                    "name": name,
                    "kind": kind,
                    "lat": round(float(el_lat), 6),
                    "lng": round(float(el_lng), 6),
                    "capabilities": cap_text,
                    "stock": stock,
                }
            )
        elif leisure == "stadium" or amenity in ("community_centre", "college"):
            if len(shelters) >= 6:
                continue
            urgency = "CRITICAL" if len(shelters) % 3 == 0 else ("HIGH" if len(shelters) % 2 == 1 else "MODERATE")
            shelters.append(
                {
                    "id": f"sh-{el.get('id')}",
                    "name": name,
                    "kind": "Stadium" if leisure == "stadium" else "Civic Shelter",
                    "lat": round(float(el_lat), 6),
                    "lng": round(float(el_lng), 6),
                    "urgency": urgency,
                }
            )

    return suppliers, shelters

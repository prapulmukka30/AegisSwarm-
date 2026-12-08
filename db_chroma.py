"""ChromaDB persistence & semantic vector memory for PS 02.

Collections:
1. suppliers_collection    — Real regional hospitals, fire stations & logistics depots
2. shelters_collection     — Real civic stadiums, community centers & shelters
3. incidents_collection    — Live weather/disaster anomalies & past crisis resolutions
4. swarm_memory_collection — Full audit log of every agent decision & route recalculation
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

import chromadb

CHROMA_PATH = "/tmp/chroma_db" if os.getenv("VERCEL") else str(Path(__file__).resolve().parent / "chroma_db")

_client = chromadb.PersistentClient(path=CHROMA_PATH)

suppliers_collection = _client.get_or_create_collection(name="suppliers_collection")
shelters_collection = _client.get_or_create_collection(name="shelters_collection")
incidents_collection = _client.get_or_create_collection(name="incidents_collection")
swarm_memory_collection = _client.get_or_create_collection(name="swarm_memory_collection")


def get_collection_counts() -> Dict[str, int]:
    return {
        "suppliers": suppliers_collection.count(),
        "shelters": shelters_collection.count(),
        "incidents": incidents_collection.count(),
        "swarm_memory": swarm_memory_collection.count(),
    }


def clear_infrastructure_collections() -> None:
    """Clear suppliers & shelters when switching regions or re-fetching Overpass OSM."""
    for col in (suppliers_collection, shelters_collection):
        existing = col.get()
        ids = existing.get("ids") or []
        if ids:
            col.delete(ids=ids)


def upsert_suppliers(suppliers: List[Dict[str, Any]]) -> None:
    if not suppliers:
        return
    ids = [s["id"] for s in suppliers]
    docs = [s["capabilities"] for s in suppliers]
    metas = [
        {
            "id": s["id"],
            "name": s["name"],
            "kind": s["kind"],
            "lat": float(s["lat"]),
            "lng": float(s["lng"]),
            "stock_json": json.dumps(s["stock"]),
        }
        for s in suppliers
    ]
    suppliers_collection.upsert(ids=ids, documents=docs, metadatas=metas)


def update_supplier_stock(supplier_id: str, new_stock: Dict[str, int]) -> None:
    res = suppliers_collection.get(ids=[supplier_id], include=["documents", "metadatas"])
    if not res["ids"]:
        return
    meta = res["metadatas"][0]
    meta["stock_json"] = json.dumps(new_stock)
    suppliers_collection.upsert(ids=[supplier_id], documents=res["documents"], metadatas=[meta])


def get_all_suppliers() -> List[Dict[str, Any]]:
    res = suppliers_collection.get(include=["documents", "metadatas"])
    out = []
    for sid, doc, meta in zip(res.get("ids", []), res.get("documents", []), res.get("metadatas", [])):
        out.append(
            {
                "id": sid,
                "name": meta["name"],
                "kind": meta["kind"],
                "lat": float(meta["lat"]),
                "lng": float(meta["lng"]),
                "capabilities": doc,
                "stock": json.loads(meta["stock_json"]),
            }
        )
    return out


def query_suppliers_semantic(query_text: str, n_results: int = 5) -> List[Dict[str, Any]]:
    count = suppliers_collection.count()
    if count == 0:
        return []
    res = suppliers_collection.query(
        query_texts=[query_text],
        n_results=min(n_results, count),
        include=["documents", "metadatas", "distances"],
    )
    out = []
    for sid, doc, meta, dist in zip(
        res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        out.append(
            {
                "id": sid,
                "name": meta["name"],
                "kind": meta["kind"],
                "lat": float(meta["lat"]),
                "lng": float(meta["lng"]),
                "capabilities": doc,
                "stock": json.loads(meta["stock_json"]),
                "semantic_distance": round(float(dist), 4),
            }
        )
    return out


def upsert_shelters(shelters: List[Dict[str, Any]]) -> None:
    if not shelters:
        return
    ids = [s["id"] for s in shelters]
    docs = [f"{s['name']} ({s['kind']}) — urgency {s['urgency']} relief shelter" for s in shelters]
    metas = [
        {
            "id": s["id"],
            "name": s["name"],
            "kind": s["kind"],
            "lat": float(s["lat"]),
            "lng": float(s["lng"]),
            "urgency": s["urgency"],
        }
        for s in shelters
    ]
    shelters_collection.upsert(ids=ids, documents=docs, metadatas=metas)


def get_all_shelters() -> List[Dict[str, Any]]:
    res = shelters_collection.get(include=["metadatas"])
    return [
        {
            "id": m["id"],
            "name": m["name"],
            "kind": m["kind"],
            "lat": float(m["lat"]),
            "lng": float(m["lng"]),
            "urgency": m["urgency"],
        }
        for m in res.get("metadatas", [])
    ]


def upsert_incident(incident: Dict[str, Any]) -> None:
    incidents_collection.upsert(
        ids=[incident["id"]],
        documents=[f"{incident.get('title', '')} — {incident.get('category', '')} ({incident.get('source', '')})"],
        metadatas=[
            {
                "id": incident["id"],
                "title": str(incident.get("title", "")),
                "category": str(incident.get("category", "")),
                "source": str(incident.get("source", "")),
                "lat": float(incident["lat"]),
                "lng": float(incident["lng"]),
                "radius_m": float(incident.get("radius_m", 650)),
            }
        ],
    )


def query_similar_incidents(query_text: str, n_results: int = 3) -> List[Dict[str, Any]]:
    count = incidents_collection.count()
    if count == 0:
        return []
    res = incidents_collection.query(
        query_texts=[query_text],
        n_results=min(n_results, count),
        include=["documents", "metadatas", "distances"],
    )
    return [
        {
            "id": iid,
            "summary": doc,
            "source": meta.get("source", ""),
            "distance": round(float(dist), 4),
        }
        for iid, doc, meta, dist in zip(
            res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
        )
    ]


def log_swarm_memory(entry: Dict[str, Any]) -> None:
    swarm_memory_collection.upsert(
        ids=[entry["id"]],
        documents=[f"[{entry['agent_name']}] {entry['event_type']}: {entry['reasoning']}"],
        metadatas=[
            {
                "id": entry["id"],
                "timestamp": entry["timestamp"],
                "agent_name": entry["agent_name"],
                "handoff": entry.get("handoff", entry["agent_name"]),
                "event_type": entry["event_type"],
                "severity": entry["severity"],
                "reasoning": entry["reasoning"],
                "payload_json": json.dumps(entry.get("payload", {})),
            }
        ],
    )


def get_swarm_memory(limit: int = 80) -> List[Dict[str, Any]]:
    res = swarm_memory_collection.get(include=["metadatas"])
    items = []
    for m in res.get("metadatas", []):
        items.append(
            {
                "id": m["id"],
                "timestamp": m["timestamp"],
                "agent_name": m["agent_name"],
                "handoff": m["handoff"],
                "event_type": m["event_type"],
                "severity": m["severity"],
                "reasoning": m["reasoning"],
                "payload": json.loads(m.get("payload_json") or "{}"),
            }
        )
    items.sort(key=lambda x: x["timestamp"])
    return items[-limit:]

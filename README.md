# PS 02: Autonomous Emergency Response & Supply Chain Logistics Swarm

A zero-config multi-agent emergency logistics command center built with **FastAPI**, **Tailwind CSS**, and **Leaflet.js**, featuring deterministic weighted Dijkstra rerouting and real-time swarm telemetry.

## 4-Agent Swarm Architecture (`swarm_agents.py`)
1. **Hazard & Telemetry Monitor (`hazard_agent`)**: Monitors disaster polygons, marks affected road edges `BLOCKED`, emits `HAZARD_ALERT`, and triggers mid-transit reroutes.
2. **Regional Inventory & Supplier (`inventory_agent`)**: Matches relief camp deficits (`Medical Kits`, `Clean Water (L)`, `Food Rations`, `Power Generators`) to the nearest reachable warehouse and reserves stock.
3. **Safe-Route Pathfinder (`routing_agent`)**: Weighted Dijkstra shortest-path solver avoiding `BLOCKED` edges and comparing `Original ETA` vs. `Safe Rerouted ETA`.
4. **Fleet Dispatch & Recovery Coordinator (`dispatch_agent`)**: Assigns trucks, steps live coordinates, and issues Relief Dispatch Manifests.

## Quick Start
```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser. `world_state.json` is auto-initialized on startup.

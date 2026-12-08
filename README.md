# PS 02: Autonomous Emergency Response & Supply Chain Logistics Swarm

A production-ready 5-agent emergency logistics command center built with **FastAPI**, **A* Weighted Routing**, **Tailwind CSS**, **Leaflet.js** (with OpenStreetMap dark tiles + Tactical SVG fallback), and **Chart.js**.

## 5-Agent Collaborative Swarm (`swarm_agents.py`)
1. **Telemetry & Weather Sentinel (`sentinel_agent`)**: Monitors rainfall, river levels, wind gusts, and road health; broadcasts `HAZARD_ALERT` events.
2. **Regional Supply & Demand Optimizer (`supply_agent`)**: Audits 4 regional warehouses and 5 relief shelters, supporting split-order allocation across multiple suppliers.
3. **Safe-Route Pathfinder (`routing_agent` + `routing_engine.py`)**: A* shortest-path weighted by distance, weather penalties, and vehicle terrain capability (`Heavy Truck`, `Medical Van`, `Amphibious ATV`), intercepting in-transit convoys for mid-route detours.
4. **Fleet Dispatch & Logistics Coordinator (`dispatch_agent`)**: Assigns optimal vehicles and issues Digital Dispatch Manifests (`IN_TRANSIT` → `REROUTED` → `DELIVERED`).
5. **Swarm Supervisor & Escalation (`supervisor_agent`)**: Synthesizes executive situation reports and stock pre-positioning recommendations.

## Local & Cloud Execution
```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000**. Deployable out-of-the-box to **Render** (`render.yaml`), **Railway** (`Procfile`), **Docker** (`Dockerfile`), or **Vercel** (`vercel.json`).

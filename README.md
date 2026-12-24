# CareGuard — Patient Safety & Emergency Orchestration Platform

Emergency coordination that starts before the ambulance arrives.

[![CareGuard ambulance view](docs/preview.jpg)](https://careguard-er.vercel.app)

**Live:** https://careguard-er.vercel.app

All patient data is synthetic. This is a prototype, not a medical device.

CareGuard connects **patients, ambulances, and hospitals** — detecting clinical and
operational risks early, coordinating emergency decisions, selecting the most
*suitable* care destination (not merely the closest), and **preparing the hospital
before the patient arrives**.

It is an end-to-end emergency **intelligence + orchestration** platform, not a
hospital CRUD app, an ambulance tracker, or a route planner. It demonstrates the
full loop:

```
REAL-WORLD SIGNALS → INGESTION → CAREGUARD INTELLIGENCE → EMERGENCY ORCHESTRATION
→ HOSPITAL + ROUTE + RESOURCE DECISION → PRE-ARRIVAL PREPARATION → HUMAN REVIEW
→ OUTCOME + NEW DATA → CONTINUOUS MONITORING & RE-OPTIMIZATION
```

> CareGuard is a decision-support prototype and **does not replace clinical
> judgment**. All patient data is synthetic.

---

## Run it (one command)

**No database, no Node, no external services required.** You only need Python 3.9+.

- **macOS / Linux:** `./run.sh`
- **Windows:** double-click **`run.bat`**

The launcher creates a virtual environment, installs a handful of Python packages,
starts the server, and opens `http://localhost:8000`. Pick a role and click
**Trigger Emergency**.

```bash
git clone <repo> && cd careguard
./run.sh          # → http://localhost:8000
```

Docker (optional): `docker compose up --build` → http://localhost:8000

---

## The 60-second demo ("wow" flow)

1. Sign in as **Emergency Coordinator**.
2. Click **Trigger Emergency**. CareGuard runs the full pipeline live:
   analyze patient → forecast demand → evaluate every hospital → predict capacity
   → score routes → **multi-objective optimize** → recommend a hospital *with an
   explainable score* → route the ambulance → **pre-alert the hospital** → reserve
   ICU / CT / teams.
3. The **closest** hospital (ICU nearly full, all CT in use, high projected
   congestion) is deliberately **not** chosen — CareGuard selects the hospital that
   is most *suitable*, and shows exactly why.
4. Switch to **Hospital Center** → the receiving hospital shows an **INCOMING
   CRITICAL PATIENT** banner and live capacity moving.
5. Switch to **Patient View** → calm status, ETA, readiness, care progress.
6. Switch to **EMS / Ambulance** → destination, route, ETA, alternatives, re-route.
7. Open **What-If Simulation** → run *+30 emergencies* → CareGuard predicts the
   **bottleneck hospital** and recommends **redistribution**.

Everything updates in real time (WebSocket, with automatic HTTP-polling fallback).

---

## Architecture

```
                         CAREGUARD
                             |
                 PATIENT SAFETY INTELLIGENCE
                             |
        ┌────────────────────┼────────────────────┐
     PATIENT             HOSPITAL              AMBULANCE
   / ATTENDANT          MANAGEMENT              / EMS
        └────────────────────┼────────────────────┘
                             |
                  EMERGENCY ORCHESTRATION
                             |
              Suitable Hospital + Route + ETA
                             |
                     ER / ICU PRE-ALERT
                             |
                      PREPARED ARRIVAL
                             |
                     ACTION + FEEDBACK
                             |
                 CONTINUOUS RE-OPTIMIZATION
```

**Intelligence layers**

| Layer | Module | What it does |
|---|---|---|
| Patient / Incident Intelligence | `services/patient_intelligence.py` | Rules + ML severity scoring → severity, urgency, ICU need, diagnostics, accessibility, **explainable reasoning** |
| Emergency Demand Forecasting | `services/forecasting.py` | Predicts arrivals at +30 / +60 / +120 min (gradient-boosted, statistical fallback) |
| Hospital Capacity Prediction | `services/capacity.py` | Projects ICU/ER availability forward + a **capacity-risk score** |
| Emergency Orchestration Engine | `services/optimizer.py` | **Multi-objective** hospital selection across 7 objectives, fully explainable |
| Resource Orchestration | `services/resources.py` | Derives + reserves ICU / CT / teams, mutating live capacity |
| What-If Simulation | `services/simulation.py` | Stress scenarios → bottleneck + redistribution recommendation |
| Real-time Event Engine | `store.py`, `ws.py` | In-memory pub/sub broadcast over WebSocket |

**Explainable optimizer** — total score (0–100) is a weighted blend of:
clinical fit (0.24), predicted capacity (0.18), travel time (0.18), current
capacity (0.14), route safety (0.10), accessibility (0.08), diagnostics (0.08),
with hard feasibility flags (e.g. ICU required but unavailable). Every
recommendation exposes sub-scores, weighted contributions, a resource-match
checklist, and plain-language reasons — no black box.

---

## Tech stack & pragmatic choices

**Frontend:** buildless SPA — modular ES-module JavaScript, a hand-authored CSS
design system, hand-drawn **SVG map** (no Mapbox token needed) and **SVG charts**
(no chart library). Zero build step, zero CDN dependency, works offline.

**Backend:** **Starlette + Uvicorn** (Starlette *is* FastAPI's async core — same
routing model and native WebSockets), **Pydantic** validation, an **in-memory
seeded store** (deterministic clean state every run), stdlib **JWT + role-based
access**, **NumPy / scikit-learn** for the ML heads.

Deliberate substitutions from the original brief, made to honor the hard
requirement of a **single double-click launch** with nothing to install or
configure:

| Brief | Used here | Why |
|---|---|---|
| PostgreSQL / PostGIS / Redis | In-memory store + haversine geo | No DB server to install; resettable demo state; models mirror the relational schema so it ports cleanly |
| Next.js / React / Tailwind / Recharts / Mapbox | Buildless SPA + SVG map/charts | No `npm install`, no build, no map token, never breaks offline |
| FastAPI | Starlette (FastAPI's core) | Identical async + WebSocket behavior, lighter install |
| OR-Tools | Transparent weighted multi-objective scoring | Identical intent for single-patient selection, dependency-free and fully explainable |

Graceful degradation is built in: if scikit-learn is absent, forecasting/severity
fall back to statistical/rule models; if the WebSocket can't connect, the UI
polls; the map always renders without any tiles.

---

## Project structure

```
careguard/
├─ run.sh / run.bat            # one-command launchers
├─ Dockerfile / docker-compose.yml
├─ .env.example
├─ backend/
│  ├─ requirements.txt
│  └─ app/
│     ├─ main.py               # ASGI app: API + /ws + serves the UI
│     ├─ api.py                # REST route handlers
│     ├─ ws.py                 # WebSocket event stream
│     ├─ flow.py               # end-to-end orchestration workflow + demo
│     ├─ store.py              # in-memory store + event bus
│     ├─ models.py schemas.py auth.py geo.py seed.py
│     └─ services/             # patient_intelligence, forecasting, capacity,
│                              #   optimizer, resources, simulation
└─ frontend/
   ├─ index.html  styles.css
   └─ js/  app.js state.js api.js views.js viz.js dom.js icons.js
```

---

## API (selected)

```
POST /api/auth/login                 role selection → JWT
GET  /api/hospitals                  GET /api/hospitals/{id}/capacity
POST /api/incidents                  report + analyze a patient
POST /api/optimize/destination       multi-objective hospital scoring
POST /api/dispatch                   route ambulance + reserve + pre-alert
POST /api/dispatch/change            re-route (releases + re-reserves)
POST /api/resources/reserve          reserve ICU/CT/teams
POST /api/simulation/run             what-if scenario
GET  /api/dashboard/overview         unified command metrics
POST /api/demo/run                   scripted end-to-end scenario
WS   /ws                             real-time event stream
```

Interactive check: `curl -X POST localhost:8000/api/demo/run`

---

## Roles

`patient` · `hospital` · `ems` · `coordinator` (sees everything). Role is chosen at
login and carried in a signed JWT; each dashboard is scoped accordingly.

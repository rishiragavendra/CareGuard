"""HTTP API — Starlette route handlers (FastAPI's routing core; async, JSON).

All business logic lives in services/flow; these handlers validate input with
Pydantic and shape responses. Errors degrade gracefully to keep demos alive.
"""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import auth, flow
from .store import store
from .schemas import (IncidentIn, OptimizeIn, DispatchIn, ChangeDestIn,
                      ArriveIn, ReserveIn, SimIn, LoginIn)
from .services import forecasting, capacity, simulation, resources


async def _body(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


def ok(data, status=200):
    return JSONResponse(data, status_code=status)


def err(msg, status=400):
    return JSONResponse({"error": msg}, status_code=status)


# --------------------------------------------------------------------------- #
async def health(request: Request):
    return ok({"status": "ok", "service": "careguard", "ml": True})


async def login(request: Request):
    data = LoginIn(**(await _body(request)))
    if data.role not in auth.ROLES:
        return err("unknown role", 400)
    token = auth.encode(data.role, data.name)
    return ok({"token": token, "role": data.role,
               "label": auth.ROLES[data.role]["label"],
               "scopes": auth.ROLES[data.role]["scopes"]})


async def get_environment(request: Request):
    return ok(store.environment.to_dict())


async def list_hospitals(request: Request):
    hs = [h.to_dict() for h in store.list_hospitals()]
    return ok({"hospitals": hs})


async def get_hospital(request: Request):
    h = store.get_hospital(request.path_params["hid"])
    return ok(h.to_dict()) if h else err("not found", 404)


async def hospital_capacity(request: Request):
    h = store.get_hospital(request.path_params["hid"])
    if not h:
        return err("not found", 404)
    return ok(capacity.predict(h, store.environment))


async def hospital_forecast(request: Request):
    h = store.get_hospital(request.path_params["hid"])
    if not h:
        return err("not found", 404)
    return ok(forecasting.hospital_demand(h, store.environment))


async def list_ambulances(request: Request):
    return ok({"ambulances": [a.to_dict() for a in store.list_ambulances()]})


async def list_incidents(request: Request):
    return ok({"incidents": [i.to_dict() for i in store.list_incidents()]})


async def create_incident(request: Request):
    data = IncidentIn(**(await _body(request)))
    res = flow.report_incident(store, data.name, data.age, data.sex,
                               data.symptoms, data.accessibility, data.location)
    return ok(res, 201)


async def list_patients(request: Request):
    return ok({"patients": [p.to_dict() for p in store.list_patients()]})


async def get_patient(request: Request):
    p = store.patients.get(request.path_params["pid"])
    return ok(p.to_dict()) if p else err("not found", 404)


async def optimize_destination(request: Request):
    data = OptimizeIn(**(await _body(request)))
    try:
        return ok(flow.optimize_for_patient(store, data.patient_id, data.origin))
    except KeyError as e:
        return err(str(e), 404)


async def dispatch(request: Request):
    data = DispatchIn(**(await _body(request)))
    try:
        return ok(flow.dispatch(store, data.patient_id, data.hospital_id,
                                data.ambulance_id, data.origin))
    except KeyError as e:
        return err(str(e), 404)


async def change_destination(request: Request):
    data = ChangeDestIn(**(await _body(request)))
    try:
        return ok(flow.change_destination(store, data.patient_id, data.new_hospital_id, data.reason))
    except KeyError as e:
        return err(str(e), 404)


async def arrive(request: Request):
    data = ArriveIn(**(await _body(request)))
    return ok(flow.arrive(store, data.patient_id))


async def reserve_resources(request: Request):
    data = ReserveIn(**(await _body(request)))
    h = store.get_hospital(data.hospital_id)
    p = store.patients.get(data.patient_id)
    if not h or not p:
        return err("hospital or patient not found", 404)
    rsv = resources.reserve(store, h, p)
    return ok(rsv.to_dict(), 201)


async def list_resources(request: Request):
    return ok({"reservations": [r.to_dict() for r in store.list_reservations()]})


async def sim_scenarios(request: Request):
    return ok({"scenarios": [{"id": k, **v} for k, v in simulation.SCENARIOS.items()]})


async def sim_run(request: Request):
    data = SimIn(**(await _body(request)))
    res = simulation.run(store.list_hospitals(), store.environment, data.scenario)
    store.bus.emit("simulation_run", {"scenario": data.scenario,
                                       "bottleneck": res.get("bottleneck")})
    return ok(res)


async def demo_run(request: Request):
    return ok(flow.run_demo(store))


async def demo_divert(request: Request):
    b = await _body(request)
    patient_id = b.get("patient_id")
    try:
        return ok(flow.simulate_diversion(store, patient_id))
    except KeyError as e:
        return err(str(e), 404)


async def events_recent(request: Request):
    n = int(request.query_params.get("n", 40))
    return ok({"events": store.bus.recent(n)})


async def admin_reset(request: Request):
    store.reset()
    store.bus.emit("system_reset", {})
    return ok({"status": "reset"})


async def dashboard_overview(request: Request):
    hs = store.list_hospitals()
    env = store.environment
    caps = capacity.predict_all(hs, env)
    sf = forecasting.system_forecast(hs, env)

    patients = store.list_patients()
    active = [p for p in patients if p.status in ("reported", "analyzed", "in_transit")]
    critical = [p for p in patients if p.severity == "CRITICAL" and p.status != "arrived"]
    in_transit = [a for a in store.list_ambulances() if a.status == "en_route"]
    icu_avail = sum(h.icu_available() for h in hs)
    at_risk = [h.id for h in hs if caps[h.id]["risk_level"] == "HIGH"]

    hospital_summaries = []
    for h in hs:
        c = caps[h.id]
        hospital_summaries.append({
            "id": h.id, "name": h.name, "readiness": h.readiness(),
            "icu_available": h.icu_available(), "icu_capacity": h.icu_capacity,
            "icu_load_pct": h.icu_load_pct(), "er_load_pct": h.er_load_pct(),
            "icu_predicted_60": c["icu"]["predicted_60"], "risk_level": c["risk_level"],
            "risk_score": c["risk_score"], "ct_free": h.ct_free(), "ct_available": h.ct_available,
            "beds_available": h.beds_available(), "staff_ratio": h.staff_ratio(),
            "capabilities": h.capabilities, "lat": h.latitude, "lon": h.longitude,
        })

    return ok({
        "metrics": {
            "active_emergencies": len(active),
            "critical_patients": len(critical),
            "ambulances_in_transit": len(in_transit),
            "available_icu_beds": icu_avail,
            "predicted_ed_surge_pct": sf["surge_pct"],
            "hospitals_at_risk": len(at_risk),
        },
        "environment": env.to_dict(),
        "forecast": sf,
        "hospitals": hospital_summaries,
        "hospitals_at_risk": at_risk,
        "ambulances": [a.to_dict() for a in store.list_ambulances()],
        "incidents": [i.to_dict() for i in store.list_incidents()],
        "patients": [p.to_dict() for p in patients],
        "reservations": [r.to_dict() for r in store.active_reservations()],
        "recent_events": store.bus.recent(12),
    })


routes = [
    Route("/api/health", health),
    Route("/api/auth/login", login, methods=["POST"]),
    Route("/api/environment", get_environment),
    Route("/api/hospitals", list_hospitals),
    Route("/api/hospitals/{hid}", get_hospital),
    Route("/api/hospitals/{hid}/capacity", hospital_capacity),
    Route("/api/hospitals/{hid}/forecast", hospital_forecast),
    Route("/api/ambulances", list_ambulances),
    Route("/api/incidents", list_incidents),
    Route("/api/incidents", create_incident, methods=["POST"]),
    Route("/api/patients", list_patients),
    Route("/api/patients/{pid}", get_patient),
    Route("/api/optimize/destination", optimize_destination, methods=["POST"]),
    Route("/api/dispatch", dispatch, methods=["POST"]),
    Route("/api/dispatch/change", change_destination, methods=["POST"]),
    Route("/api/arrive", arrive, methods=["POST"]),
    Route("/api/resources/reserve", reserve_resources, methods=["POST"]),
    Route("/api/resources", list_resources),
    Route("/api/simulation/scenarios", sim_scenarios),
    Route("/api/simulation/run", sim_run, methods=["POST"]),
    Route("/api/demo/run", demo_run, methods=["POST"]),
    Route("/api/demo/divert", demo_divert, methods=["POST"]),
    Route("/api/events/recent", events_recent),
    Route("/api/dashboard/overview", dashboard_overview),
    Route("/api/admin/reset", admin_reset, methods=["POST"]),
]

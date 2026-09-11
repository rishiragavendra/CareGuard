"""In-memory data store + real-time event bus.

Chosen over a heavy ORM/DB for the prototype: it gives a deterministic, clean
state on every launch (ideal for judging), zero setup, and one-command runs.
The repository interface is intentionally narrow so it could be backed by
SQLAlchemy/PostgreSQL without touching the services or API. All live state
(capacity, reservations, ambulances) mutates here and is broadcast via the bus.
"""
from __future__ import annotations

import asyncio
import itertools
import time
from typing import Dict, List, Optional, Any, Callable

from . import seed as seed_mod
from .models import Hospital, Ambulance, Patient, Incident, Reservation, Environment


class EventBus:
    """Minimal async pub/sub. Handlers get every event; a rolling log is kept
    so late-joining dashboards can replay recent activity."""

    def __init__(self, keep: int = 200) -> None:
        self._subs: List[asyncio.Queue] = []
        self._log: List[dict] = []
        self._keep = keep
        self._seq = itertools.count(1)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._subs.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self._subs:
            self._subs.remove(q)

    def emit(self, type_: str, payload: Optional[dict] = None) -> dict:
        evt = {
            "id": next(self._seq),
            "type": type_,
            "payload": payload or {},
            "ts": round(time.time(), 3),
        }
        self._log.append(evt)
        if len(self._log) > self._keep:
            self._log = self._log[-self._keep :]
        for q in list(self._subs):
            try:
                q.put_nowait(evt)
            except asyncio.QueueFull:  # slow consumer — drop, they can replay
                pass
        return evt

    def recent(self, n: int = 40) -> List[dict]:
        return self._log[-n:]


class Store:
    def __init__(self) -> None:
        self.bus = EventBus()
        self.reset()

    # ------------------------------------------------------------------ #
    def reset(self) -> None:
        self.hospitals: Dict[str, Hospital] = {h.id: h for h in seed_mod.seed_hospitals()}
        self.ambulances: Dict[str, Ambulance] = {a.id: a for a in seed_mod.seed_ambulances()}
        self.environment: Environment = seed_mod.seed_environment()
        self.patients: Dict[str, Patient] = {}
        self.incidents: Dict[str, Incident] = {}
        self.reservations: Dict[str, Reservation] = {}
        self._pid = itertools.count(1042)
        self._iid = itertools.count(5001)
        self._rid = itertools.count(9001)

    # ------------------------------------------------------------------ #
    # id helpers
    def new_patient_id(self) -> str:
        return f"P-{next(self._pid)}"

    def new_incident_id(self) -> str:
        return f"INC-{next(self._iid)}"

    def new_reservation_id(self) -> str:
        return f"RSV-{next(self._rid)}"

    # ------------------------------------------------------------------ #
    # collections
    def list_hospitals(self) -> List[Hospital]:
        return list(self.hospitals.values())

    def get_hospital(self, hid: str) -> Optional[Hospital]:
        return self.hospitals.get(hid)

    def list_ambulances(self) -> List[Ambulance]:
        return list(self.ambulances.values())

    def nearest_available_ambulance(self, loc: List[float]) -> Optional[Ambulance]:
        from .geo import haversine_km

        avail = [a for a in self.ambulances.values() if a.status == "available"]
        if not avail:
            avail = list(self.ambulances.values())
        if not avail:
            return None
        return min(avail, key=lambda a: haversine_km((a.latitude, a.longitude), (loc[0], loc[1])))

    def list_incidents(self) -> List[Incident]:
        return list(self.incidents.values())

    def list_patients(self) -> List[Patient]:
        return list(self.patients.values())

    def list_reservations(self) -> List[Reservation]:
        return list(self.reservations.values())

    def active_reservations(self) -> List[Reservation]:
        return [r for r in self.reservations.values() if r.status == "reserved"]


# Single shared instance used by the app.
store = Store()

"""Deterministic seed data.

Hospitals are placed at realistic coordinates across the Chennai metro region so
the map demo is believable. All patient data is synthetic. Rebuilt on every
launch, giving each demo a clean, deterministic starting state.
"""
from __future__ import annotations

from typing import List

from .models import Hospital, Ambulance, Environment

# Chennai metro center (Marina / Egmore area) — used as the default incident zone.
CITY_CENTER = [13.0604, 80.2496]


def seed_hospitals() -> List[Hospital]:
    return [
        Hospital(
            id="H1", name="CareGuard Medical Center",
            latitude=13.0732, longitude=80.2609, level="tertiary",
            er_capacity=40, er_occupied=18, icu_capacity=20, icu_occupied=12,
            bed_capacity=320, beds_occupied=210, ct_available=True, ct_units=3, ct_in_use=1,
            diagnostic_capacity=92, staff_available=64, staff_required=70,
            capabilities=["cardiac", "stroke", "trauma", "respiratory", "neonatal"],
            accessibility_features=["ramp", "elevator", "wheelchair", "accessible_bay"],
            discharge_rate_per_hr=2.4, base_demand_per_hr=6.0,
        ),
        Hospital(
            id="H2", name="Adyar Multispecialty Hospital",
            latitude=13.0067, longitude=80.2570, level="tertiary",
            er_capacity=36, er_occupied=19, icu_capacity=20, icu_occupied=13,
            bed_capacity=280, beds_occupied=196, ct_available=True, ct_units=2, ct_in_use=1,
            diagnostic_capacity=88, staff_available=61, staff_required=66,
            capabilities=["cardiac", "stroke", "trauma", "respiratory"],
            accessibility_features=["ramp", "elevator", "wheelchair", "accessible_bay", "accessible_path"],
            discharge_rate_per_hr=2.8, base_demand_per_hr=6.5,
        ),
        Hospital(
            id="H3", name="Anna Nagar General Hospital",
            latitude=13.0850, longitude=80.2101, level="secondary",
            er_capacity=28, er_occupied=24, icu_capacity=10, icu_occupied=9,
            bed_capacity=180, beds_occupied=171, ct_available=True, ct_units=1, ct_in_use=1,
            diagnostic_capacity=64, staff_available=22, staff_required=40,
            capabilities=["trauma", "respiratory", "general"],
            accessibility_features=["ramp", "wheelchair"],
            discharge_rate_per_hr=1.6, base_demand_per_hr=7.5,
        ),
        Hospital(
            id="H4", name="Velachery Care Hospital",
            latitude=12.9791, longitude=80.2210, level="secondary",
            er_capacity=30, er_occupied=14, icu_capacity=12, icu_occupied=6,
            bed_capacity=210, beds_occupied=132, ct_available=True, ct_units=2, ct_in_use=1,
            diagnostic_capacity=76, staff_available=44, staff_required=48,
            capabilities=["cardiac", "respiratory", "general", "stroke"],
            accessibility_features=["ramp", "elevator", "wheelchair", "accessible_bay", "accessible_path"],
            discharge_rate_per_hr=2.5, base_demand_per_hr=5.5,
        ),
        Hospital(
            id="H5", name="Porur Trauma & Emergency Institute",
            latitude=13.0359, longitude=80.1567, level="tertiary",
            er_capacity=34, er_occupied=22, icu_capacity=16, icu_occupied=10,
            bed_capacity=250, beds_occupied=188, ct_available=True, ct_units=3, ct_in_use=2,
            diagnostic_capacity=90, staff_available=58, staff_required=64,
            capabilities=["trauma", "cardiac", "stroke", "respiratory", "burns"],
            accessibility_features=["ramp", "elevator", "wheelchair", "accessible_bay"],
            discharge_rate_per_hr=2.2, base_demand_per_hr=6.0,
        ),
        Hospital(
            id="H6", name="Tambaram Community Hospital",
            latitude=12.9249, longitude=80.1000, level="primary",
            er_capacity=22, er_occupied=9, icu_capacity=6, icu_occupied=3,
            bed_capacity=120, beds_occupied=64, ct_available=False, ct_units=0, ct_in_use=0,
            diagnostic_capacity=38, staff_available=18, staff_required=24,
            capabilities=["general", "respiratory"],
            accessibility_features=["ramp", "wheelchair"],
            discharge_rate_per_hr=1.4, base_demand_per_hr=4.0,
        ),
    ]


def seed_ambulances() -> List[Ambulance]:
    return [
        Ambulance(id="A1", latitude=13.0490, longitude=80.2380, unit_type="ALS"),
        Ambulance(id="A2", latitude=13.0210, longitude=80.2440, unit_type="ALS"),
        Ambulance(id="A3", latitude=13.0810, longitude=80.2300, unit_type="BLS"),
        Ambulance(id="A4", latitude=12.9950, longitude=80.1980, unit_type="ALS"),
        Ambulance(id="A5", latitude=13.0400, longitude=80.1700, unit_type="BLS"),
    ]


def seed_environment() -> Environment:
    # Poor air quality + high heat → elevated demand, sets up the demo narrative.
    return Environment(aqi=182, weather="heat", temperature_c=39.0, hazard="none", demand_index=1.35)

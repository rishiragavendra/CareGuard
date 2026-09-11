"""Minimal JWT (HS256) + role-based access — stdlib only, no external dep.

Demonstrates the JWT + RBAC pattern for the prototype. Tokens are signed HS256
and carry the selected role; helpers gate role-restricted data.
"""
from __future__ import annotations

import base64
import hmac
import hashlib
import json
import os
import time
from typing import Optional, Dict

SECRET = os.environ.get("CAREGUARD_SECRET", "careguard-dev-secret").encode()

ROLES = {
    "patient": {"label": "Patient / Attendant", "scopes": ["patient"]},
    "hospital": {"label": "Hospital Management", "scopes": ["hospital"]},
    "ems": {"label": "Ambulance / EMS", "scopes": ["ems"]},
    "coordinator": {"label": "Emergency Coordinator", "scopes": ["patient", "hospital", "ems", "admin"]},
}


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def encode(role: str, name: Optional[str] = None, ttl: int = 43200) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"role": role, "name": name or ROLES.get(role, {}).get("label", role),
               "iat": int(time.time()), "exp": int(time.time()) + ttl}
    seg = f"{_b64e(json.dumps(header).encode())}.{_b64e(json.dumps(payload).encode())}"
    sig = hmac.new(SECRET, seg.encode(), hashlib.sha256).digest()
    return f"{seg}.{_b64e(sig)}"


def decode(token: str) -> Optional[Dict]:
    try:
        h, p, s = token.split(".")
        expected = _b64e(hmac.new(SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, s):
            return None
        payload = json.loads(_b64d(p))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None

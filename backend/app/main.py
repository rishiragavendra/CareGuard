"""CareGuard ASGI application.

Serves the JSON API, the WebSocket event stream, and the built frontend as a
single-origin app — so the whole platform runs from one command with no CORS,
no separate dev server, and no external services.
"""
from __future__ import annotations

import os

from starlette.applications import Starlette
from starlette.routing import Route, WebSocketRoute, Mount
from starlette.staticfiles import StaticFiles
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from .api import routes as api_routes
from .ws import ws_endpoint

# frontend/ lives two levels up from this file (backend/app/main.py)
_HERE = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.environ.get(
    "CAREGUARD_FRONTEND",
    os.path.abspath(os.path.join(_HERE, "..", "..", "frontend")),
)


async def not_found(request):
    return JSONResponse({"error": "not found"}, status_code=404)


routes = [
    *api_routes,
    WebSocketRoute("/ws", ws_endpoint),
]

# Serve the SPA at root if the frontend build exists (html=True → SPA fallback).
if os.path.isdir(FRONTEND_DIR):
    routes.append(Mount("/", app=StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend"))

middleware = [
    Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]),
]

app = Starlette(routes=routes, middleware=middleware)
print("CareGuard backend ready — serving API, /ws, and frontend from", FRONTEND_DIR)

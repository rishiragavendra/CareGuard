"""Real-time event stream over WebSocket.

On connect the client receives a snapshot of recent events, then a live feed of
every event emitted on the bus (incidents, dispatch, capacity changes,
pre-arrival alerts, reservations, arrivals, simulations, ...).
"""
from __future__ import annotations

import asyncio

from starlette.websockets import WebSocket, WebSocketDisconnect

from .store import store


async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    queue = store.bus.subscribe()
    try:
        await websocket.send_json({"type": "snapshot", "payload": {"events": store.bus.recent(20)}})
        while True:
            evt = await queue.get()
            await websocket.send_json(evt)
    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass
    finally:
        store.bus.unsubscribe(queue)

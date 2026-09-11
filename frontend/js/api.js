// API client + live event feed (WebSocket with automatic HTTP-polling fallback).
const BASE = ""; // same-origin (server serves the SPA)

async function req(path, opts = {}) {
  const res = await fetch(BASE + path, {
    headers: { "content-type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).error || msg; } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => req("/api/health"),
  login: (role, name) => req("/api/auth/login", { method: "POST", body: { role, name } }),
  environment: () => req("/api/environment"),
  hospitals: () => req("/api/hospitals"),
  hospital: (id) => req(`/api/hospitals/${id}`),
  capacity: (id) => req(`/api/hospitals/${id}/capacity`),
  ambulances: () => req("/api/ambulances"),
  incidents: () => req("/api/incidents"),
  createIncident: (b) => req("/api/incidents", { method: "POST", body: b }),
  patients: () => req("/api/patients"),
  patient: (id) => req(`/api/patients/${id}`),
  optimize: (patient_id, origin) => req("/api/optimize/destination", { method: "POST", body: { patient_id, origin } }),
  dispatch: (b) => req("/api/dispatch", { method: "POST", body: b }),
  changeDest: (b) => req("/api/dispatch/change", { method: "POST", body: b }),
  arrive: (patient_id) => req("/api/arrive", { method: "POST", body: { patient_id } }),
  reserve: (b) => req("/api/resources/reserve", { method: "POST", body: b }),
  resources: () => req("/api/resources"),
  scenarios: () => req("/api/simulation/scenarios"),
  runSim: (scenario) => req("/api/simulation/run", { method: "POST", body: { scenario } }),
  runDemo: () => req("/api/demo/run", { method: "POST" }),
  divert: (patient_id) => req("/api/demo/divert", { method: "POST", body: { patient_id } }),
  overview: () => req("/api/dashboard/overview"),
  reset: () => req("/api/admin/reset", { method: "POST" }),
};

// ---- Live feed: WebSocket, falling back to polling recent events ----
export class LiveFeed {
  constructor(onEvent, onStatus) {
    this.onEvent = onEvent;
    this.onStatus = onStatus || (() => {});
    this.seen = 0;
    this.ws = null;
    this.pollTimer = null;
    this.mode = "connecting";
  }
  start() {
    this._connectWs();
  }
  _connectWs() {
    try {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws`);
      this.ws = ws;
      let opened = false;
      const failTimer = setTimeout(() => { if (!opened) { try { ws.close(); } catch (_) {} this._fallback(); } }, 2500);
      ws.onopen = () => { opened = true; clearTimeout(failTimer); this.mode = "ws"; this.onStatus("ws"); };
      ws.onmessage = (m) => {
        try {
          const data = JSON.parse(m.data);
          if (data.type === "snapshot") (data.payload.events || []).forEach((e) => { this.seen = Math.max(this.seen, e.id); });
          else this.onEvent(data);
        } catch (_) {}
      };
      ws.onclose = () => { if (this.mode !== "poll") this._fallback(); };
      ws.onerror = () => {};
    } catch (_) { this._fallback(); }
  }
  async _fallback() {
    if (this.mode === "poll") return;
    this.mode = "poll";
    this.onStatus("poll");
    // Prime: skip the historical backlog so old events don't replay as toasts.
    try {
      const { events } = await api._recent(0);
      if (events.length) this.seen = Math.max(this.seen, ...events.map((e) => e.id));
    } catch (_) {}
    const tick = async () => {
      try {
        const { events } = await api._recent(this.seen);
        for (const e of events) { if (e.id > this.seen) { this.seen = e.id; this.onEvent(e); } }
      } catch (_) {}
    };
    this.pollTimer = setInterval(tick, 1800);
  }
  stop() { try { this.ws && this.ws.close(); } catch (_) {} if (this.pollTimer) clearInterval(this.pollTimer); }
}

api._recent = (since = 0) => req(`/api/events/recent?n=60`).then((d) => ({ events: (d.events || []).filter((e) => e.id > since) }));

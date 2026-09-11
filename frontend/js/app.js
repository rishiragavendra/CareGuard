// CareGuard — Simplified SPA Shell & Real-Time Event Wiring
import { h, clear, toast } from "./dom.js";
import { icon } from "./icons.js";
import { api, LiveFeed } from "./api.js";
import { state, subscribe, notify, ROLE_VIEWS } from "./state.js";
import * as V from "./views.js";

const root = document.getElementById("root");
let feed = null;
let refreshTimer = null;

// -------------------------------------------------- boot / login
function boot() {
  clear(root);
  root.appendChild(V.loginView(login));
}

async function login(role) {
  try {
    const res = await api.login(role);
    state.role = role;
    state.label = res.label;
    state.scopes = res.scopes;
    state.view = role;
    await Promise.all([V.refreshOverview(), loadScenarios()]);
    startFeed();
    render();
    toast(`Entered ${res.label}`, "Emergency network connected.", "info");
  } catch (e) {
    // If auth route fails, proceed locally with clean role selection
    state.role = role;
    state.view = role;
    await Promise.all([V.refreshOverview(), loadScenarios()]);
    startFeed();
    render();
  }
}

async function loadScenarios() {
  try {
    const r = await api.scenarios();
    state.scenarios = r.scenarios;
  } catch (_) {
    state.scenarios = [];
  }
}

// -------------------------------------------------- live feed
function startFeed() {
  if (feed) feed.stop();
  feed = new LiveFeed(onEvent, onFeedStatus);
  feed.start();
}

function onFeedStatus(mode) {
  state.feedMode = mode;
}

function onEvent(evt) {
  state.events.push(evt);
  if (state.events.length > 80) state.events = state.events.slice(-80);
  handleEventToast(evt);

  // debounced overview refresh
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(async () => {
    await V.refreshOverview();
    notify();
  }, 350);
}

function handleEventToast(evt) {
  const p = evt.payload || {};
  switch (evt.type) {
    case "prearrival_alert":
      toast("🚨 Pre-Arrival Alert", `${p.hospital_name} · ETA ${p.eta_min} min · Resources pre-assigned`, "critical", 7000);
      break;
    case "destination_change_recommended":
      state.pendingDiversion = p;
      toast("⚠ Hospital Change Recommended", `ICU saturated · Divert to ${p.new_hospital_name} (${p.eta_min} min)`, "warn", 9000);
      break;
    case "destination_changed":
      state.pendingDiversion = null;
      toast("Destination Changed", p.reason || "En route to new destination", "info", 6000);
      break;
    case "hospital_capacity_changed":
      toast("Capacity Update", `${p.hospital_name || p.hospital_id}: ${p.reason || "Capacity adjusted"}`, "warn", 6000);
      break;
    case "patient_arrived":
      toast("Patient Arrived", "Emergency team engaged in care", "success");
      break;
    case "simulation_run":
      if (p.bottleneck) toast("Bottleneck Predicted", `${p.bottleneck.name} likely to strain`, "warn");
      break;
  }
}

// -------------------------------------------------- render shell
function render() {
  clear(root);

  if (!state.role) {
    boot();
    return;
  }

  const container = h("div", { class: "app-container" });

  // Top header
  const header = h("header", { class: "top-header" });

  // Brand Badge (clickable to go back to role selection)
  const brand = h("div", { class: "brand-badge", onClick: doLogout },
    h("div", { class: "logo-icon", html: icon("shield") }),
    h("div", {},
      h("div", { class: "logo-title" }, "CareGuard"),
      h("div", { class: "logo-sub" }, "Emergency care, coordinated.")
    )
  );
  header.appendChild(brand);

  // Role Switcher Navigation (allows instant multi-perspective viewing)
  const roleNav = h("nav", { class: "role-nav" });
  const navItems = [
    { id: "patient", label: "Patient", ic: "user" },
    { id: "ems", label: "Ambulance / EMS", ic: "ambulance" },
    { id: "hospital", label: "Hospital Desk", ic: "hospital" },
    { id: "simulation", label: "What-If", ic: "sim" },
  ];
  navItems.forEach((item) => {
    const active = state.view === item.id;
    const btn = h("button", {
      class: `role-nav-btn ${active ? "active" : ""}`,
      onClick: () => {
        state.view = item.id;
        notify();
      }
    },
      h("span", { html: icon(item.ic), style: { display: "flex", width: "16px" } }),
      item.label
    );
    roleNav.appendChild(btn);
  });
  header.appendChild(roleNav);

  // Actions / Controller (One-touch trigger)
  const actions = h("div", { class: "header-actions" });
  const hasActivePatient = !!(state.data && state.data.patients && state.data.patients.length > 0);

  if (!hasActivePatient) {
    actions.appendChild(h("button", {
      class: "btn btn-danger btn-sm",
      onClick: V.triggerDemo
    }, h("span", { html: icon("bolt"), style: { display: "flex", width: "15px" } }), "Trigger Emergency"));
  } else {
    // During active emergency: offer Diversion trigger or indicate active state
    if (!state.pendingDiversion) {
      actions.appendChild(h("button", {
        class: "btn btn-secondary btn-sm",
        style: { borderColor: "var(--warning)", color: "var(--warning-text)" },
        onClick: V.simulateDiversion
      }, h("span", { html: icon("alert"), style: { display: "flex", width: "15px", color: "var(--warning)" } }), "Simulate ICU Surge"));
    } else {
      actions.appendChild(h("button", {
        class: "btn btn-secondary btn-sm",
        style: { background: "var(--warning-light)", borderColor: "var(--warning)", color: "var(--warning-text)" },
        onClick: () => { state.view = "ems"; notify(); }
      }, h("span", { html: icon("alert"), style: { display: "flex", width: "15px" } }), "⚠ Diversion Pending"));
    }

    actions.appendChild(h("button", {
      class: "btn btn-ghost btn-sm",
      onClick: V.resetSystem
    }, h("span", { html: icon("refresh"), style: { display: "flex", width: "14px" } }), "Reset"));
  }

  actions.appendChild(h("button", {
    class: "btn btn-ghost btn-sm",
    onClick: doLogout
  }, h("span", { html: icon("logout"), style: { display: "flex", width: "14px" } }), "Roles"));

  header.appendChild(actions);
  container.appendChild(header);

  // Main view content
  const main = h("main", { class: "main-view-wrap" });
  renderInto(main);
  container.appendChild(main);

  root.appendChild(container);
}

function renderInto(content) {
  clear(content);
  try {
    switch (state.view) {
      case "patient":
        V.patientView(content);
        break;
      case "ems":
        V.emsView(content);
        break;
      case "hospital":
        V.hospitalView(content);
        break;
      case "simulation":
        V.simulationView(content);
        break;
      default:
        V.patientView(content);
        break;
    }
  } catch (e) {
    content.appendChild(h("div", { class: "card" },
      h("div", { style: { color: "var(--danger)", fontWeight: "700" } }, "View error"),
      h("div", { class: "small text-muted mt-8" }, e.message)
    ));
    console.error("View rendering error:", e);
  }
}

function doLogout() {
  if (feed) feed.stop();
  state.role = null;
  state.data = null;
  state.events = [];
  state.activeEvaluation = null;
  state.demo = null;
  state.pendingDiversion = null;
  boot();
}

// Subscribe to state notifications
subscribe(() => {
  if (state.role) render();
});

// Bootstrap
(async () => {
  try {
    await api.health();
  } catch (_) {}
  boot();
})();

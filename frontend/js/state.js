// Shared client state (plain object + tiny pub/sub).
export const state = {
  role: null,
  label: "",
  scopes: [],
  view: "patient",
  hospitalId: "H1",     // hospital emergency desk focus
  data: null,           // dashboard overview
  scenarios: [],
  demo: null,           // last demo run result
  activePatientId: null,
  activeEvaluation: null,
  pendingDiversion: null, // dynamic destination change alert
  preparedResources: { ICU: false, CT: false, ER_TEAM: false },
  navigating: false,
  feedMode: "connecting",
  events: [],
  simResult: null,
};

const subs = new Set();
export function subscribe(fn) { subs.add(fn); return () => subs.delete(fn); }
export function notify() { subs.forEach((f) => f()); }

export const ROLE_VIEWS = {
  patient:     ["patient"],
  ems:         ["ems"],
  hospital:    ["hospital"],
  simulation:  ["simulation"],
  coordinator: ["ems", "patient", "hospital", "simulation"],
};

export const VIEW_META = {
  patient:    { icon: "user", label: "Patient" },
  ems:        { icon: "ambulance", label: "EMS / Ambulance" },
  hospital:   { icon: "hospital", label: "Hospital Desk" },
  simulation: { icon: "sim", label: "What-If" },
};

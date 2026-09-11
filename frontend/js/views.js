// CareGuard — Simplified Emergency Healthcare Views
// Professional Dark UI: Clinical, operational, low cognitive load.
import { h, clear, toast } from "./dom.js";
import { icon } from "./icons.js";
import { api } from "./api.js";
import { state, notify } from "./state.js";
import { renderMap } from "./viz.js";

// ---------------------------------------------------------------- helpers
export const statusDot = (kind, text) =>
  h("span", { class: `status-dot status-${kind}` },
    h("span", { class: "dot" }),
    text
  );

export const pill = (kind, text, dot = true) =>
  h("span", { class: `status-dot status-${kind}` },
    dot ? h("span", { class: "dot" }) : null,
    text
  );

function capacityProgressBar(label, current, total, unit = "occupied") {
  const pct = Math.min(100, Math.round((current / (total || 1)) * 100));
  const fillClass = pct >= 95 ? "fill-red" : pct >= 75 ? "fill-amber" : "fill-green";
  const box = h("div", { class: "cap-metric-box" });
  box.appendChild(h("div", { class: "cap-title" }, label));
  box.appendChild(h("div", { class: "cap-num" }, `${current} / ${total}`));
  box.appendChild(h("div", { class: "cap-progress-track" },
    h("div", { class: `cap-progress-fill ${fillClass}`, style: { width: `${pct}%` } })
  ));
  box.appendChild(h("div", { class: "text-muted small mt-8" }, `${pct}% ${unit} · ${total - current} available`));
  return box;
}

// ---------------------------------------------------------------- SCREEN 1: SIMPLE LANDING / ROLE ENTRY
export function loginView(onLogin) {
  const wrap = h("div", { class: "landing-wrap" });

  const hero = h("div", { class: "landing-hero" },
    h("div", { class: "landing-logo", html: icon("shield") }),
    h("h1", {}, "CareGuard"),
    h("p", {}, "“ Emergency care, coordinated. ”")
  );
  wrap.appendChild(hero);

  const grid = h("div", { class: "landing-role-grid" });

  const roles = [
    {
      id: "patient",
      ic: "user",
      title: "I’M A PATIENT / ATTENDANT",
      desc: "Instant visibility into your emergency response, ambulance arrival, and hospital preparation.",
      cta: "Continue as Patient",
    },
    {
      id: "ems",
      ic: "ambulance",
      title: "I’M EMS / AMBULANCE",
      desc: "Fast, distraction-free destination recommendation, critical patient needs, and live navigation.",
      cta: "Open EMS Console",
    },
    {
      id: "hospital",
      ic: "hospital",
      title: "I’M A HOSPITAL",
      desc: "See incoming critical patients, ETA, and required resources before arrival.",
      cta: "Open Emergency Desk",
    },
  ];

  roles.forEach((r) => {
    const card = h("div", { class: "landing-role-card", onClick: () => onLogin(r.id) },
      h("div", { class: "card-icon", html: icon(r.ic) }),
      h("h2", {}, r.title),
      h("p", {}, r.desc),
      h("button", { class: "role-cta" }, `${r.cta} →`)
    );
    grid.appendChild(card);
  });
  wrap.appendChild(grid);

  const footer = h("div", { class: "landing-footer" },
    h("button", {
      class: "btn btn-ghost btn-sm",
      onClick: () => onLogin("simulation")
    }, h("span", { html: icon("sim"), style: { display: "flex" } }), "What-If Network Stress Simulation"),
    h("div", { class: "text-muted" }, "CareGuard Emergency Orchestration · Clinical Decision Support Prototype")
  );
  wrap.appendChild(footer);

  return wrap;
}

// ---------------------------------------------------------------- PATIENT EXPERIENCE
// Question: "Am I safe and where am I going?"
export function patientView(root) {
  const d = state.data;
  const patients = (d && d.patients) || [];
  const patient = patients.find((p) => p.id === state.activePatientId) || patients.slice(-1)[0];

  const wrap = h("div", { class: "fade-in" });

  if (!patient) {
    wrap.appendChild(h("div", { class: "card text-center" },
      h("div", { class: "landing-logo", style: { margin: "10px auto 16px" }, html: icon("user") }),
      h("h2", { style: { margin: "0 0 8px" } }, "No Active Emergency"),
      h("p", { class: "text-muted", style: { margin: "0 0 20px" } }, "When an emergency is reported, your live status, ambulance tracking, and hospital readiness will appear here."),
      h("button", { class: "btn btn-danger btn-lg", onClick: triggerDemo },
        h("span", { html: icon("bolt"), style: { display: "flex" } }), "Trigger Emergency Demo")
    ));
    root.appendChild(wrap);
    return;
  }

  const amb = (d.ambulances || []).find((a) => a.patient_id === patient.id);
  const hosp = amb && amb.destination_hospital_id
    ? d.hospitals.find((x) => x.id === amb.destination_hospital_id)
    : (d.hospitals && d.hospitals[0]);

  const ambETA = amb && amb.eta != null ? Math.max(1, Math.round(amb.eta * 0.4)) : 4;
  const hospETA = amb && amb.eta != null ? Math.round(amb.eta) : 11;

  // Status Card
  const statusCard = h("div", { class: "patient-status-card" });
  statusCard.appendChild(h("div", { class: "card-title-sm" }, "CARE GUARD · EMERGENCY STATUS"));
  statusCard.appendChild(h("div", { class: "patient-headline" },
    h("span", { class: "pulse-dot" }),
    "HELP IS ON THE WAY"
  ));

  const infoGrid = h("div", { class: "patient-info-grid" });
  infoGrid.appendChild(h("div", { class: "patient-info-item" },
    h("div", { class: "lbl" }, "Ambulance Arrival"),
    h("div", { class: "val", style: { color: "var(--primary)" } }, `${ambETA} min`)
  ));
  infoGrid.appendChild(h("div", { class: "patient-info-item" },
    h("div", { class: "lbl" }, "Destination Hospital"),
    h("div", { class: "val", style: { fontSize: "16px" } }, hosp ? hosp.name : "CareGuard Medical Center"),
    h("div", { class: "text-muted small mt-8" }, `Hospital ETA: ${hospETA} min`)
  ));
  statusCard.appendChild(infoGrid);

  // Vertical Progression
  const track = h("div", { class: "step-progression" });
  const steps = [
    { title: "Emergency received", done: true, active: false },
    { title: `Ambulance assigned (${amb ? amb.id : "A1"})`, done: true, active: false },
    { title: `Hospital preparing (${hosp ? hosp.name : "CareGuard Medical Center"})`, done: false, active: true },
    { title: "Arrival at emergency department", done: false, active: false },
  ];
  steps.forEach((s) => {
    const cls = s.done ? "completed" : s.active ? "active" : "";
    const row = h("div", { class: `prog-step ${cls}` },
      h("div", { class: "marker" }, s.done ? "✓" : s.active ? "●" : "○"),
      h("span", {}, s.title)
    );
    track.appendChild(row);
  });
  statusCard.appendChild(track);
  wrap.appendChild(statusCard);

  // Reassurance Alert
  wrap.appendChild(h("div", { class: "alert-banner success" },
    h("div", { class: "alert-icon", html: icon("check") }),
    h("div", { class: "alert-content" },
      h("div", { class: "alert-title" }, "Hospital emergency desk notified"),
      h("div", { class: "alert-desc" },
        `${hosp ? hosp.name : "CareGuard Medical Center"} emergency staff and diagnostic teams have received your case details and are preparing resources before you arrive.`
      )
    )
  ));

  // Primary Actions
  const actions = h("div", { class: "flex gap-12 wrap", style: { marginTop: "16px" } });
  actions.appendChild(h("button", {
    class: "btn btn-primary btn-lg",
    style: { flex: 1, minWidth: "180px" },
    onClick: () => toast("Calling EMS Driver", "Connecting to Ambulance Dispatch...", "info")
  }, h("span", { html: icon("phone"), style: { display: "flex" } }), "CALL EMS DISPATCH"));

  actions.appendChild(h("button", {
    class: "btn btn-secondary btn-lg",
    style: { flex: 1, minWidth: "180px" },
    onClick: () => toast("Emergency Contacts Alerted", "SMS notification and live tracking link sent to family.", "success")
  }, h("span", { html: icon("user"), style: { display: "flex" } }), "NOTIFY FAMILY"));

  wrap.appendChild(actions);
  root.appendChild(wrap);
}

// ---------------------------------------------------------------- EMS / AMBULANCE EXPERIENCE
// Question: "Where should I go and how do I get there?"
export function emsView(root) {
  const d = state.data;
  const amb = (d && d.ambulances || []).find((a) => a.status === "en_route") || (d && d.ambulances && d.ambulances[0]);
  const patient = amb && amb.patient_id ? (d.patients || []).find((p) => p.id === amb.patient_id) : null;
  const ev = state.activeEvaluation;

  const wrap = h("div", { class: "fade-in" });

  if (!patient) {
    wrap.appendChild(h("div", { class: "card text-center" },
      h("div", { class: "landing-logo", style: { margin: "10px auto 16px", background: "var(--danger)" }, html: icon("ambulance") }),
      h("h2", { style: { margin: "0 0 8px" } }, "No Active Transport"),
      h("p", { class: "text-muted", style: { margin: "0 0 20px" } }, "Ambulance is standby. Start the emergency workflow to see instant destination guidance and route intelligence."),
      h("button", { class: "btn btn-danger btn-lg", onClick: triggerDemo },
        h("span", { html: icon("bolt"), style: { display: "flex" } }), "Trigger Emergency Demo")
    ));
    root.appendChild(wrap);
    return;
  }

  // 1. DYNAMIC DESTINATION CHANGE ALERT (Top Priority if rerouted)
  if (state.pendingDiversion) {
    const div = state.pendingDiversion;
    const alertBox = h("div", { class: "diversion-alert" },
      h("div", { class: "flex items-center gap-10", style: { marginBottom: "10px" } },
        statusDot("amber", "HOSPITAL CHANGE RECOMMENDED")
      ),
      h("div", { style: { fontSize: "13.5px", color: "var(--text-1)", marginBottom: "12px", lineHeight: "1.5" } },
        h("div", { style: { fontWeight: "700", color: "var(--warning-text)" } }, "Current hospital is reaching capacity limits."),
        h("div", { class: "mt-8" }, `New destination: `, h("strong", {}, div.new_hospital_name)),
        h("div", {}, `Estimated travel time: `, h("strong", { style: { color: "var(--primary)" } }, `${div.eta_min} min`)),
        h("div", { class: "text-muted small mt-8" }, `Clinical Reason: ${div.reason}`)
      ),
      h("div", { class: "flex gap-10 wrap mt-12" },
        h("button", {
          class: "btn btn-primary",
          style: { flex: 1, minWidth: "180px" },
          onClick: () => acceptDiversion()
        }, h("span", { html: icon("check"), style: { display: "flex" } }), "ACCEPT NEW DESTINATION"),
        h("button", {
          class: "btn btn-secondary",
          onClick: () => toast("Alternative Option", "Adyar Multispecialty Hospital is standby.", "info")
        }, "VIEW OTHER OPTION")
      )
    );
    wrap.appendChild(alertBox);
  }

  // 2. PATIENT ACUITY BANNER
  wrap.appendChild(h("div", { class: "ems-banner" },
    h("div", {},
      h("div", { class: "ems-banner-title" },
        statusDot("red", "CRITICAL PATIENT")
      ),
      h("div", { class: "ems-patient-summary" },
        `Age ${patient.age} · Severe respiratory emergency (${patient.symptoms.map((s) => s.replace(/_/g, " ")).join(", ")})`
      )
    ),
    h("div", {}, statusDot("red", "PRIORITY 1"))
  ));

  // 3. RECOMMENDED HOSPITAL CARD
  const rec = ev && ev.recommended;
  const currentHospitalName = rec ? rec.hospital.name : "CareGuard Medical Center";
  const currentETA = rec && rec.route ? rec.route.eta_min : (amb.eta != null ? Math.round(amb.eta) : 11);

  const recoCard = h("div", { class: "ems-reco-card" });
  recoCard.appendChild(h("div", { class: "card-title-sm" }, "OPTIMAL DESTINATION"));

  const recoHeader = h("div", { class: "ems-reco-header" });
  recoHeader.appendChild(h("div", {},
    h("div", { class: "ems-reco-name" }, currentHospitalName),
    h("div", { class: "text-muted small mt-8" }, `${rec && rec.route ? rec.route.distance_km : "4.2"} km · Direct Emergency Bay Access`)
  ));
  recoHeader.appendChild(h("div", { style: { textAlign: "right" } },
    h("div", { class: "ems-reco-eta" }, `${currentETA} min`),
    h("div", { class: "ems-reco-eta-sub" }, "ESTIMATED TRAVEL")
  ));
  recoCard.appendChild(recoHeader);

  // Status flags (restrained status dots)
  const flags = h("div", { class: "ems-flags" });
  flags.appendChild(statusDot("green", "ICU AVAILABLE"));
  flags.appendChild(statusDot("green", "CT ONLINE"));
  flags.appendChild(statusDot("green", "ER READY"));
  flags.appendChild(statusDot("blue", "DIRECT BAY ACCESS"));
  recoCard.appendChild(flags);

  // WHY THIS HOSPITAL? (Plain English operational reasoning)
  const reasonsSec = h("div", { class: "reasons-list" });
  reasonsSec.appendChild(h("div", { class: "reasons-title" }, "WHY THIS HOSPITAL"));

  const reasons = [
    "ICU bed available & reserved",
    "CT scanner online and ready for trauma protocol",
    "Lower expected emergency room load",
    "Direct accessible ambulance bay with zero offload delay",
    "Fastest route with low traffic impedance",
  ];
  reasons.forEach((r) => {
    reasonsSec.appendChild(h("div", { class: "reason-item" },
      h("span", { html: icon("check"), style: { display: "flex" } }),
      r
    ));
  });
  recoCard.appendChild(reasonsSec);
  wrap.appendChild(recoCard);

  // 4. CLEAN SINGLE MAP
  const mapWrap = h("div", { class: "clean-map-wrap" });
  const incident = (d.incidents || []).find((i) => i.patient_id === patient.id) || (d.incidents || []).slice(-1)[0];
  mapWrap.appendChild(renderMap({
    hospitals: d.hospitals || [],
    ambulances: d.ambulances || [],
    incident: incident ? incident.location : null,
    route: rec ? rec.route : null,
    selectedId: rec ? rec.hospital_id : "H1",
  }));
  wrap.appendChild(mapWrap);

  // 5. PRIMARY ACTION BUTTONS
  const actionGrid = h("div", { class: "flex gap-10", style: { marginTop: "14px" } });

  const isNavigating = state.navigating;
  actionGrid.appendChild(h("button", {
    class: `btn ${isNavigating ? "btn-secondary" : "btn-primary"} btn-lg`,
    style: { flex: 2 },
    onClick: () => {
      state.navigating = !state.navigating;
      toast(state.navigating ? "Navigation Active" : "Navigation Paused", `Guiding ambulance to ${currentHospitalName}`, "success");
      notify();
    }
  }, h("span", { html: icon("route"), style: { display: "flex" } }), isNavigating ? "✓ NAVIGATION ACTIVE" : "START NAVIGATION"));

  actionGrid.appendChild(h("button", {
    class: "btn btn-secondary btn-lg",
    style: { flex: 1 },
    onClick: () => toast("Hospital Contact", `Connected to ${currentHospitalName} triage desk.`, "info")
  }, h("span", { html: icon("phone"), style: { display: "flex" } }), "CALL HOSPITAL"));

  wrap.appendChild(actionGrid);
  root.appendChild(wrap);
}

// ---------------------------------------------------------------- HOSPITAL EXPERIENCE
// Question: "Who is coming and what do we need to prepare?"
export function hospitalView(root) {
  const d = state.data;
  if (!d) return;

  const currentHospitalId = state.hospitalId || "H1";
  const hs = (d.hospitals || []).find((x) => x.id === currentHospitalId) || d.hospitals[0];

  const wrap = h("div", { class: "fade-in" });

  // Header & Hospital Switcher
  const deskHeader = h("div", { class: "hospital-desk-header" });
  deskHeader.appendChild(h("div", {},
    h("div", { class: "card-title-sm" }, "HOSPITAL COMMAND DESK"),
    h("h2", { style: { margin: "0", fontSize: "20px", fontWeight: "800", color: "var(--text-1)" } }, hs.name)
  ));

  // Quick hospital picker chips
  const picker = h("div", { class: "flex gap-8 wrap" });
  (d.hospitals || []).slice(0, 3).forEach((hosp) => {
    picker.appendChild(h("button", {
      class: `btn btn-sm ${hosp.id === hs.id ? "btn-primary" : "btn-secondary"}`,
      onClick: () => { state.hospitalId = hosp.id; notify(); }
    }, hosp.name.split(" ")[0]));
  });
  deskHeader.appendChild(picker);
  wrap.appendChild(deskHeader);

  // Incoming Patient Card
  const incoming = (d.reservations || []).filter((r) => r.hospital_id === hs.id).map((r) => {
    const p = (d.patients || []).find((pp) => pp.id === r.patient_id);
    const a = (d.ambulances || []).find((aa) => aa.patient_id === r.patient_id);
    return { r, p, a };
  });

  if (incoming.length > 0) {
    incoming.forEach(({ r, p, a }) => {
      if (!p) return;
      const card = h("div", { class: "incoming-patient-card" });

      const head = h("div", { class: "incoming-header" });
      head.appendChild(h("div", { class: "incoming-title" },
        statusDot("red", "INCOMING CRITICAL PATIENT")
      ));
      head.appendChild(h("div", { class: "incoming-eta-badge" },
        `ETA: ${a && a.eta != null ? Math.round(a.eta) : 11} min`
      ));
      card.appendChild(head);

      // Requirements (Restrained status dots)
      card.appendChild(h("div", { class: "flex gap-8 wrap", style: { marginBottom: "16px" } },
        statusDot("red", "ICU REQUIRED"),
        statusDot("amber", "CT SCANNER REQUIRED"),
        statusDot("blue", "RESPIRATORY SUPPORT")
      ));

      // PREPARE BUTTONS
      card.appendChild(h("div", { class: "card-title-sm", style: { marginTop: "16px" } }, "RAPID PREPARATION ACTIONS"));
      const prepGrid = h("div", { class: "prep-actions-grid" });

      const icuReady = state.preparedResources.ICU;
      prepGrid.appendChild(h("button", {
        class: `prep-action-btn ${icuReady ? "prepared" : ""}`,
        onClick: () => {
          state.preparedResources.ICU = !state.preparedResources.ICU;
          toast(state.preparedResources.ICU ? "ICU Bed Ready" : "ICU Reset", "Bed assigned and ready for incoming patient", "success");
          notify();
        }
      }, h("span", { html: icon("bed") }), icuReady ? "✓ ICU READY" : "PREPARE ICU"));

      const ctReady = state.preparedResources.CT;
      prepGrid.appendChild(h("button", {
        class: `prep-action-btn ${ctReady ? "prepared" : ""}`,
        onClick: () => {
          state.preparedResources.CT = !state.preparedResources.CT;
          toast(state.preparedResources.CT ? "CT Scanner Reserved" : "CT Released", "CT Bay 1 held for trauma arrival", "success");
          notify();
        }
      }, h("span", { html: icon("scan") }), ctReady ? "✓ CT RESERVED" : "RESERVE CT"));

      const staffReady = state.preparedResources.ER_TEAM;
      prepGrid.appendChild(h("button", {
        class: `prep-action-btn ${staffReady ? "prepared" : ""}`,
        onClick: () => {
          state.preparedResources.ER_TEAM = !state.preparedResources.ER_TEAM;
          toast(state.preparedResources.ER_TEAM ? "ER Team Alerted" : "ER Team Standby", "Trauma team paged to Bay 2", "success");
          notify();
        }
      }, h("span", { html: icon("staff") }), staffReady ? "✓ STAFF ALERTED" : "ALERT ER TEAM"));

      card.appendChild(prepGrid);

      // Readiness summary
      card.appendChild(h("div", { class: "card-title-sm", style: { marginTop: "14px" } }, "CURRENT READINESS"));
      const readBox = h("div", { class: "flex between wrap gap-8 small font-bold" },
        h("div", {}, `ICU: `, h("span", { style: { color: icuReady ? "var(--success)" : "var(--primary)" } }, icuReady ? "READY" : "PREPARING")),
        h("div", {}, `ER: `, h("span", { style: { color: staffReady ? "var(--success)" : "var(--primary)" } }, staffReady ? "READY" : "STANDBY")),
        h("div", {}, `CT: `, h("span", { style: { color: ctReady ? "var(--success)" : "var(--text-3)" } }, ctReady ? "RESERVED" : "AVAILABLE")),
        h("div", {}, `STAFF: `, h("span", { style: { color: staffReady ? "var(--success)" : "var(--text-3)" } }, staffReady ? "ALERTED" : "STANDBY"))
      );
      card.appendChild(readBox);

      wrap.appendChild(card);
    });
  } else {
    // If no incoming patient for this hospital
    wrap.appendChild(h("div", { class: "alert-banner info" },
      h("div", { class: "alert-icon", html: icon("check") }),
      h("div", { class: "alert-content" },
        h("div", { class: "alert-title" }, "Emergency Desk Standby"),
        h("div", { class: "alert-desc" }, "No incoming critical cases currently routed to this facility.")
      )
    ));
  }

  // Active Emergencies count & Hospital Capacity
  const capCard = h("div", { class: "card" });
  capCard.appendChild(h("div", { class: "card-title-sm" }, "HOSPITAL CAPACITY & ACTIVE LOAD"));

  const capRow = h("div", { class: "hospital-capacity-row" });
  const icuOccupied = hs.icu_capacity - hs.icu_available;
  capRow.appendChild(capacityProgressBar("ICU OCCUPANCY", icuOccupied, hs.icu_capacity, "occupied"));

  const erOccupied = hs.er_occupied || 18;
  const erCap = hs.er_capacity || 25;
  capRow.appendChild(capacityProgressBar("ER BAYS", erOccupied, erCap, "occupied"));
  capCard.appendChild(capRow);

  // If ICU is full/critical:
  if (hs.icu_available === 0) {
    capCard.appendChild(h("div", { class: "alert-banner warning mt-16" },
      h("div", { class: "alert-icon", html: icon("alert") }),
      h("div", { class: "alert-content" },
        h("div", { class: "alert-title" }, `⚠ ICU Capacity Saturated (${hs.icu_capacity}/${hs.icu_capacity} Occupied)`),
        h("div", { class: "alert-desc" }, "CareGuard recommends diverting subsequent incoming ICU-dependent cases to partner tertiary centers.")
      )
    ));
  }

  wrap.appendChild(capCard);
  root.appendChild(wrap);
}

// ---------------------------------------------------------------- WHAT-IF SIMULATION (Secondary)
export function simulationView(root) {
  const wrap = h("div", { class: "fade-in" });

  wrap.appendChild(h("div", { style: { marginBottom: "20px" } },
    h("h2", { style: { margin: "0 0 6px", fontSize: "22px", fontWeight: "800", color: "var(--text-1)" } }, "What-If Network Stress Simulation"),
    h("p", { class: "text-muted", style: { margin: "0" } }, "Stress-test regional emergency capacity to anticipate bottlenecks and assess redistribution plans.")
  ));

  const simCard = h("div", { class: "card" });
  simCard.appendChild(h("div", { class: "card-title-sm" }, "SELECT A SIMULATION SCENARIO"));

  const grid = h("div", { class: "sim-grid" });
  const scenarios = [
    { id: "surge_10", label: "📈 +10 Emergencies", desc: "Simulate sudden surge of 10 arrivals" },
    { id: "surge_30", label: "🚨 +30 Emergencies", desc: "Simulate mass casualty / disaster demand" },
    { id: "hospital_closure", label: "🏥 Hospital Closure", desc: "Major tertiary facility goes offline" },
    { id: "icu_shortage", label: "🛏️ ICU Shortage", desc: "ICU capacity drops 40% network-wide" },
  ];

  scenarios.forEach((s) => {
    grid.appendChild(h("button", {
      class: "sim-trigger-btn",
      onClick: () => runSimScenario(s.id)
    },
      h("span", { html: icon("play"), style: { display: "flex", color: "var(--primary)" } }),
      h("div", {},
        h("div", {}, s.label),
        h("div", { class: "text-muted small", style: { fontWeight: "400", marginTop: "2px" } }, s.desc)
      )
    ));
  });
  simCard.appendChild(grid);

  // Result Card
  if (state.simResult) {
    const res = state.simResult;
    const resBox = h("div", { class: "sim-output-card" });
    resBox.appendChild(h("div", { class: "card-title-sm" }, `SIMULATION RESULT — ${res.label}`));

    if (res.bottleneck) {
      resBox.appendChild(h("div", { style: { marginBottom: "14px" } },
        h("div", { class: "card-title-sm", style: { color: "var(--danger-text)" } }, "EXPECTED IMPACT"),
        h("div", { style: { fontSize: "15px", fontWeight: "700", color: "var(--danger-text)" } },
          `⚠ ${res.bottleneck.name} ICU capacity likely to become critical (${Math.round(res.bottleneck.icu_utilization_pct)}% occupied).`
        )
      ));
    }

    if (res.recommendation) {
      resBox.appendChild(h("div", {},
        h("div", { class: "card-title-sm", style: { color: "var(--primary)" } }, "RECOMMENDED ACTION"),
        h("div", { style: { fontSize: "14px", fontWeight: "600", color: "var(--text-1)" } },
          res.recommendation
        )
      ));
    }

    simCard.appendChild(resBox);
  }
  wrap.appendChild(simCard);
  root.appendChild(wrap);
}

// ---------------------------------------------------------------- ACTIONS & DEMO CONTROLLER
export async function triggerDemo() {
  toast("Emergency Reported", "67y respiratory patient · Evaluating optimal facilities...", "info");
  try {
    const res = await api.runDemo();
    state.demo = res;
    state.activePatientId = res.patient.id;
    state.activeEvaluation = res.evaluation;
    state.pendingDiversion = null;
    state.preparedResources = { ICU: false, CT: false, ER_TEAM: false };
    state.navigating = false;
    await refreshOverview();
    const rec = res.evaluation.recommended;
    toast("Hospital Recommended", `${rec.hospital.name} · ETA ${res.dispatch.route.eta_min} min`, "success", 6000);
    notify();
  } catch (e) {
    toast("Demo Error", e.message, "danger");
  }
}

export async function simulateDiversion() {
  toast("Simulating ICU Surge", "CareGuard Medical Center ICU capacity reaching limit...", "warn");
  try {
    const res = await api.divert(state.activePatientId);
    state.pendingDiversion = res;
    await refreshOverview();
    toast("⚠ Diversion Recommended", `New destination: ${res.new_hospital_name} (${res.eta_min} min)`, "warn", 7000);
    notify();
  } catch (e) {
    toast("Diversion Error", e.message, "danger");
  }
}

export async function acceptDiversion() {
  if (!state.pendingDiversion) return;
  const div = state.pendingDiversion;
  try {
    await api.changeDest({
      patient_id: div.patient_id,
      new_hospital_id: div.new_hospital_id,
      reason: div.reason,
    });
    state.activeEvaluation = div.evaluation;
    state.hospitalId = div.new_hospital_id;
    state.pendingDiversion = null;
    await refreshOverview();
    toast("Destination Updated", `Ambulance re-routed to ${div.new_hospital_name}`, "success", 6000);
    notify();
  } catch (e) {
    toast("Update Failed", e.message, "danger");
  }
}

export async function resetSystem() {
  try {
    await api.reset();
    state.demo = null;
    state.activeEvaluation = null;
    state.activePatientId = null;
    state.pendingDiversion = null;
    state.preparedResources = { ICU: false, CT: false, ER_TEAM: false };
    state.navigating = false;
    state.events = [];
    state.simResult = null;
    await refreshOverview();
    toast("System Reset", "Clean baseline demo state restored.", "info");
    notify();
  } catch (e) {
    toast("Reset Failed", e.message, "warning");
  }
}

async function runSimScenario(id) {
  try {
    state.simResult = await api.runSim(id);
    toast("Simulation Complete", state.simResult.label, "info");
    notify();
  } catch (e) {
    toast("Simulation Failed", e.message, "danger");
  }
}

export async function refreshOverview() {
  try {
    state.data = await api.overview();
  } catch (e) {
    console.error("Overview fetch error:", e);
  }
}

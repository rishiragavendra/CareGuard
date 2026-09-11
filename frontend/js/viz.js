// CareGuard — Clean SVG Cartography & Emergency Visual Cues
// Dark operational map: canvas #0D131A, route #2F80ED, markers #151E27.
// Zero external dependencies, offline, performant, SVG vector render.
import { icon } from "./icons.js";

const READY_COLOR = { READY: "#2FBF71", LIMITED: "#E9A23B", STRAINED: "#E05252" };
const RISK_COLOR = { LOW: "#2FBF71", MODERATE: "#E9A23B", HIGH: "#E05252" };

function bounds(points) {
  const lats = points.map((p) => p[0]), lons = points.map((p) => p[1]);
  let minLa = Math.min(...lats), maxLa = Math.max(...lats);
  let minLo = Math.min(...lons), maxLo = Math.max(...lons);
  const padLa = (maxLa - minLa) * 0.2 || 0.02, padLo = (maxLo - minLo) * 0.2 || 0.02;
  return { minLa: minLa - padLa, maxLa: maxLa + padLa, minLo: minLo - padLo, maxLo: maxLo + padLo };
}

export function renderMap(opts) {
  const { hospitals = [], incident = null, ambulances = [], route = null,
          selectedId = null, W = 900, H = 500, onHospitalClick = null } = opts;
  const all = [...hospitals.map((h) => [h.lat ?? h.latitude, h.lon ?? h.longitude])];
  if (incident) all.push(incident);
  ambulances.forEach((a) => all.push([a.latitude, a.longitude]));
  if (route && route.polyline) route.polyline.forEach((p) => all.push(p));
  if (all.length === 0) all.push([13.06, 80.25]);
  const b = bounds(all);
  const px = (lon) => ((lon - b.minLo) / (b.maxLo - b.minLo)) * W;
  const py = (lat) => H - ((lat - b.minLa) / (b.maxLa - b.minLa)) * H;

  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

  const mk = (tag, attrs, inner) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (inner != null) e.innerHTML = inner;
    return e;
  };

  // Base background (Dark Cartography Canvas)
  svg.appendChild(mk("rect", { x: 0, y: 0, width: W, height: H, fill: "#0D131A" }));

  // Subtle Geo / Road Grid
  const grid = mk("g", { stroke: "#16202B", "stroke-width": "1.2", opacity: ".75" });
  for (let i = 1; i < 10; i++) grid.appendChild(mk("line", { x1: (W / 10) * i, y1: 0, x2: (W / 10) * i, y2: H }));
  for (let i = 1; i < 6; i++) grid.appendChild(mk("line", { x1: 0, y1: (H / 6) * i, x2: W, y2: (H / 6) * i }));
  svg.appendChild(grid);

  // Soft urban landforms
  const tex = mk("g", { opacity: ".35" });
  [["#111820", 0.35, 0.45], ["#151E27", 0.7, 0.35]].forEach(([c, cx, cy]) => {
    tex.appendChild(mk("ellipse", { cx: W * cx, cy: H * cy, rx: 200, ry: 130, fill: c }));
  });
  svg.appendChild(tex);

  // Active Route
  if (route && route.polyline && route.polyline.length > 1) {
    const d = route.polyline.map((p, i) => `${i ? "L" : "M"}${px(p[1]).toFixed(1)},${py(p[0]).toFixed(1)}`).join(" ");
    // Route glow/halo
    svg.appendChild(mk("path", {
      d, fill: "none", stroke: "rgba(47, 128, 237, 0.2)",
      "stroke-width": "8", "stroke-linecap": "round", opacity: "0.8"
    }));
    // Primary route line
    const line = mk("path", {
      d, fill: "none", stroke: "#2F80ED",
      "stroke-width": "3.5", "stroke-linecap": "round", "stroke-linejoin": "round"
    });
    svg.appendChild(line);
  }

  // Hospitals
  hospitals.forEach((hp) => {
    const x = px(hp.lon ?? hp.longitude), y = py(hp.lat ?? hp.latitude);
    const col = READY_COLOR[hp.readiness] || "#2F80ED";
    const sel = hp.id === selectedId;
    const g = mk("g", { class: "hp-marker", transform: `translate(${x},${y})` });

    if (sel) {
      g.appendChild(mk("circle", { cx: 0, cy: 0, r: 8, fill: "#2F80ED", opacity: ".25" },
        `<animate attributeName="r" values="8;22" dur="2s" repeatCount="indefinite"/><animate attributeName="opacity" values=".4;0" dur="2s" repeatCount="indefinite"/>`));
    }

    // Hospital card marker
    const boxW = sel ? 112 : 82;
    const boxH = 34;
    g.appendChild(mk("rect", {
      x: -16, y: -boxH / 2, width: boxW, height: boxH, rx: 6,
      fill: "#151E27", stroke: sel ? "#2F80ED" : "#263340", "stroke-width": sel ? 1.8 : 1,
    }));

    // Hospital Cross Icon Box
    g.appendChild(mk("rect", { x: -12, y: -11, width: 22, height: 22, rx: 5, fill: col }));
    g.appendChild(mk("path", {
      d: "M-4 -7 h6 v4 h4 v6 h-4 v4 h-6 v-4 h-4 v-6 h4 z",
      fill: "#0B0F14"
    }));

    // Hospital Title & Sub
    const label = mk("g", { transform: `translate(16, 0)` });
    label.appendChild(mk("text", {
      x: 0, y: -2, fill: "#F3F6F8", "font-size": "11", "font-weight": "700",
      "font-family": "Inter, sans-serif"
    }, hp.id === "H1" ? "CareGuard" : hp.id === "H2" ? "Adyar" : hp.id));

    const statusText = sel ? "✓ Optimal" : hp.icu_available > 0 ? `ICU ${hp.icu_available}` : "ICU Full";
    label.appendChild(mk("text", {
      x: 0, y: 11, fill: sel ? "#2F80ED" : col, "font-size": "9.5", "font-weight": "600",
      "font-family": "Inter, sans-serif"
    }, statusText));
    g.appendChild(label);

    if (onHospitalClick) {
      g.style.cursor = "pointer";
      g.addEventListener("click", () => onHospitalClick(hp.id));
    }
    svg.appendChild(g);
  });

  // Ambulances
  ambulances.forEach((a) => {
    const x = px(a.longitude), y = py(a.latitude);
    const active = a.status === "en_route";
    const g = mk("g", { transform: `translate(${x},${y})` });

    if (active) {
      g.appendChild(mk("circle", { cx: 0, cy: 0, r: 10, fill: "#E05252", opacity: ".3" },
        `<animate attributeName="r" values="10;22" dur="1.5s" repeatCount="indefinite"/><animate attributeName="opacity" values=".6;0" dur="1.5s" repeatCount="indefinite"/>`));
    }

    g.appendChild(mk("circle", { cx: 0, cy: 0, r: 13, fill: active ? "#E05252" : "#697681", stroke: "#0B0F14", "stroke-width": 2 }));
    g.appendChild(mk("path", {
      transform: "translate(-7,-7) scale(0.6)", fill: "none", stroke: "#FFFFFF",
      "stroke-width": 2.6, "stroke-linecap": "round", "stroke-linejoin": "round",
      d: "M3 6h11v11H3zM14 9h4l3 3v5h-3M7 17h3"
    }));

    // Ambulance Badge
    const ambLabel = mk("rect", {
      x: 15, y: -9, width: 34, height: 18, rx: 4,
      fill: "#111820", stroke: "#263340", "stroke-width": 1
    });
    g.appendChild(ambLabel);
    g.appendChild(mk("text", {
      x: 32, y: 3, fill: "#F3F6F8", "font-size": "9.5", "font-weight": "700",
      "text-anchor": "middle", "font-family": "Inter, sans-serif"
    }, a.id));

    svg.appendChild(g);
  });

  // Incident / Patient Location
  if (incident) {
    const x = px(incident[1]), y = py(incident[0]);
    const g = mk("g", { transform: `translate(${x},${y})` });

    g.appendChild(mk("circle", { cx: 0, cy: 0, r: 9, fill: "#E9A23B", opacity: ".3" },
      `<animate attributeName="r" values="9;24" dur="1.6s" repeatCount="indefinite"/><animate attributeName="opacity" values=".8;0" dur="1.6s" repeatCount="indefinite"/>`));
    g.appendChild(mk("circle", { cx: 0, cy: 0, r: 8, fill: "#E9A23B", stroke: "#0B0F14", "stroke-width": 2 }));

    // Patient badge
    g.appendChild(mk("rect", {
      x: -28, y: -26, width: 56, height: 18, rx: 4,
      fill: "#151E27", stroke: "#E9A23B", "stroke-width": 1
    }));
    g.appendChild(mk("text", {
      x: 0, y: -13, fill: "#E9A23B", "font-size": "9", "font-weight": "800",
      "text-anchor": "middle", "font-family": "Inter, sans-serif"
    }, "PATIENT"));
    svg.appendChild(g);
  }

  return svg;
}

export { RISK_COLOR, READY_COLOR };

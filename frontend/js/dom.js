// Tiny DOM helpers — no framework. `h` builds elements; `mount` renders HTML.
import { icon } from "./icons.js";

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    el.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
  }
  return el;
}

export const $ = (sel, root = document) => root.querySelector(sel);

export function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

const TOAST_STYLE = {
  info:     { c: "blue",  bg: "rgba(34,211,238,.14)",  ic: "radio" },
  success:  { c: "green", bg: "rgba(46,212,122,.14)",  ic: "check" },
  warn:     { c: "amber", bg: "rgba(245,165,36,.16)",  ic: "alert" },
  critical: { c: "red",   bg: "rgba(255,90,101,.16)",  ic: "alert" },
};

export function toast(title, sub = "", kind = "info", ttl = 5200) {
  const box = document.getElementById("toasts");
  if (!box) return;
  const s = TOAST_STYLE[kind] || TOAST_STYLE.info;
  const t = h("div", { class: "toast" },
    h("div", { class: "ti", style: { background: s.bg, color: `var(--${s.c})` }, html: icon(s.ic) }),
    h("div", {}, h("div", { class: "tt" }, title), sub ? h("div", { class: "ts" }, sub) : null));
  box.appendChild(t);
  setTimeout(() => { t.style.opacity = "0"; t.style.transform = "translateX(20px)"; setTimeout(() => t.remove(), 300); }, ttl);
}

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

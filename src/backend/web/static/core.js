// Shared helpers: the signed-in session, API calls, small DOM and formatting helpers.
// Text from the server is always put in with textContent, never as HTML.
const SESSION_KEY = "trustdesk.session";
const TOUR_KEY = "trustdesk.tour";

export const PEOPLE = [
  { staff_id: 9, name: "Maya Chen", title: "Student Caller", line: "Calls alumni. Sees names and events, not gifts or contact details." },
  { staff_id: 4, name: "Daniel Rivera", title: "Gift Officer", line: "Sees his own donors in full. Suggests duplicate merges." },
  { staff_id: 2, name: "Priya Nair", title: "Data Steward", line: "Sees all records and gifts. Approves or rejects merges." },
  { staff_id: 13, name: "Elena Brooks", title: "Director", line: "Sees everything. Changes nothing." },
];
export const STAFF_NAME = Object.fromEntries(PEOPLE.map((p) => [p.staff_id, p.name]));

export function session() {
  try { return JSON.parse(sessionStorage.getItem(SESSION_KEY)); } catch { return null; }
}
export function saveSession(value) { sessionStorage.setItem(SESSION_KEY, JSON.stringify(value)); }
// One-time hints (the assistant bubble, its first opening) are remembered per sign-in,
// so signing in again, as anyone, shows them again.
export const seen = (key) => Boolean(session()?.seen?.[key]);
export function markSeen(key) {
  const s = session();
  if (!s) return;
  s.seen = { ...(s.seen ?? {}), [key]: true };
  saveSession(s);
}
export function can(permission) { return (session()?.permissions ?? []).includes(permission); }

// The "Try these 4 things" list ticks itself off as the visitor does them.
export function tour() {
  try { return JSON.parse(localStorage.getItem(TOUR_KEY)) ?? {}; } catch { return {}; }
}
export function tick(step) {
  const t = tour();
  if (t[step]) return;
  t[step] = true;
  localStorage.setItem(TOUR_KEY, JSON.stringify(t));
  window.dispatchEvent(new CustomEvent("tour"));
}

// Returns {ok, status, body}. A 401 means the sign-in ran out: go back to the start.
export async function api(path, { method = "GET", body } = {}) {
  const s = session();
  const headers = { "Content-Type": "application/json" };
  if (s?.token) headers.Authorization = "Bearer " + s.token;
  let response;
  try {
    response = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    return { ok: false, status: 0, body: null };
  }
  let data = null;
  try { data = await response.json(); } catch { /* empty body */ }
  if (response.status === 401 && s) { sessionStorage.removeItem(SESSION_KEY); location.hash = "#/"; location.reload(); }
  return { ok: response.ok, status: response.status, body: data };
}

// el("p", {class: "muted"}, "text", childNode)
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v === null || v === undefined) continue;
    if (k === "class") node.className = v; else node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children) if (child !== null && child !== undefined && child !== false) node.append(child);
  return node;
}

export const isRestricted = (v) => v !== null && typeof v === "object" && v.restricted === true;

// The red cross with "Not permitted". The reason shows beside it or on hover.
export function notPermitted(reason, { block = false } = {}) {
  const node = el("span", { class: block ? "np np-block" : "np", title: reason ?? "" },
    el("span", { class: "np-x", "aria-hidden": "true" }, "×"), el("span", {}, "Not permitted"));
  if (block && reason) node.append(el("small", {}, reason));
  return node;
}

export const money = (cents) =>
  cents === null || cents === undefined ? "–" :
    new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(cents / 100);
export const num = (n) => (n === null || n === undefined ? "–" : new Intl.NumberFormat("en-US").format(n));
export function date(value) {
  if (!value) return "–";
  const d = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}
export const LEVEL = { prospect: "Prospect", annual: "Annual donor", leadership: "Leadership donor", major: "Major donor" };
export const initials = (name) => (name ?? "?").split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join("").toUpperCase();

export function avatar(name, size = "") {
  const hue = [...(name ?? "")].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  const a = el("span", { class: `avatar ${size}`, "aria-hidden": "true" }, initials(name));
  a.style.background = `hsl(${hue} 45% 88%)`;
  a.style.color = `hsl(${hue} 55% 25%)`;
  return a;
}

export function friendlyError(result, what = "that") {
  if (result.status === 0) return `We couldn't reach the service. Please check your connection and try again.`;
  if (result.status === 403) return `Your role isn't allowed to see ${what}.`;
  if (result.status === 404) return `We couldn't find ${what}, or you don't have access to it.`;
  return `Something went wrong while loading ${what}. Please try again in a moment.`;
}
export const loading = (text = "Loading…") => el("p", { class: "muted state" }, text);

// ---------- Contact block ----------
const LINKEDIN = "M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z";
const GITHUB = "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12";

function logo(path) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const p = document.createElementNS(ns, "path");
  p.setAttribute("d", path);
  p.setAttribute("fill", "currentColor");
  svg.append(p);
  return svg;
}

function contactLink(href, label, path) {
  return el("a", { class: "contact-link", href, target: "_blank", rel: "noopener noreferrer" }, logo(path), el("span", {}, label));
}

// Who built this, and where to reach them. Used in the landing footer and the sidebar.
export function contactBlock() {
  return el("div", { class: "contact" },
    el("p", { class: "contact-by" }, "Built by Yogananda Manjunath, MS in Data Science, University of New Haven"),
    el("div", { class: "contact-row" },
      el("strong", {}, "Contact"),
      contactLink("https://www.linkedin.com/in/yogananda-manjunath-827113227/", "LinkedIn", LINKEDIN),
      contactLink("https://github.com/Yogananda16/TrustDesk", "Code on GitHub", GITHUB)));
}

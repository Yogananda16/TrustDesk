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

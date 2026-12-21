// Shared by every page: the signed-in session, API calls, and the top bar.
// All text from the server is put in with textContent, never as HTML.
const SESSION_KEY = "trustdesk.session";

export function session() {
  try { return JSON.parse(sessionStorage.getItem(SESSION_KEY)); } catch { return null; }
}
export function saveSession(value) { sessionStorage.setItem(SESSION_KEY, JSON.stringify(value)); }
export function signOut() { sessionStorage.removeItem(SESSION_KEY); location.href = "/app/"; }

// Pages that need a person call this first; it sends everyone else to sign-in.
export function requireSession() {
  const s = session();
  if (!s) { location.href = "/app/"; throw new Error("not signed in"); }
  return s;
}

// Returns {ok, status, body}. A 401 means the token expired: sign in again.
export async function api(path, { method = "GET", body } = {}) {
  const s = session();
  const headers = { "Content-Type": "application/json" };
  if (s?.token) headers.Authorization = `Bearer ${s.token}`;
  const response = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await response.json(); } catch { /* empty body */ }
  if (response.status === 401 && s) signOut();
  return { ok: response.ok, status: response.status, body: data };
}

// Small DOM helper: el("p", {class: "muted"}, "text", childNode)
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v; else node.setAttribute(k, v);
  }
  for (const child of children) node.append(child);
  return node;
}

const PAGES = [
  ["/app/ask.html", "Ask"],
  ["/app/alumni.html", "Alumni and gifts"],
  ["/app/duplicates.html", "Duplicates"],
  ["/app/audit.html", "Audit log"],
];

// Fills <header class="bar"> with the title, a Home link, the pages, and who is
// signed in. Only pages that exist are linked, so the bar grows as pages are added.
export function renderBar(current) {
  const bar = document.querySelector("header.bar");
  const s = session();
  bar.replaceChildren(el("a", { class: "brand", href: "/app/" }, "TrustDesk"));
  const nav = el("nav");
  const home = el("a", { href: "/app/" }, "Home");
  if (current === "/app/") home.setAttribute("aria-current", "page");
  nav.append(home);
  for (const [href, label] of PAGES) {
    if (!window.TRUSTDESK_PAGES?.includes(href)) continue;
    const a = el("a", { href }, label);
    if (href === current) a.setAttribute("aria-current", "page");
    nav.append(a);
  }
  bar.append(nav);
  if (s) {
    const role = s.role.replaceAll("_", " ");
    const who = el("span", { class: "who" }, "Signed in as ", el("strong", {}, s.label), ` (${role}) `);
    who.append(el("a", { href: "/app/" }, "Switch person"));
    const out = el("button", { class: "secondary", type: "button" }, "Sign out");
    out.addEventListener("click", signOut);
    bar.append(who, out);
  }
}

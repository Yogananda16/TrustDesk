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

// Each page, and what a signed-in person needs to open it. A page the person's
// role cannot open stays in the list, greyed, with a one-line reason.
const PAGES = [
  ["/app/ask.html", "Ask", null, ""],
  ["/app/alumni.html", "Alumni and gifts", "alumni.read_basic", "Your role cannot read alumni records."],
  ["/app/duplicates.html", "Duplicates", "dedupe.propose", "Only gift officers and data stewards work on duplicates."],
  ["/app/audit.html", "Audit log", "audit.read", "Only the director and the administrator can read the audit log."],
];

export const ROLE_TITLE = {
  student_caller: "Student Caller",
  gift_officer: "Gift Officer",
  data_steward: "Data Steward",
  admin: "Administrator",
  director: "Director",
};

// Fills <header class="bar"> (shown as the left sidebar) with the title, the pages,
// and who is signed in. Only pages that exist are listed, so it grows as pages are added.
export function renderBar(current) {
  const bar = document.querySelector("header.bar");
  const s = session();
  bar.replaceChildren(el("a", { class: "brand", href: "/app/" }, "TrustDesk"));
  const nav = el("nav");
  const link = (href, label) => {
    const a = el("a", { href }, label);
    if (href === current) a.setAttribute("aria-current", "page");
    return a;
  };
  nav.append(link("/app/", "Home"));
  if (s) {
    for (const [href, label, needs, why] of PAGES) {
      if (!window.TRUSTDESK_PAGES?.includes(href)) continue;
      if (!needs || (s.permissions ?? []).includes(needs)) { nav.append(link(href, label)); continue; }
      const off = el("span", { class: "off", "aria-disabled": "true", title: why }, label);
      off.append(el("small", {}, why));
      nav.append(off);
    }
  }
  bar.append(nav);
  if (s) {
    const out = el("button", { class: "secondary", type: "button" }, "Sign out");
    out.addEventListener("click", signOut);
    bar.append(el("div", { class: "who" },
      el("small", {}, "Signed in as"),
      el("strong", {}, s.label),
      el("span", {}, ROLE_TITLE[s.role] ?? s.role),
      el("a", { href: "/app/" }, "Switch person"),
      out));
  }
}

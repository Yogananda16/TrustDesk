// The signed-in frame: sidebar, top bar, the page, and the assistant panel on every page.
// "?v=2" on modules that existed before the redesign makes a browser holding the old
// file fetch the new one.
import { can, contactBlock, el, session, tour } from "/app/core.js";
import { renderDashboard } from "/app/dashboard.js";
import { renderAlumni, renderProfile } from "/app/alumni.js?v=2";
import { renderDuplicates } from "/app/duplicates.js?v=2";
import { renderAudit } from "/app/audit.js?v=2";
import { mountAssistant } from "/app/assistant.js";

const NAV = [
  { path: "/dashboard", label: "Dashboard" },
  { path: "/alumni", label: "Alumni and donors", needs: "alumni.read_basic", why: "Your role can't open alumni records." },
  { path: "/portfolio", label: "My portfolio", role: "gift_officer", why: "For gift officers, who each look after their own donors." },
  { path: "/duplicates", label: "Duplicates", needs: "dedupe.propose", why: "Only gift officers and data stewards review duplicates." },
  { path: "/audit", label: "Audit log", needs: "audit.read", why: "Only the director can read the audit log." },
];

export function renderShell(root, hash) {
  const s = session();
  const [, section, arg] = hash.split("/");
  const current = section === "portfolio" ? "/portfolio" : `/${section || "dashboard"}`;

  const nav = el("nav", { "aria-label": "Pages" });
  for (const item of NAV) {
    const allowed = item.role ? s.role === item.role : !item.needs || can(item.needs);
    if (allowed) {
      const a = el("a", { href: `#${item.path}` }, item.label);
      if (item.path === current) a.setAttribute("aria-current", "page");
      nav.append(a);
    } else {
      nav.append(el("span", { class: "off", "aria-disabled": "true", title: item.why }, item.label, el("small", {}, item.why)));
    }
  }

  const page = el("main", { class: "page", id: "page" });
  const assistant = mountAssistant();
  root.replaceChildren(el("div", { class: "shell" },
    el("aside", { class: "side" }, el("a", { class: "brand", href: "#/dashboard" }, "TrustDesk"), nav,
      el("p", { class: "note" }, "Every lookup is written to an audit log."), contactBlock()),
    el("div", { class: "top" },
      el("div", { class: "who" }, el("strong", {}, `Signed in as ${s.name}, ${s.title}`)),
      el("a", { href: "#/" }, "Switch person")),
    page,
    el("div", { class: "foot" }, el("span", {}, "TrustDesk"), el("span", {}, "Demo with made-up data")),
    assistant.hint, assistant.button, assistant.panel));
  assistant.sync();

  const blocked = (why) => page.replaceChildren(el("h1", {}, "This page is not open to you"), el("p", { class: "lead" }, why));
  if (current === "/dashboard") { renderDashboard(page); assistant.openOnce(); }
  else if (current === "/alumni" || current === "/portfolio") {
    if (!can("alumni.read_basic")) blocked("Your role can't open alumni records.");
    else if (arg && /^\d+$/.test(arg)) renderProfile(page, Number(arg));
    else renderAlumni(page, current === "/portfolio");
  } else if (current === "/duplicates") can("dedupe.propose") ? renderDuplicates(page) : blocked("Only gift officers and data stewards review duplicates.");
  else if (current === "/audit") can("audit.read") ? renderAudit(page) : blocked("Only the director can read the audit log.");
  else location.hash = "#/dashboard";
  void tour;
}

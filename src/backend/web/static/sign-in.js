import { ROLE_TITLE, api, el, renderBar, saveSession, session } from "/app/app.js";

renderBar("/app/");
// What each person can and cannot do, checked against ROLE_PERMISSIONS in
// src/backend/auth/permissions.py, plus one thing to try.
const GUIDE = {
  student_caller: {
    job: "phone outreach",
    can: "See basic alumni details and events.",
    cannot: "See gifts or contact details.",
    try: "Ask about gifts and get refused.",
  },
  gift_officer: {
    job: "major gifts",
    can: "See gifts and contact details for assigned alumni. Suggest a duplicate merge.",
    cannot: "See other officers' alumni, or approve a merge.",
    try: "On Duplicates, suggest a merge of alumni 4 and 60 (both his).",
  },
  data_steward: {
    job: "advancement systems",
    can: "See all alumni and gifts. Approve or reject suggested duplicates.",
    cannot: "Approve her own suggestion.",
    try: "Approve Daniel's suggestion.",
  },
  director: {
    job: "oversees the office",
    can: "See everything, read-only: all alumni, contact details, gifts, every document, the audit log.",
    cannot: "Suggest, approve or reject a duplicate. Change any data.",
    try: "Open Alumni and gifts, then the Audit log.",
  },
  admin: {
    job: "runs the system",
    can: "Read the audit log and the HR documents.",
    cannot: "See gift amounts or contact details.",
    try: "Open the Audit log.",
  },
};

const notice = document.getElementById("notice");
const list = document.getElementById("people");

function show(text, error) {
  notice.replaceChildren(el("div", { class: `notice${error ? " error" : ""}` }, text));
}

async function signIn(person) {
  const result = await api("/auth/dev-login", { method: "POST", body: { staff_id: person.staff_id } });
  if (!result.ok) { show(result.body?.detail ?? "Sign-in failed.", true); return; }
  saveSession({ token: result.body.token, staff_id: person.staff_id, role: person.role, label: person.label, permissions: person.permissions });
  location.href = window.TRUSTDESK_PAGES[0] ?? "/app/";
}

const roles = await api("/auth/dev-roles");
if (!roles.ok) {
  show("The role picker is only available when the server runs locally (TRUSTDESK_ENVIRONMENT=local).", true);
} else {
  if (session()) show("You are signed in. Pick another person to switch.");
  for (const person of roles.body.people) {
    const g = GUIDE[person.role] ?? { job: "", can: "", cannot: "", try: "" };
    const card = el("div", { class: "card" }, el("h3", {}, person.label));
    card.append(el("p", { class: "job" }, `${ROLE_TITLE[person.role] ?? person.role} (${g.job}), staff ${person.staff_id}`));
    card.append(el("p", {}, el("strong", {}, "Can: "), g.can));
    card.append(el("p", {}, el("strong", {}, "Can't: "), g.cannot));
    card.append(el("p", { class: "muted" }, el("strong", {}, "Try: "), g.try));
    card.title = `Technical permissions: ${person.permissions.join(", ")}`;
    const button = el("button", { type: "button" }, `Sign in as ${person.label.split(" ")[0]}`);
    button.addEventListener("click", () => signIn(person));
    card.append(button);
    list.append(card);
  }
}

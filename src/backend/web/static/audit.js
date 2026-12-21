// Audit log: every lookup and decision, allowed or refused, in plain words.
import { STAFF_NAME, api, el, friendlyError, loading, num, tick } from "/app/core.js";

const ROLE = { student_caller: "Student Caller", gift_officer: "Gift Officer", data_steward: "Data Steward", director: "Director", admin: "Administrator" };
const ACTION = {
  "office.dashboard": "Opened the dashboard",
  "office.alumni_list": "Browsed the alumni list",
  "office.alumni_profile": "Opened an alumni record",
  "dedupe.propose": "Suggested a duplicate merge",
  "dedupe.approve": "Approved a duplicate merge",
  "dedupe.reject": "Rejected a duplicate merge",
  find_alumni: "Assistant searched for alumni",
  get_alumni: "Assistant opened an alumni record",
  list_gifts: "Assistant looked up gifts",
  giving_summary: "Assistant added up giving",
  list_events: "Assistant looked up events",
  list_staff: "Assistant looked up staff",
};
const action = (tool) => ACTION[tool] ?? (tool.startsWith("office.") || tool.startsWith("dedupe.") ? "Used the office tool" : "Assistant looked something up");
const when = (at) => new Date(at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export async function renderAudit(page) {
  const body = el("div");
  const person = el("select", { "aria-label": "Person" }, el("option", { value: "" }, "Everyone"),
    ...Object.entries(STAFF_NAME).map(([id, name]) => el("option", { value: id }, name)));
  const outcome = el("select", { "aria-label": "Result" }, el("option", { value: "" }, "Allowed and refused"),
    el("option", { value: "allowed" }, "Allowed only"), el("option", { value: "denied" }, "Refused only"));
  const refresh = el("button", { type: "button", class: "ghost" }, "Refresh");
  page.replaceChildren(el("h1", {}, "Audit log"),
    el("p", { class: "lead" }, "Every lookup and every decision is written here, including the ones that were refused. Newest first."),
    el("div", { class: "toolbar" }, person, outcome, refresh), body);

  let entries = [];
  const draw = () => {
    const shown = entries.filter((e) => (!person.value || String(e.staff_id) === person.value) && (!outcome.value || (outcome.value === "allowed") === (e.outcome === "allowed")));
    if (!shown.length) { body.replaceChildren(el("div", { class: "card" }, el("p", { class: "muted" }, "Nothing matches these filters yet."))); return; }
    body.replaceChildren(el("div", { class: "tablewrap" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["When", "Who", "Role", "What they did", "Result", "Records"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...shown.map((e) => el("tr", {},
        el("td", {}, when(e.at)), el("td", {}, STAFF_NAME[e.staff_id] ?? "A staff member"), el("td", {}, ROLE[e.role] ?? "Staff"),
        el("td", {}, action(e.tool)),
        el("td", {}, e.outcome === "allowed" ? el("span", { class: "tag ok" }, "Allowed") : el("span", { class: "tag bad" }, "Refused")),
        el("td", {}, e.row_count === null || e.row_count === undefined ? "–" : num(e.row_count))))))),
    el("p", { class: "muted" }, `${num(shown.length)} of the latest ${num(entries.length)} entries.`));
  };
  const load = async () => {
    body.replaceChildren(loading());
    const r = await api("/audit?limit=200");
    if (!r.ok) { body.replaceChildren(el("div", { class: "banner error" }, friendlyError(r, "the audit log"))); return; }
    entries = r.body.entries;
    tick("audit");
    draw();
  };
  person.addEventListener("change", draw);
  outcome.addEventListener("change", draw);
  refresh.addEventListener("click", load);
  await load();
}

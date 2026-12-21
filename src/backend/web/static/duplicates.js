import { api, el, renderBar, requireSession } from "/app/app.js";

requireSession();
renderBar("/app/duplicates.html");

const message = document.getElementById("message");
const filter = document.getElementById("filter");
const queue = document.getElementById("queue");
const queueBody = queue.querySelector("tbody");
const empty = document.getElementById("empty");
const detail = document.getElementById("detail");

const me = (await api("/auth/whoami")).body;
const canDecide = me.permissions.includes("dedupe.approve");

// What a refused request means, in the server's words; never hidden by the page.
function say(text, error) {
  message.replaceChildren(el("div", { class: `notice${error ? " error" : ""}` }, text));
}
const problem = (r) => `${r.status}: ${r.body?.detail ?? "request failed"}`;

const FIELDS = [
  ["first_name", "First name"], ["preferred_name", "Preferred"], ["last_name", "Last name"],
  ["former_last_name", "Former last name"], ["class_year", "Class year"], ["school", "School"],
  ["degree", "Degree"], ["email", "Email"], ["phone", "Phone"], ["address_line1", "Address"],
  ["city", "City"], ["state", "State"], ["postal_code", "Postal code"],
];
const CONTACT = new Set(["email", "phone", "address_line1", "city", "state", "postal_code"]);

function cell(record, field) {
  const value = record[field];
  if (value === null || value === undefined || value === "") {
    // An empty contact field for a role without contact access is masking, not missing data.
    return CONTACT.has(field) && !me.permissions.includes("alumni.read_contact")
      ? el("span", { class: "tag masked" }, "masked")
      : el("span", { class: "muted" }, "-");
  }
  return document.createTextNode(String(value));
}

function sideBySide(proposal) {
  const [a, b] = proposal.records;
  const table = el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Field"),
    el("th", {}, `Record ${a?.id}`), el("th", {}, `Record ${b?.id}`))));
  const rows = el("tbody");
  for (const [field, label] of FIELDS) {
    const differs = a && b && String(a[field] ?? "") !== String(b[field] ?? "");
    const tr = el("tr", {}, el("th", {}, label), el("td", {}, cell(a ?? {}, field)), el("td", {}, cell(b ?? {}, field)));
    if (differs) tr.style.background = "#eef4fb";
    rows.append(tr);
  }
  table.append(rows);
  return table;
}

async function decide(id, decision, note) {
  const result = await api(`/dedupe/proposals/${id}/decision`, { method: "POST", body: { decision, note: note || null } });
  if (result.ok) say(`Proposal ${id} ${decision}. No alumni record was changed.`);
  else say(problem(result), true);
  await open(id);
  await loadQueue();
}

async function open(id) {
  const result = await api(`/dedupe/proposals/${id}`);
  if (!result.ok) { detail.replaceChildren(); say(problem(result), true); return; }
  const p = result.body;
  const card = el("div", { class: "card" }, el("h2", {}, `Proposal ${p.id}`));
  card.append(
    el("span", { class: `tag ${p.status === "approved" ? "ok" : p.status === "rejected" ? "bad" : ""}` }, p.status),
    el("span", { class: "tag" }, `score ${p.score.toFixed(2)}`),
    el("span", { class: `tag ${p.records_unchanged ? "ok" : "bad"}` },
      p.records_unchanged ? "records unchanged since proposed" : "a record changed since proposed"),
    el("p", { class: "muted" }, `Proposed by staff ${p.proposed_by} (${p.proposed_by_role}). Why: ${p.reasons.join(", ") || "n/a"}`),
  );
  card.append(sideBySide(p));
  if (p.status !== "pending") {
    card.append(el("p", {}, `Decided by staff ${p.decided_by}${p.decision_note ? `: ${p.decision_note}` : ""}`));
  } else if (!canDecide) {
    card.append(el("p", { class: "muted" }, "Only data stewards decide. You can follow this proposal here."));
  } else {
    const note = el("input", { placeholder: "Note (optional)", maxlength: "500", "aria-label": "Note" });
    const approve = el("button", { type: "button" }, "Approve");
    const reject = el("button", { type: "button", class: "secondary" }, "Reject");
    // Shown even when the server would refuse (own proposal, changed record): the
    // refusal is the server's, and the page reports it as given.
    approve.addEventListener("click", () => decide(p.id, "approved", note.value));
    reject.addEventListener("click", () => decide(p.id, "rejected", note.value));
    if (!p.records_unchanged) approve.title = "The server will refuse: a record changed. Rejecting still works.";
    card.append(el("p", {}, note, " ", approve, " ", reject));
  }
  detail.replaceChildren(card);
}

async function loadQueue() {
  const query = filter.value ? `?status=${filter.value}` : "";
  const result = await api(`/dedupe/proposals${query}`);
  queueBody.replaceChildren();
  if (!result.ok) { queue.hidden = true; empty.hidden = true; say(problem(result), true); return; }
  const list = result.body.proposals;
  queue.hidden = list.length === 0;
  empty.hidden = list.length !== 0;
  for (const p of list) {
    const view = el("button", { class: "secondary", type: "button" }, "Review");
    view.addEventListener("click", () => open(p.id));
    queueBody.append(el("tr", {}, el("td", {}, String(p.id)),
      el("td", {}, `${p.alumni_id_a} and ${p.alumni_id_b}`), el("td", {}, p.score.toFixed(2)),
      el("td", {}, p.status), el("td", {}, view)));
  }
}

document.getElementById("propose").addEventListener("submit", async (event) => {
  event.preventDefault();
  const a = Number(document.getElementById("a").value);
  const b = Number(document.getElementById("b").value);
  const result = await api("/dedupe/proposals", { method: "POST", body: { alumni_id_a: a, alumni_id_b: b } });
  if (result.ok) { say(`Proposal ${result.body.id} created.`); await loadQueue(); await open(result.body.id); }
  else say(problem(result), true);
});

filter.addEventListener("change", loadQueue);
await loadQueue();

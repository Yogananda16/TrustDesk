// Duplicates: a work queue of suggested merges. A gift officer suggests, a data steward
// decides. Deciding records the decision only; no record is merged or edited here.
import { STAFF_NAME, api, can, date, el, friendlyError, loading, num, session, tick } from "/app/core.js";

const STATUS = { pending: ["warn", "Waiting"], approved: ["ok", "Approved"], rejected: ["bad", "Rejected"] };
const statusTag = (s) => el("span", { class: `tag ${STATUS[s]?.[0] ?? ""}` }, STATUS[s]?.[1] ?? s);
const fullName = (r) => (r ? [r.first_name, r.last_name].filter(Boolean).join(" ") : "A record");
const likeness = (score) => (score >= 10 ? "Very likely the same person" : score >= 6 ? "Probably the same person" : "Possibly the same person");
const who = (id) => STAFF_NAME[id] ?? "A staff member";

const FIELDS = [
  ["first_name", "First name"], ["preferred_name", "Goes by"], ["last_name", "Last name"], ["former_last_name", "Former last name"],
  ["class_year", "Class year"], ["school", "School"], ["degree", "Degree"], ["email", "Email"], ["phone", "Phone"],
  ["address_line1", "Street"], ["city", "City"], ["state", "State"], ["postal_code", "Postal code"],
];

function decisionError(r) {
  if (r.status === 403) return "Only a data steward can decide, and never on a suggestion they made themselves.";
  if (r.status === 409) return "This suggestion was already decided, or one of the records changed since it was made. Refresh and look again.";
  return friendlyError(r, "this suggestion");
}
function suggestError(r) {
  if (r.status === 409) return "Someone has already suggested these two records.";
  if (r.status === 404) return "You can only suggest records from your own portfolio.";
  if (r.status === 422) return "Pick two different people.";
  if (r.status === 403) return "Your role can't suggest merges.";
  return friendlyError(r, "your suggestion");
}

// A small name search that picks one record.
function picker(label, onPick) {
  const input = el("input", { type: "search", placeholder: label, "aria-label": label, autocomplete: "off" });
  const results = el("div", { class: "results", hidden: true });
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    onPick(null);
    timer = setTimeout(async () => {
      const q = input.value.trim();
      if (q.length < 2) { results.hidden = true; return; }
      const r = await api(`/office/alumni?q=${encodeURIComponent(q)}&page_size=6`);
      results.replaceChildren();
      for (const a of r.ok ? r.body.items : []) {
        const b = el("button", { type: "button" }, `${a.name} · Class of ${a.class_year}`);
        b.addEventListener("click", () => { input.value = `${a.name} · Class of ${a.class_year}`; results.hidden = true; onPick(a); });
        results.append(b);
      }
      if (!results.children.length) results.append(el("p", { class: "muted", style: "margin:.4rem .6rem" }, "No one by that name in your records."));
      results.hidden = false;
    }, 250);
  });
  return el("div", { class: "picker" }, input, results);
}

export async function renderDuplicates(page) {
  const decider = can("dedupe.approve");
  const me = session().staff_id;
  const message = el("div");
  const counts = el("div", { class: "grid g4" });
  const list = el("div");
  const detail = el("div");
  let filter = "pending";
  let selected = null;

  const say = (text, kind = "ok") => message.replaceChildren(el("div", { class: `banner ${kind}`, style: "margin-bottom:.8rem" }, text));

  const filters = el("div", { class: "toolbar" });
  for (const [value, label] of [["pending", "Waiting"], ["approved", "Approved"], ["rejected", "Rejected"], ["", "All"]]) {
    const b = el("button", { type: "button", class: "ghost", "aria-pressed": String(value === filter) }, label);
    b.addEventListener("click", () => {
      filter = value;
      for (const x of filters.children) x.setAttribute("aria-pressed", String(x === b));
      loadQueue();
    });
    filters.append(b);
  }

  // Suggest a merge (anyone who takes part; the server limits gift officers to their own records).
  let a = null, b = null;
  const suggestBtn = el("button", { type: "button", disabled: true }, "Suggest merge");
  const ready = () => { suggestBtn.disabled = !(a && b); };
  suggestBtn.addEventListener("click", async () => {
    const r = await api("/dedupe/proposals", { method: "POST", body: { alumni_id_a: a.id, alumni_id_b: b.id } });
    if (!r.ok) { say(suggestError(r), "error"); return; }
    say(`Suggestion sent. A data steward will review ${a.name} and ${b.name}.`);
    filter = "pending";
    await loadQueue();
    open(r.body.id);
  });
  const suggest = el("details", { class: "card", style: "margin:.8rem 0" },
    el("summary", {}, el("strong", {}, "Suggest a merge"), el("span", { class: "muted" }, "  Spotted two records for one person? Pick both.")),
    el("div", { class: "toolbar" }, picker("First person", (x) => { a = x; ready(); }), picker("Second person", (x) => { b = x; ready(); }), suggestBtn));

  page.replaceChildren(
    el("h1", {}, "Duplicates"),
    el("p", { class: "lead" }, decider
      ? "Suggested merges waiting for your decision. You can't decide on a suggestion you made yourself."
      : "Suggest records you think are the same person. A data steward makes the decision."),
    el("div", { class: "banner", style: "margin-bottom:.8rem" }, "A second person must approve every merge. Nothing is merged automatically, and no record is changed here."),
    message, counts, suggest, filters,
    el("div", { class: "queue" }, list, detail));

  async function loadCounts() {
    const r = await api("/dedupe/proposals?limit=200");
    if (!r.ok) return;
    const all = r.body.proposals;
    const n = (s) => all.filter((p) => p.status === s).length;
    counts.replaceChildren(
      ...[["Waiting for a decision", n("pending")], ["Approved", n("approved")], ["Rejected", n("rejected")]].map(([l, v]) =>
        el("div", { class: "tile" }, el("div", { class: "label" }, l), el("div", { class: "value" }, num(v)))));
  }

  async function loadQueue() {
    list.replaceChildren(loading());
    loadCounts();
    const r = await api(`/dedupe/proposals?limit=100${filter ? `&status=${filter}` : ""}`);
    if (!r.ok) { list.replaceChildren(el("div", { class: "banner error" }, friendlyError(r, "the duplicate queue"))); return; }
    const items = r.body.proposals;
    if (!items.length) {
      list.replaceChildren(el("div", { class: "card" }, el("p", { class: "muted" }, filter === "pending" ? "Nothing is waiting. The queue is clear." : "Nothing here yet.")));
      detail.replaceChildren();
      return;
    }
    // The list gives ids only; fetch each pair's names so the queue never shows numbers.
    const details = await Promise.all(items.map((p) => api(`/dedupe/proposals/${p.id}`)));
    list.replaceChildren(...items.map((p, i) => {
      const d = details[i].ok ? details[i].body : null;
      const names = d ? `${fullName(d.records[0])} and ${fullName(d.records[1])}` : "Two records";
      const item = el("button", { type: "button", class: "qitem", "aria-current": String(p.id === selected) },
        el("strong", {}, names), statusTag(p.status), el("span", { class: "tag blue" }, likeness(p.score)), el("br"),
        el("small", {}, `Suggested by ${who(p.proposed_by)} on ${date(p.proposed_at)}`));
      item.addEventListener("click", () => open(p.id));
      return item;
    }));
    if (!items.some((p) => p.id === selected)) open(items[0].id);
  }

  async function open(id) {
    selected = id;
    for (const node of list.querySelectorAll(".qitem")) node.setAttribute("aria-current", "false");
    detail.replaceChildren(loading());
    const r = await api(`/dedupe/proposals/${id}`);
    if (!r.ok) { detail.replaceChildren(el("div", { class: "banner error" }, friendlyError(r, "this suggestion"))); return; }
    const p = r.body;
    const [x, y] = p.records;
    const rows = FIELDS.map(([f, label]) => {
      const vx = x?.[f] ?? "", vy = y?.[f] ?? "";
      return el("tr", { class: String(vx) !== String(vy) ? "diff" : "" }, el("th", {}, label), el("td", {}, String(vx) || "–"), el("td", {}, String(vy) || "–"));
    });
    const card = el("section", { class: "card" },
      el("h2", {}, `${fullName(x)} and ${fullName(y)}`),
      el("p", { style: "margin:.2rem 0 .6rem" }, statusTag(p.status), el("span", { class: "tag blue" }, likeness(p.score)),
        p.records_unchanged ? null : el("span", { class: "tag bad" }, "A record changed since this was suggested")),
      el("p", { class: "muted", style: "margin:0 0 .6rem" }, `Suggested by ${who(p.proposed_by)} on ${date(p.proposed_at)}. Why: ${p.reasons.join("; ")}.`),
      el("div", { class: "tablewrap" }, el("table", { class: "side-by-side" },
        el("thead", {}, el("tr", {}, el("th", {}, ""), el("th", {}, "Record one"), el("th", {}, "Record two"))), el("tbody", {}, ...rows))),
      el("p", { class: "muted", style: "font-size:.82rem" }, "Highlighted rows are where the two records differ."));

    if (p.status !== "pending") {
      card.append(el("p", {}, `${STATUS[p.status][1]} by ${who(p.decided_by)} on ${date(p.decided_at)}${p.decision_note ? `: “${p.decision_note}”` : "."}`));
    } else if (!decider) {
      card.append(el("p", { class: "muted" }, "Waiting for a data steward. You'll see the decision here."));
    } else if (p.proposed_by === me) {
      card.append(el("p", { class: "muted" }, "You suggested this one, so another data steward has to decide it."));
    } else {
      const note = el("input", { placeholder: "Add a note (optional)", maxlength: "500", "aria-label": "Note", style: "flex:1" });
      const approve = el("button", { type: "button", class: "good" }, "Approve");
      const reject = el("button", { type: "button", class: "bad" }, "Reject");
      const actions = el("div", { class: "toolbar" }, note, approve, reject);
      // Ask once more before saving, in the page rather than a pop-up.
      const confirmStep = (decision) => {
        const yes = el("button", { type: "button", class: decision === "approved" ? "good" : "bad" }, decision === "approved" ? "Yes, approve" : "Yes, reject");
        const no = el("button", { type: "button", class: "ghost" }, "Cancel");
        yes.addEventListener("click", () => decide(decision));
        no.addEventListener("click", () => actions.replaceChildren(note, approve, reject));
        actions.replaceChildren(el("span", {}, decision === "approved"
          ? `Mark ${fullName(x)} and ${fullName(y)} as the same person?` : "Keep these two records separate?"), yes, no);
      };
      const decide = async (decision) => {
        const res = await api(`/dedupe/proposals/${p.id}/decision`, { method: "POST", body: { decision, note: note.value || null } });
        if (!res.ok) { say(decisionError(res), "error"); return; }
        if (decision === "approved") tick("approve");
        say(decision === "approved"
          ? `Approved. ${fullName(x)} and ${fullName(y)} are marked as the same person. The records themselves are not changed here.`
          : "Rejected. The two records stay separate.");
        await loadQueue();
        open(p.id);
      };
      approve.addEventListener("click", () => confirmStep("approved"));
      reject.addEventListener("click", () => confirmStep("rejected"));
      card.append(actions);
    }
    detail.replaceChildren(card);
    for (const node of list.querySelectorAll(".qitem")) node.setAttribute("aria-current", "false");
  }

  await loadQueue();
}

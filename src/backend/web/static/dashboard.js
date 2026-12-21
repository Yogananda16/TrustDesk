// Dashboard: a greeting, one tile per figure (a red cross where the role may not see it),
// and the "Try these 4 things" list.
import { api, avatar, date, el, friendlyError, isRestricted, loading, money, notPermitted, num, session, tour, LEVEL } from "/app/core.js";

function tile(label, data, show, hint) {
  if (isRestricted(data)) {
    return el("div", { class: "tile off" }, el("div", { class: "label" }, label), notPermitted(data.reason, { block: true }));
  }
  return el("div", { class: "tile" }, el("div", { class: "label" }, label), el("div", { class: "value" }, show(data)),
    hint ? el("div", { class: "hint" }, typeof hint === "function" ? hint(data) : hint) : null);
}

const STEPS = [
  ["switch", "Switch to another person"],
  ["ask", "Ask the assistant a question"],
  ["approve", "Approve a duplicate (as the data steward)"],
  ["audit", "Open the audit log (as the director)"],
];

function checklist() {
  const box = el("section", { class: "card" }, el("h2", {}, "Try these 4 things"));
  const list = el("ul", { class: "todo" });
  const draw = () => {
    const t = tour();
    list.replaceChildren(...STEPS.map(([key, label]) =>
      el("li", { class: t[key] ? "done" : "" }, el("span", { class: "box-c" }, t[key] ? "✓" : ""), el("span", {}, label))));
  };
  draw();
  window.addEventListener("tour", draw);
  box.append(list);
  return box;
}

export async function renderDashboard(page) {
  const s = session();
  page.replaceChildren(el("h1", {}, `Welcome, ${s.name.split(" ")[0]}`), loading());
  const r = await api("/office/dashboard");
  if (!r.ok) { page.replaceChildren(el("h1", {}, `Welcome, ${s.name.split(" ")[0]}`), el("div", { class: "banner error" }, friendlyError(r, "the dashboard"))); return; }
  const d = r.body;
  const yourOwn = d.scope === "assigned_only";
  const g = d.giving;

  const tiles = el("div", { class: "grid kpis" },
    tile(yourOwn ? "Alumni in your portfolio" : "Alumni on record", d.alumni, (a) => num(a.total), (a) => `${num(a.active)} active`),
    tile(isRestricted(g) ? "Given this year" : `Given in ${g.year}`, g, (x) => money(x.this_year_cents), (x) => `${num(x.this_year_gifts)} gifts from ${num(x.this_year_donors)} donors`),
    tile("Donors and prospects", g, (x) => `${num(x.donors)} / ${num(x.prospects)}`, "Donors / people not yet giving"),
    tile("Pledges still to pay", d.pledges, (p) => money(p.open_outstanding_cents), (p) => `${num(p.open_count)} open, ${num(p.due_within_180_days)} due within 6 months`),
    tile("Duplicates waiting", d.duplicates, (x) => num(x.pending), "Suggested merges awaiting a decision"),
    tile("Do not contact", d.alumni, (a) => num(a.do_not_contact), "Asked not to be called or emailed"),
    tile("Missing an email", d.data_health, (h) => num(h.missing_email), (h) => `${num(h.missing_phone)} missing a phone number`),
    tile("Not updated in 3 years", d.data_health, (h) => num(h.not_updated_in_3_years), "Records that may be out of date"));

  const gifts = isRestricted(d.recent_gifts)
    ? notPermitted(d.recent_gifts.reason, { block: true })
    : el("div", { class: "tablewrap" }, el("table", {}, el("thead", {}, el("tr", {}, ...["Donor", "Gift", "Fund", "Date"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...d.recent_gifts.map((x) => {
        const row = el("tr", { class: "link" }, el("td", {}, el("span", { class: "who-cell" }, avatar(x.name), el("strong", {}, x.name))), el("td", {}, money(x.amount_cents)), el("td", {}, x.fund ?? "–"), el("td", {}, date(x.gift_date)));
        row.addEventListener("click", () => { location.hash = `#/alumni/${x.alumni_id}`; });
        return row;
      }))));

  const events = isRestricted(d.recent_events)
    ? notPermitted(d.recent_events.reason, { block: true })
    : el("ul", { class: "timeline" }, ...d.recent_events.map((e) => el("li", {}, el("strong", {}, e.name), el("small", {}, `${date(e.event_date)} · ${e.location} · ${num(e.attendees)} attended`))));

  let levels = null;
  if (!isRestricted(g)) {
    const max = Math.max(1, ...Object.values(g.by_level).map((l) => l.count));
    levels = el("section", { class: "card bars" }, el("h2", {}, "Alumni by giving level"),
      ...["major", "leadership", "annual", "prospect"].map((k) =>
        el("div", { class: "row" }, el("span", {}, LEVEL[k]), el("span", { class: "bar" }, el("i", { style: `width:${(g.by_level[k].count / max) * 100}%` })), el("span", {}, num(g.by_level[k].count)))));
  } else {
    levels = el("section", { class: "card" }, el("h2", {}, "Alumni by giving level"), notPermitted(g.reason, { block: true }));
  }

  page.replaceChildren(
    el("h1", {}, `Welcome, ${s.name.split(" ")[0]}`),
    el("p", { class: "lead" }, yourOwn ? `You see your own portfolio. Figures are as of ${date(d.as_of)}.` : `Figures are as of ${date(d.as_of)}. Boxes marked "Not permitted" are closed to your role.`),
    tiles,
    el("div", { class: "grid g2", style: "margin-top:.8rem" },
      el("section", { class: "card" }, el("h2", {}, "Latest gifts"), gifts),
      el("div", { class: "grid" }, checklist(), levels)),
    el("section", { class: "card", style: "margin-top:.8rem" }, el("h2", {}, "Recent events"), events));
}

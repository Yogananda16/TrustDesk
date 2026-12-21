// Alumni and donors: a searchable list, and one person's profile with tabs.
import { STAFF_NAME, api, avatar, can, date, el, friendlyError, isRestricted, loading, money, notPermitted, num, LEVEL } from "/app/core.js";

const STATUS = { active: ["ok", "Active"], deceased: ["", "Deceased"], inactive: ["warn", "Inactive"], do_not_contact: ["bad", "Do not contact"] };
const plain = (s) => (s ? s[0].toUpperCase() + s.slice(1).replaceAll("_", " ") : "–");
const statusTag = (s) => { const [k, t] = STATUS[s] ?? ["", plain(s)]; return el("span", { class: `tag ${k}` }, t); };
const levelTag = (l) => el("span", { class: `tag ${l === "major" ? "blue" : l === "prospect" ? "" : "ok"}` }, LEVEL[l] ?? l);
// A closed field shows just the red cross; the column header spells out "Not permitted".
const cell = (v, show) => (isRestricted(v)
  ? el("td", { title: v.reason }, el("span", { class: "np" }, el("span", { class: "np-x", "aria-label": "Not permitted" }, "×")))
  : el("td", {}, show(v)));

export async function renderAlumni(page, portfolio) {
  const hasGiving = can("gift.read");
  const state = { q: "", class_year: "", giving_level: "", donor_status: "", sort: portfolio && hasGiving ? "lifetime_giving" : "name", order: portfolio && hasGiving ? "desc" : "asc", page: 1 };
  const title = portfolio ? "My portfolio" : "Alumni and donors";
  const sel = (key, label, options, off) => {
    const s = el("select", { "aria-label": label, disabled: off, title: off ? "Giving details aren't open to your role." : false },
      el("option", { value: "" }, label), ...options.map(([v, t]) => el("option", { value: v }, t)));
    s.addEventListener("change", () => { state[key] = s.value; state.page = 1; load(); });
    return s;
  };
  const search = el("input", { type: "search", placeholder: "Search by name", "aria-label": "Search by name" });
  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { state.q = search.value.trim(); state.page = 1; load(); }, 300); });
  const years = Array.from({ length: 76 }, (_, i) => [String(2025 - i), `Class of ${2025 - i}`]);
  const sortSel = sel("sort", "Sort by", [["name", "Name"], ["class_year", "Class year"], ...(hasGiving ? [["lifetime_giving", "Total giving"], ["last_gift", "Last gift"]] : [])]);
  sortSel.value = state.sort;
  sortSel.firstChild.textContent = "Sort by";
  const label = () => (state.order === "asc" ? "Ascending ↑" : "Descending ↓");
  const orderBtn = el("button", { type: "button", class: "ghost" });
  orderBtn.addEventListener("click", () => { state.order = state.order === "asc" ? "desc" : "asc"; orderBtn.textContent = label(); load(); });
  orderBtn.textContent = label();

  const results = el("div");
  page.replaceChildren(el("h1", {}, title),
    el("p", { class: "lead" }, portfolio ? "The donors and prospects you look after." : "Everyone on record that your role is allowed to see."),
    el("div", { class: "toolbar" }, search, sel("class_year", "Any class year", years),
      sel("giving_level", "Any giving level", Object.entries(LEVEL), !hasGiving), sel("donor_status", "Donors and prospects", [["donor", "Donors"], ["prospect", "Prospects"]], !hasGiving),
      sortSel, orderBtn), results);

  let ticket = 0;
  async function load() {
    const mine = ++ticket;
    results.replaceChildren(loading());
    const params = new URLSearchParams({ sort: state.sort, order: state.order, page: state.page, page_size: 25 });
    for (const k of ["q", "class_year", "giving_level", "donor_status"]) if (state[k]) params.set(k, state[k]);
    const r = await api(`/office/alumni?${params}`);
    if (mine !== ticket) return;
    if (!r.ok) { results.replaceChildren(el("div", { class: "banner error" }, friendlyError(r, "the alumni list"))); return; }
    const { items, total } = r.body;
    if (!items.length) { results.replaceChildren(el("div", { class: "card" }, el("p", {}, "No one matches those filters. Try a different name or clear a filter."))); return; }
    const head = ["Name", "Class", "Status", "Where", "Giving level", "Total giving", "Last gift"];
    const body = items.map((a) => {
      const flags = [];
      if (a.do_not_call === true) flags.push(el("span", { class: "tag bad" }, "Do not call"));
      if (a.do_not_email === true) flags.push(el("span", { class: "tag bad" }, "Do not email"));
      const row = el("tr", { class: "link", tabindex: "0" },
        el("td", {}, el("span", { class: "who-cell" }, avatar(a.name), el("span", {}, el("strong", {}, a.name), el("br"), el("small", { class: "muted" }, [a.job_title, a.employer].filter(Boolean).join(" at ") || "No career on file")))),
        el("td", {}, `${a.class_year}`, el("br"), el("small", { class: "muted" }, a.degree ?? "")),
        el("td", {}, statusTag(a.status), ...flags),
        cell(a.location, (v) => v ?? "–"),
        cell(a.giving_level, levelTag), cell(a.lifetime_cents, money), cell(a.last_gift_date, date));
      const open = () => { location.hash = `#/alumni/${a.id}`; };
      row.addEventListener("click", open);
      row.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
      return row;
    });
    const from = (state.page - 1) * 25 + 1;
    const prev = el("button", { type: "button", class: "ghost", disabled: state.page === 1 }, "Previous");
    const next = el("button", { type: "button", class: "ghost", disabled: from + items.length > total }, "Next");
    prev.addEventListener("click", () => { state.page--; load(); });
    next.addEventListener("click", () => { state.page++; load(); });
    results.replaceChildren(
      el("div", { class: "tablewrap" }, el("table", { class: "list" }, el("thead", {}, el("tr", {}, ...head.map((h, i) => {
        const closed = i >= 3 && isRestricted(items[0][["location", "giving_level", "lifetime_cents", "last_gift_date"][i - 3]]);
        return el("th", {}, h, closed ? el("small", { class: "np", style: "display:block;font-size:.7rem" }, "Not permitted") : null);
      }))), el("tbody", {}, ...body))),
      el("div", { class: "pager" }, el("span", { class: "muted" }, `Showing ${num(from)} to ${num(from + items.length - 1)} of ${num(total)}`), el("span", {}, prev, " ", next)));
  }
  load();
}

// ---------- One person ----------
function section(data, build) {
  return isRestricted(data) ? el("div", { class: "card" }, notPermitted(data.reason, { block: true })) : build(data);
}
const facts = (pairs) => el("dl", { class: "facts" }, ...pairs.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v ?? "–")]));
const table = (heads, rows, empty) => rows.length
  ? el("div", { class: "tablewrap" }, el("table", {}, el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))), el("tbody", {}, ...rows)))
  : el("p", { class: "muted" }, empty);

const ACTIONS = { "office.dashboard": "Opened the dashboard", "office.alumni_list": "Browsed the alumni list", "office.alumni_profile": "Opened a record" };

export async function renderProfile(page, id) {
  page.replaceChildren(el("a", { class: "crumb", href: "#/alumni" }, "← Back to the list"), loading());
  const r = await api(`/office/alumni/${id}`);
  const back = el("a", { class: "crumb", href: "#/alumni" }, "← Back to the list");
  if (!r.ok) { page.replaceChildren(back, el("div", { class: "banner error" }, r.status === 404 ? "We couldn't find this person, or they aren't someone your role can open." : friendlyError(r, "this record"))); return; }
  const p = r.body;
  const o = p.overview;
  const c = p.contact;
  const tags = [statusTag(o.status)];
  if (!isRestricted(c)) {
    if (c.do_not_call) tags.push(el("span", { class: "tag bad" }, "Do not call"));
    if (c.do_not_email) tags.push(el("span", { class: "tag bad" }, "Do not email"));
  }
  if (!isRestricted(p.giving)) tags.push(levelTag(p.giving.summary.giving_level));

  const tabs = {
    "Overview": () => el("div", { class: "grid g2" },
      el("section", { class: "card" }, el("h2", {}, "About"), facts([
        ["Full name", [o.first_name, o.preferred_name && `“${o.preferred_name}”`, o.last_name].filter(Boolean).join(" ")],
        ["Former last name", o.former_last_name], ["Class", `Class of ${o.class_year}`], ["School", o.school], ["Degree", o.degree],
        ["Looked after by", o.assigned_officer_id ? (STAFF_NAME[o.assigned_officer_id] ?? "A gift officer") : "Not assigned"],
        ["Record last updated", `${date(p.record.updated_on)} (${p.record.source})`]])),
      el("section", { class: "card" }, el("h2", {}, "What has happened"),
        p.activity.timeline.length ? el("ul", { class: "timeline" }, ...p.activity.timeline.map((t) => el("li", {}, t.kind === "gift" ? "A gift was made" : t.kind === "event" ? "Came to an event" : "Record updated", el("small", {}, `${date(t.date)} · ${t.detail}`)))) : el("p", { class: "muted" }, "Nothing yet."),
        el("h2", { style: "margin-top:1rem" }, "Who looked at this record"),
        isRestricted(p.activity.audit) ? notPermitted(p.activity.audit.reason, { block: true })
          : (p.activity.audit.length ? el("ul", { class: "timeline" }, ...p.activity.audit.map((a) => el("li", {}, `${STAFF_NAME[a.staff_id] ?? "A staff member"} ${a.outcome === "allowed" ? (ACTIONS[a.tool] ?? "looked something up").toLowerCase() : "was refused"}`, el("small", {}, date(a.at))))) : el("p", { class: "muted" }, "No one yet.")))),
    "Giving and pledges": () => section(p.giving, (g) => el("div", { class: "grid" },
      el("div", { class: "grid g4" },
        ...[["Total given", money(g.summary.lifetime_cents)], ["Number of gifts", num(g.summary.gift_count)], ["First gift", date(g.summary.first_gift_date)], ["Latest gift", date(g.summary.last_gift_date)]]
          .map(([l, v]) => el("div", { class: "tile" }, el("div", { class: "label" }, l), el("div", { class: "value" }, v)))),
      el("section", { class: "card" }, el("h2", {}, "Gifts"), table(["Date", "Amount", "Fund"], g.gifts.map((x) => el("tr", {}, el("td", {}, date(x.gift_date)), el("td", {}, money(x.amount_cents)), el("td", {}, x.fund ?? "–"))), "No gifts yet.")),
      el("section", { class: "card" }, el("h2", {}, "Pledges"), table(["Fund", "Promised", "Paid", "Still to pay", "Due by", "Status"], g.pledges.map((x) => el("tr", {}, el("td", {}, x.fund ?? "–"), el("td", {}, money(x.amount_cents)), el("td", {}, money(x.paid_cents)), el("td", {}, money(x.balance_cents)), el("td", {}, date(x.due_by)), el("td", {}, el("span", { class: "tag" }, x.status)))), "No pledges.")))),
    "Contact and preferences": () => section(c, (k) => el("div", { class: "grid g2" },
      el("section", { class: "card" }, el("h2", {}, "How to reach them"), facts([
        ["Email", k.email ?? (k.email_withheld ? "Withheld: do not email" : "–")],
        ["Phone", k.phone ?? (k.phone_withheld ? "Withheld: do not call" : "–")],
        ["Address", [k.address.address_line1, [k.address.city, k.address.state].filter(Boolean).join(", "), k.address.postal_code].filter(Boolean).join(", ") || "–"]])),
      el("section", { class: "card" }, el("h2", {}, "Their wishes"),
        el("p", {}, k.do_not_call ? el("span", { class: "tag bad" }, "Do not call") : el("span", { class: "tag ok" }, "May be called")),
        el("p", {}, k.do_not_email ? el("span", { class: "tag bad" }, "Do not email") : el("span", { class: "tag ok" }, "May be emailed"))))),
    "Career": () => el("section", { class: "card" }, el("h2", {}, "Work"), facts([["Employer", p.career.employer], ["Job title", p.career.job_title]])),
    "Engagement": () => section(p.engagement, (e) => el("section", { class: "card" }, el("h2", {}, "Events they came to"),
      table(["Event", "Type", "Date", "Where"], e.events.map((x) => el("tr", {}, el("td", {}, x.name), el("td", {}, x.event_type), el("td", {}, date(x.event_date)), el("td", {}, x.location))), "They haven't come to an event yet."))),
  };
  const tabBar = el("div", { class: "tabs", role: "tablist" });
  const body = el("div", {});
  const show = (name) => {
    for (const b of tabBar.children) b.setAttribute("aria-selected", String(b.textContent === name));
    body.replaceChildren(tabs[name]());
  };
  for (const name of Object.keys(tabs)) {
    const b = el("button", { type: "button", role: "tab", "aria-selected": "false" }, name);
    b.addEventListener("click", () => show(name));
    tabBar.append(b);
  }
  page.replaceChildren(back,
    el("div", { class: "head" }, avatar(o.name, "lg"), el("div", {}, el("h1", {}, o.name), el("p", { class: "muted", style: "margin:.1rem 0" }, `Class of ${o.class_year} · ${o.school}`), el("div", {}, ...tags))),
    tabBar, body);
  show("Overview");
}

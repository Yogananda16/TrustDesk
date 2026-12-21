import { api, el, renderBar, requireSession } from "/app/app.js";

requireSession();
renderBar("/app/alumni.html");

const message = document.getElementById("message");
const table = document.getElementById("results");
const body = table.querySelector("tbody");
const dollars = (cents) => (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });

const me = (await api("/auth/whoami")).body;
const canContact = me.permissions.includes("alumni.read_contact");
const canGifts = me.permissions.includes("gift.read");

const SCOPE = {
  all: "You may search every alumni record.",
  assigned_only: "You see only the alumni assigned to you; others do not appear at all.",
  none: "Your role sees no alumni rows.",
};
document.getElementById("scope").textContent = `${SCOPE[me.row_scope] ?? ""} ${
  canContact ? "" : "Contact details are masked for your role. "
}${canGifts ? "" : "Gifts are not available to your role."}`;

// A contact field the role may not read comes back empty; say so rather than leave a blank.
function contactCell(value) {
  if (!canContact) return el("span", { class: "tag masked", title: "Hidden for your role" }, "masked");
  return value ? document.createTextNode(value) : el("span", { class: "muted" }, "-");
}

async function showGifts(row, cell) {
  const [summary, gifts] = await Promise.all([
    api("/tools/giving_summary", { method: "POST", body: { alumni_id: row.id } }),
    api("/tools/list_gifts", { method: "POST", body: { alumni_id: row.id, limit: 5 } }),
  ]);
  if (!summary.ok || !gifts.ok) {
    cell.replaceChildren(el("span", { class: "tag bad" }, summary.body?.detail ?? "Not available"));
    return;
  }
  const s = summary.body.rows[0];
  const box = el("div", {}, el("strong", {}, `${s.gift_count} gift(s), ${dollars(s.total_cents)}`));
  for (const g of gifts.body.rows) {
    box.append(el("div", { class: "muted" }, `${g.gift_date} · ${dollars(g.amount_cents)} · ${g.fund}`));
  }
  cell.replaceChildren(box);
}

function render(rows) {
  body.replaceChildren();
  for (const row of rows) {
    const name = [row.preferred_name || row.first_name, row.last_name].join(" ");
    const giving = el("td");
    if (canGifts) {
      const button = el("button", { class: "secondary", type: "button" }, "Show gifts");
      button.addEventListener("click", () => showGifts(row, giving));
      giving.append(button);
    } else {
      giving.append(el("span", { class: "tag masked" }, "not permitted"));
    }
    const city = [row.city, row.state].filter(Boolean).join(", ");
    body.append(
      el("tr", {},
        el("td", {}, name), el("td", {}, String(row.class_year ?? "")), el("td", {}, row.school ?? ""),
        el("td", {}, contactCell(row.email)), el("td", {}, contactCell(row.phone)),
        el("td", {}, contactCell(city)), giving),
    );
  }
  table.hidden = rows.length === 0;
}

document.getElementById("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const args = { limit: 25 };
  const last = document.getElementById("last").value.trim();
  const first = document.getElementById("first").value.trim();
  const year = document.getElementById("year").value;
  if (last) args.last_name = last;
  if (first) args.first_name = first;
  if (year) args.class_year = Number(year);
  const result = await api("/tools/find_alumni", { method: "POST", body: args });
  if (!result.ok) {
    table.hidden = true;
    message.replaceChildren(el("div", { class: "notice error" }, String(result.body?.detail ?? result.status)));
    return;
  }
  const rows = result.body.rows;
  message.replaceChildren(el("p", { class: "muted" }, `${rows.length} record(s) shown (at most 25).`));
  render(rows);
});

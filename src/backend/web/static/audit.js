import { api, el, renderBar, requireSession } from "/app/app.js";

requireSession();
renderBar("/app/audit.html");

const message = document.getElementById("message");
const table = document.getElementById("log");
const body = table.querySelector("tbody");
const limit = document.getElementById("limit");

async function load() {
  const result = await api(`/audit?limit=${limit.value}`);
  body.replaceChildren();
  if (!result.ok) {
    table.hidden = true;
    // A 403 is the correct answer for most roles; say so plainly.
    const why = result.status === 403 ? "Your role may not read the audit log." : (result.body?.detail ?? "Request failed.");
    message.replaceChildren(el("div", { class: "notice error" }, `${result.status}: ${why}`));
    return;
  }
  message.replaceChildren(el("p", { class: "muted" }, `${result.body.count} entries, newest first.`));
  table.hidden = result.body.entries.length === 0;
  for (const e of result.body.entries) {
    const outcome = el("span", { class: `tag ${e.outcome === "allowed" ? "ok" : "bad"}` }, e.outcome);
    body.append(el("tr", {},
      el("td", {}, String(e.id)), el("td", {}, new Date(e.at).toLocaleString()),
      el("td", {}, String(e.staff_id ?? "")), el("td", {}, e.role ?? ""), el("td", {}, e.tool),
      el("td", {}, outcome), el("td", {}, e.row_count === null ? "" : String(e.row_count)),
      el("td", { class: "muted" }, e.detail ?? "")));
  }
}

document.getElementById("refresh").addEventListener("click", load);
limit.addEventListener("change", load);
await load();

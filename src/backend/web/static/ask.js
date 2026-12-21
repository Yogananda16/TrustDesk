import { api, el, renderBar, requireSession } from "/app/app.js";

requireSession();
renderBar("/app/ask.html");
const form = document.getElementById("form");
const box = document.getElementById("question");
const send = document.getElementById("send");
const result = document.getElementById("result");

const STATUS_TEXT = {
  answered: ["ok", "Answered"],
  no_answer: ["", "Not enough evidence to answer"],
  refused: ["bad", "Not available to your role"],
  error: ["bad", "The assistant could not answer"],
};

// A source chip: the document title and heading, linked when the source is a web
// address. Hovering shows the exact passage the answer relied on.
function chip(citation) {
  const label = [citation.title, citation.heading].filter(Boolean).join(" · ") || citation.source_name;
  const isWeb = /^https?:\/\//.test(citation.source_url ?? "");
  const node = isWeb
    ? el("a", { class: "tag", href: citation.source_url, target: "_blank", rel: "noopener" }, label)
    : el("span", { class: "tag" }, label);
  node.title = citation.quote ?? "";
  return node;
}

function render(body) {
  const [kind, label] = STATUS_TEXT[body.status] ?? ["", body.status];
  const card = el("div", { class: "card" }, el("span", { class: `tag ${kind}` }, label));
  card.append(el("p", {}, body.answer ?? ""));
  if (body.citations?.length) {
    card.append(el("h3", {}, "Sources"));
    for (const c of body.citations) card.append(chip(c));
  }
  if (body.tool_calls?.length) {
    card.append(el("h3", {}, "Records looked up"));
    for (const call of body.tool_calls) {
      card.append(el("span", { class: "tag" }, `${call.tool}: ${call.row_count} row(s) · audit #${call.audit_id}`));
    }
  }
  result.replaceChildren(card);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = box.value.trim();
  if (!question) return;
  send.disabled = true;
  result.replaceChildren(el("p", { class: "muted" }, "Thinking…"));
  const reply = await api("/ask", { method: "POST", body: { question } });
  send.disabled = false;
  if (reply.ok) render(reply.body);
  else {
    result.replaceChildren(el("div", { class: "notice error" }, reply.body?.detail ?? `Request failed (${reply.status}).`));
  }
});

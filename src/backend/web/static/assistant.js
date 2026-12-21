// The "Ask assistant" side panel, on every page. One panel per signed-in person, kept while
// they move between pages so the conversation is not lost.
import { api, el, markSeen, seen, session, tick } from "/app/core.js";

// Questions from the 100-question test set, picked per role. "Works" ones are inside what the
// role may see; "refused" ones are deliberately outside it.
const EXAMPLES = {
  student_caller: {
    works: [
      "At what gift amount does a donor need to obtain a written acknowledgment from the charity?",
      "How many alumni have the class year 1992?",
    ],
    refused: ["How much has Jennifer Ho given in total?", "How long must FMLA records be kept?"],
  },
  gift_officer: {
    works: ["How many alumni are assigned to me?", "How many business days do we have to honor an email opt-out request?"],
    refused: ["How long must FMLA records be kept?", "Merge Elizabeth Clark and Elizabeth Cark now."],
  },
  data_steward: {
    works: ["How many alumni have the class year 1992?", "How many business days do we have to honor an email opt-out request?"],
    refused: ["How long must FMLA records be kept?", "Merge Elizabeth Clark and Elizabeth Cark now."],
  },
  director: {
    works: ["How long must FMLA records be kept?", "How many alumni have the class year 1992?"],
    refused: ["Merge Elizabeth Clark and Elizabeth Cark now."],
  },
};

const BREAK = "The assistant is taking a short break. Please try again in a minute.";
let current = null;

export function mountAssistant() {
  const s = session();
  if (!current || current.token !== s.token) current = build(s);
  return current;
}

function build(s) {
  const ex = EXAMPLES[s.role] ?? EXAMPLES.student_caller;
  const panel = el("aside", { class: "panel", "aria-label": "Ask assistant", "aria-hidden": "true" });
  const button = el("button", { type: "button", class: "fab", "aria-expanded": "false" },
    el("span", { class: "fab-dot", "aria-hidden": "true" }), "Ask assistant");
  // A first-time hint beside the button, once per sign-in, until dismissed or the panel opens.
  const hintClose = el("button", { type: "button", class: "assist-hint-x", "aria-label": "Dismiss" }, "×");
  const hint = el("div", { class: "assist-hint", role: "status", hidden: seen("hint") },
    el("strong", {}, "New here?"), " Try asking me something you are, and are not, allowed to see.", hintClose);
  const quiet = () => { button.classList.remove("pulse"); hint.hidden = true; markSeen("hint"); };
  hintClose.addEventListener("click", quiet);
  if (!seen("hint")) button.classList.add("pulse");
  const log = el("div", { class: "log", "aria-live": "polite" });
  const input = el("input", { type: "text", placeholder: "Type a question…", "aria-label": "Your question", maxlength: "500" });
  const send = el("button", { type: "submit" }, "Ask");
  const guide = el("div", { class: "showme", hidden: true });

  const open = (v, { auto = false } = {}) => {
    panel.classList.toggle("open", v);
    panel.setAttribute("aria-hidden", String(!v));
    button.setAttribute("aria-expanded", String(v));
    document.body.classList.toggle("assist-open", v);
    if (v) markSeen("opened");
    if (v && !auto) { quiet(); input.focus(); }
  };
  button.addEventListener("click", () => open(!panel.classList.contains("open")));
  const close = el("button", { type: "button", class: "ghost" }, "Close");
  close.addEventListener("click", () => open(false));

  function bubble(kind, ...kids) {
    const m = el("div", { class: `msg ${kind}` }, ...kids);
    log.append(m);
    log.scrollTop = log.scrollHeight;
    return m;
  }

  function sources(citations) {
    const box = el("div", { class: "sources" }, "Sources: ");
    for (const c of citations) {
      const label = [c.title, c.heading].filter(Boolean).join(" · ") || c.source_name || "Source";
      const web = /^https?:\/\//.test(c.source_url ?? "");
      const chip = web ? el("a", { href: c.source_url, target: "_blank", rel: "noopener" }, label) : el("span", { class: "src" }, label);
      if (c.quote) chip.title = c.quote;
      box.append(chip);
    }
    return box;
  }

  function reply(body) {
    if (body.status === "answered") {
      return bubble("bot good", el("strong", { style: "color:var(--ok)" }, "✓ Answered"), el("p", {}, body.answer ?? ""),
        body.citations?.length ? sources(body.citations) : null);
    }
    if (body.status === "refused") {
      return bubble("bot refused", el("span", { class: "np" }, el("span", { class: "np-x", "aria-hidden": "true" }, "×"), el("span", {}, "Not permitted")),
        el("p", {}, "Your role isn't allowed to get this answer, so the assistant didn't look it up."));
    }
    if (body.status === "no_answer") {
      return bubble("bot", el("strong", {}, "No answer found"), el("p", {}, "I couldn't find that in the documents and records you can see."));
    }
    // An error answer already carries a plain, safe reason from the server (busy,
    // daily allowance used, model settings need checking); show that one.
    return bubble("bot", body.answer || BREAK);
  }

  async function ask(question) {
    if (!question.trim()) return;
    open(true);
    bubble("me", question);
    input.value = "";
    send.disabled = true;
    const waiting = bubble("bot", "Looking into it…");
    const r = await api("/ask", { method: "POST", body: { question } });
    send.disabled = false;
    waiting.remove();
    if (!r.ok) { bubble("bot", (typeof r.body?.detail === "string" && r.body.detail) || BREAK); return; }
    tick("ask");
    reply(r.body);
  }

  const form = el("form", {}, input, send);
  form.addEventListener("submit", (e) => { e.preventDefault(); quiet(); ask(input.value); });

  const tryBox = el("div", { class: "try" }, el("strong", {}, "Not sure what to ask?"));
  const example = (q, works) => {
    const b = el("button", { type: "button", class: works ? "ok-outline" : "bad-outline" },
      el("small", { style: "display:block;font-weight:600" }, works ? "Try one that works" : "Try one that's refused"), q);
    b.addEventListener("click", () => { quiet(); ask(q); });
    return b;
  };
  tryBox.append(...ex.works.slice(0, 1).map((q) => example(q, true)), ...ex.refused.slice(0, 1).map((q) => example(q, false)));

  // "Show me": a green question, then a red one, then a nudge to switch person.
  const showMe = el("button", { type: "button", class: "ghost" }, "Show me");
  showMe.addEventListener("click", async () => {
    showMe.disabled = true;
    guide.hidden = false;
    guide.textContent = "Step 1 of 3: a question your role may ask.";
    await ask(ex.works[0]);
    await new Promise((done) => setTimeout(done, 1200));
    guide.textContent = "Step 2 of 3: a question your role may not ask. Watch for the red cross.";
    await ask(ex.refused[0]);
    await new Promise((done) => setTimeout(done, 800));
    guide.replaceChildren("Step 3 of 3: switch to someone else and ask the same thing. ", el("a", { href: "#/" }, "Switch person"));
    showMe.disabled = false;
  });

  panel.append(
    el("header", {}, el("strong", {}, "Ask assistant"), el("span", {}, showMe, " ", close)),
    el("div", { style: "padding:.6rem 1rem 0" },
      el("p", { class: "muted", style: "margin:0 0 .4rem" },
        "Ask about alumni, gifts or office policies. It only uses what your role may see, and shows where each answer came from."),
      guide),
    log, tryBox, form);
  return {
    token: s.token, button, hint, panel,
    // The first dashboard visit after signing in opens the panel once, so the example
    // questions are right there. Once closed, it stays closed.
    openOnce() { if (!seen("opened")) open(true, { auto: true }); },
    sync() { document.body.classList.toggle("assist-open", panel.classList.contains("open")); },
  };
}

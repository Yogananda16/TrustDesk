// The page before sign-in. It has to explain the product on one screen without scrolling.
import { PEOPLE, api, avatar, contactBlock, el, saveSession, session, tick } from "/app/core.js";

export function renderLanding(root) {
  const notice = el("div");
  const chips = el("div", { class: "chips" });
  const signedIn = session();

  // On the public site a visitor types the access code they were given. It is kept for
  // this tab only, so switching person later needs no retyping.
  const CODE_KEY = "trustdesk.code";
  const savedCode = () => sessionStorage.getItem(CODE_KEY);
  const say = (text) => notice.replaceChildren(el("div", { class: "banner error" }, text));
  const serverText = (r, fallback) => (typeof r.body?.detail === "string" && r.body.detail) || fallback;

  async function signIn(person, permissions) {
    const body = { staff_id: person.staff_id };
    if (savedCode()) body.access_code = savedCode();
    const result = await api("/auth/dev-login", { method: "POST", body });
    if (!result.ok) { say(serverText(result, "We couldn't sign you in just now. Please try again.")); return; }
    if (signedIn) tick("switch");
    saveSession({ token: result.body.token, staff_id: person.staff_id, role: result.body.role, name: person.name, title: person.title, permissions });
    location.hash = "#/dashboard";
  }

  function showPeople(people) {
    notice.replaceChildren();
    const perms = Object.fromEntries(people.map((p) => [p.staff_id, p.permissions]));
    chips.replaceChildren();
    for (const person of PEOPLE) {
      const chip = el("button", { type: "button", class: "chip" }, avatar(person.name),
        el("span", {}, el("strong", {}, person.name), el("small", {}, person.title), el("small", { class: "what" }, person.line)));
      chip.addEventListener("click", () => signIn(person, perms[person.staff_id] ?? []));
      chips.append(chip);
    }
  }

  async function unlock(code) {
    const r = await api("/auth/demo-unlock", { method: "POST", body: { access_code: code } });
    if (!r.ok) { sessionStorage.removeItem(CODE_KEY); return r; }
    sessionStorage.setItem(CODE_KEY, code);
    showPeople(r.body.people);
    return r;
  }

  function askForCode() {
    const input = el("input", { type: "password", id: "access-code", autocomplete: "off", required: true, placeholder: "Access code" });
    const form = el("form", { class: "code-form" },
      el("label", { for: "access-code" }, "Enter the access code you were given to open the demo."),
      el("div", { class: "code-row" }, input, el("button", { type: "submit", }, "Continue")));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const r = await unlock(input.value.trim());
      if (!r.ok) say(r.status === 0 ? "We couldn't reach the service. Please try again." : serverText(r, "That code didn't work. Please check it and try again."));
    });
    chips.replaceChildren(form);
    input.focus();
  }

  (async () => {
    const mode = (await api("/auth/sign-in")).body?.mode;
    if (mode === "picker") {
      const roles = await api("/auth/dev-roles");
      if (roles.ok) { showPeople(roles.body.people); return; }
    } else if (mode === "code") {
      if (savedCode() && (await unlock(savedCode())).ok) return;
      askForCode();
      return;
    }
    say("Sign-in is switched off on this site, so the demo people can't be opened right now.");
  })();

  root.replaceChildren(el("div", { class: "landing" },
    el("header", {}, el("span", { class: "logo" }, "TrustDesk"), el("span", { class: "muted" }, "for an alumni and advancement office")),
    el("div", { class: "center" },
      el("div", {}, el("h1", {}, "A safe assistant for alumni and donor data"),
        el("p", { class: "sub" }, "Everyone in the office sees what their job needs, nothing more, and can ask questions in plain English.")),
      el("div", { class: "trio" },
        el("section", { class: "box" }, el("h2", {}, "What it is"),
          el("p", {}, "An office tool for alumni and donor records. Staff look people up, check giving, review duplicate records and ask an assistant questions. What each person can open depends on their role.")),
        el("section", { class: "box" }, el("h2", {}, "How it works"),
          el("p", {}, "You sign in as a person. The tool shows only what that role may see, and marks the rest with a red cross. The assistant answers with its sources, and it will say no when a question is off limits.")),
        el("section", { class: "box" }, el("h2", {}, "Why I built it"),
          el("ul", {},
            el("li", {}, "A real department need, turned into a safe workflow"),
            el("li", {}, "Tested on 100 sample questions"),
            el("li", {}, "Every lookup is logged"),
            el("li", {}, "A second person approves duplicate merges")))),
      el("section", { class: "pick" },
        el("h2", {}, "Try it as one of four people"),
        el("p", {}, signedIn ? `You are signed in as ${signedIn.name}. Pick someone else to compare what they see.` : "Pick a person to open the office as them. You can switch at any time."),
        notice, chips)),
    el("footer", {}, el("div", {}, el("p", { class: "built-with" }, "Built with Python, Postgres, Docker and an AI model. Demo with made-up data."), contactBlock()))));
}

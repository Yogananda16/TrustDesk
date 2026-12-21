// The page before sign-in. It has to explain the product on one screen without scrolling.
import { PEOPLE, api, avatar, contactBlock, el, saveSession, session, tick } from "/app/core.js";

export function renderLanding(root) {
  const notice = el("div");
  const chips = el("div", { class: "chips" });
  const signedIn = session();

  async function signIn(person, permissions) {
    const result = await api("/auth/dev-login", { method: "POST", body: { staff_id: person.staff_id } });
    if (!result.ok) {
      notice.replaceChildren(el("div", { class: "banner error" }, "We couldn't sign you in just now. Please try again."));
      return;
    }
    if (signedIn) tick("switch");
    saveSession({ token: result.body.token, staff_id: person.staff_id, role: result.body.role, name: person.name, title: person.title, permissions });
    location.hash = "#/dashboard";
  }

  (async () => {
    const roles = await api("/auth/dev-roles");
    if (!roles.ok) {
      notice.replaceChildren(el("div", { class: "banner error" }, "Sign-in is switched off on this site, so the demo people can't be opened right now."));
      return;
    }
    const perms = Object.fromEntries(roles.body.people.map((p) => [p.staff_id, p.permissions]));
    for (const person of PEOPLE) {
      const chip = el("button", { type: "button", class: "chip" }, avatar(person.name),
        el("span", {}, el("strong", {}, person.name), el("small", {}, person.title), el("small", { class: "what" }, person.line)));
      chip.addEventListener("click", () => signIn(person, perms[person.staff_id] ?? []));
      chips.append(chip);
    }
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

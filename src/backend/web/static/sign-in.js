import { api, el, renderBar, saveSession, session } from "/app/app.js";

renderBar("/app/");
const notice = document.getElementById("notice");
const list = document.getElementById("people");

function show(text, error) {
  notice.replaceChildren(el("div", { class: `notice${error ? " error" : ""}` }, text));
}

async function signIn(person) {
  const result = await api("/auth/dev-login", { method: "POST", body: { staff_id: person.staff_id } });
  if (!result.ok) { show(result.body?.detail ?? "Sign-in failed.", true); return; }
  saveSession({ token: result.body.token, staff_id: person.staff_id, role: person.role, label: person.label });
  location.href = window.TRUSTDESK_PAGES[0] ?? "/app/";
}

const roles = await api("/auth/dev-roles");
if (!roles.ok) {
  show("The role picker is only available when the server runs locally (TRUSTDESK_ENVIRONMENT=local).", true);
} else {
  if (session()) show("You are signed in. Pick another person to switch.");
  for (const person of roles.body.people) {
    const card = el("div", { class: "card" }, el("h3", {}, person.label));
    card.append(el("p", { class: "muted" }, `Alumni rows: ${person.row_scope}`));
    for (const permission of person.permissions) card.append(el("span", { class: "tag" }, permission));
    const button = el("button", { type: "button" }, "Sign in as this person");
    button.addEventListener("click", () => signIn(person));
    card.append(el("p", {}, button));
    list.append(card);
  }
}

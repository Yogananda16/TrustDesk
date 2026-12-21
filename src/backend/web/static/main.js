// Entry point: shows the landing page or, once someone is signed in, the shell with the page
// that the address (#/dashboard, #/alumni, ...) names.
import { session } from "/app/core.js";
import { renderLanding } from "/app/landing.js";
import { renderShell } from "/app/shell.js";

function route() {
  const root = document.getElementById("root");
  const hash = location.hash.replace(/^#/, "") || "/";
  if (hash === "/" || !session()) {
    if (!session() && hash !== "/") location.hash = "#/";
    renderLanding(root);
  } else {
    renderShell(root, hash);
  }
}
window.addEventListener("hashchange", route);
route();

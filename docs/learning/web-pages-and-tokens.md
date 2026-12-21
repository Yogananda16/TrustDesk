# Web pages that hold no secrets

**What it is.** The pages in `src/backend/web/static/` are ordinary files. A page keeps a signed token in the browser tab and sends it with each request.

**Why here.** The server already decides who may see what (roles, row-level security, audit). A page that tried to decide too would be a second rulebook that could drift from the first.

**How it works.** Sign-in stores a token in `sessionStorage`. `app.js` adds it as a bearer header. A masked field comes back from the server as empty, and the page labels it "masked" instead of leaving a blank.

**A surprise.** Hiding a button is not security. A page can show a "Reject" button to every role, and the server still answers 403 to a role that may not use it, which is exactly what the page should display.

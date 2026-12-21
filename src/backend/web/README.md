# src/backend/web/

The office front end, as plain files in `static/`, served at `/app/` by the
backend (decisions 0021, 0026). No build step.

- `index.html` loads `main.js`, which shows the landing page or, once signed
  in, the shell (`shell.js`) with the page named by the address: `#/dashboard`,
  `#/alumni`, `#/alumni/<n>`, `#/portfolio`, `#/duplicates`, `#/audit`.
- `core.js`: session, API calls, the red-cross "Not permitted" marker, money and
  date formatting, the four demo people.
- One module per page; `assistant.js` is the Ask panel on every page.

Text from the server is always set with `textContent`, never as HTML (a test
checks). Open `http://localhost:8000/app/` with the server running locally.

# Working with an AI coding tool: cost and context

Notes on what actually drives the cost and slowness of building this way, from
building TrustDesk itself.

- **History length matters more than output length.** Almost every token spent
  in a long conversation is the model re-reading everything said so far, not
  writing new text. A short, focused exchange is far cheaper than a long one
  that wanders.
- **One long thread per phase, not one long thread for the whole project.**
  Starting a fresh thread for each build phase keeps that history short. A
  thread that carries ten merged PRs of back-and-forth is re-reading all ten
  every time, even on an unrelated eleventh.
- **Match the model to the task.** Routine work (docs, config, data
  generation, simple tests) does not need the strongest model. Security rules,
  the agent itself, and evaluations do. Picking the lighter model for the
  lighter task is most of the saving; effort level is a smaller second lever.
- **Paste the error line, not the error page.** A full stack trace, a whole
  settings screenshot, or a complete log file costs far more to read than the
  one line that actually says what broke, and usually buries it.
- **Turn on repository settings (like Actions) before they are needed.** A
  setting that should have been on from the start, discovered mid-task, turns
  into a troubleshooting loop that costs more than checking it up front would
  have.
- **Put decisions in the repository, not only in chat.** `docs/decisions/`
  exists so a new thread can read four files and know what was decided and
  why, instead of re-reading a long chat history to reconstruct it.

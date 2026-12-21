# 0015: The Ask agent as a short, fixed LangGraph graph

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 4

## The problem

Staff ask two kinds of question: about policy ("how long do we keep FMLA records?") and about records ("what has this donor given?"). The first is answered by retrieval (decision 0014), the second by the read-only tools (decision 0011). Something has to decide which, pick a tool and its arguments, and write the reply, without becoming a new way around the access rules those two layers already enforce.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Shape | A fixed graph: `route` → documents, data, or decline. Data is `choose_tool` → `run_tool` → `write_answer` | Every path is short and can be listed and tested. A reviewer can read the whole flow in one diagram. | A free tool-calling loop where the model keeps calling tools until it decides it is done. |
| Tool calls per question | One | Bounded cost and a bounded number of database reads. Questions that need two lookups ("this donor's gifts", by name) wait until the evals can show whether a loop helps. | Up to N calls. |
| Framework | LangGraph, for the graph only. Model calls still go through our gateway, tools through `call_tool` | The graph gives named steps, explicit edges, and state that tests can inspect. Keeping the gateway keeps retries, the spend cap and the fake model. | LangChain model and tool wrappers, which would bypass the gateway and the audit log. |
| What the tool picker sees | Only the tools the caller's role may call | The model cannot ask for what it was never told exists. | Showing every tool and relying on the refusal. |
| Path into the database | Only `call_tool`, even for a tool name the model invents | One place checks permission, validates arguments, applies row-level security, and audits. A made-up name is refused there and leaves an audit entry. | Checking the name in the agent and skipping the call, which would skip the audit too. |
| Model output | Parsed as JSON and checked. An unknown route, an unreadable reply, or no fitting tool all end in a fixed decline | When the model is unsure or wrong, the safe outcome is "I can't help", not a guess. | Retrying the model until it gives valid JSON. |
| Data answers | Must cite the tool result (`[T1]`), the same rule as document citations. No rows means a fixed reply and no model call | No citation, no answer. With nothing to say, a model call can only invent something, and it costs money. | Trusting the reply. |
| Refusal wording | Fixed replies. A forbidden tool and an unknown tool get the same "isn't available to your role"; the tool layer's reason is logged, not shown | The reply cannot be used to probe which tools or records exist. | Passing the error text through. |
| Failures | Model outage and the spend cap end in a fixed reply with a reason code | The caller gets an answer every time; the logs get the reason. | Letting the exception reach the caller. |

## What I checked

- 18 unit tests on the graph with the fake model and stand-in tools: each route, each refusal, the picker seeing only allowed tools, missing citations, no rows, outage, spend cap.
- 5 security tests with the real tools on Postgres: a model that asks for gifts as a student caller, for another officer's donor, and for a tool it was never shown. Each checks the reply *and* what the model was shown, because a leak into the prompt is still a leak.

## What this costs

- **Three model calls for a data question** (route, pick, write), against one for a single combined prompt. It is slower and costs more, and buys a check between each step. The evals in Phase 6 will measure whether the router can be merged into the picker.
- **One lookup per question** means "what has Jane Ng given?" cannot be answered yet: it needs `find_alumni` then `giving_summary`. The agent says it cannot help rather than guessing an id.
- The fake model only exercises the plumbing. Whether a real model routes and picks well is unmeasured until Phase 6.

## Risks

- **Prompt injection through a question or a row.** Questions and rows are labelled as data in each prompt, and the worst a manipulated step can do is call another tool the caller was already allowed to call. That limit, not the prompt wording, is the real control.
- **A wrong but permitted lookup.** The model can pick the wrong person or year and cite a real result for it. The citation makes this checkable; it does not prevent it.

# Limitations

What TrustDesk does not do yet, or does not prove. The README lists the short version.

## What the project is

- It shows an approach on **synthetic data**. It has not been tried on real advancement data.
- The access rules are tested hard, but this is a demonstration, not a reviewed production system.

## The Ask assistant

- **One tool call per question.** "Find a donor, then show their gifts" is not possible yet ([decision 0015](decisions/0015-ask-agent-graph.md)).
- **Model behaviour is not measured.** Choosing the right tool and wording the answer with a real model have no scores yet. Retrieval and the abstain rule are scored ([rag.md](rag.md)).
- **Prompt injection has one layer of defence** and no adversarial tests.
- **"I don't know" thresholds were tuned on the same golden set.** There is no held-out set of questions yet.
- Gateway model prices are estimates.

## Duplicate cleanup

- The matcher is scored on data from my own generator, whose duplicates are simpler than real ones. Weights are hand-set ([decision 0018](decisions/0018-rule-based-duplicate-matcher.md)).
- A proposal whose record changed must be rejected, and the one-per-pair rule then blocks proposing it again ([decision 0019](decisions/0019-duplicate-proposals-table.md)).
- The director cannot see the duplicate queue, because there is no read-only permission for proposals yet ([decision 0022](decisions/0022-director-role.md)).

## Running it

- Rate limits and the daily model cap live in memory and reset when the server restarts ([decision 0028](decisions/0028-demo-access-code-and-limits.md)).
- The demo is one server with no backups and no autoscaling.
- The browser pages were checked by hand. There are no automated browser tests.
- The xAI provider uses an endpoint its vendor has marked deprecated ([decision 0023](decisions/0023-xai-grok-provider.md)).

## Planned next

Automated evals and a CI quality gate, tracing of Ask calls, and a held-out question set. Current state: [STATUS.md](STATUS.md).

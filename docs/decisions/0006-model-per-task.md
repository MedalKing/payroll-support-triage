# 0006: A Claude model per task

- **Status:** Accepted
- **Date:** 2026-12-05
- **Issue:** #1
- **Supersedes:** the hosted model choice in [0005](0005-claude-as-hosted-model.md).
  The rest of 0005 (Claude as the hosted provider, one Anthropic SDK client, Ollama for local
  runs and embeddings) still applies.

## Decision

Each hosted use gets the cheapest Claude model that does the job well. Opus is not used.

| Use | Model | Why |
| --- | --- | --- |
| Ticket generation (#16) | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | It runs once, and the Finnish tickets must read naturally. |
| Triage systems: single-call RAG and the agent, final held-out run | Claude Haiku 5.5 (`claude-haiku-5-5`) | Triage is high-volume support work, where a cheap model is the realistic choice. |
| LLM judge (#33) | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | It is a different model from the systems it grades, so it can't favour its own output. It is also the stronger model of the two. |

## Rough cost

| Use | Estimate |
| --- | --- |
| About 400 tickets, about 1k input and 0.5k output tokens each, on Sonnet | about $3 |
| One held-out agent run, about 200 cases at about 20k input and 2k output tokens each, on Haiku | under $1 |
| Judging one run on Sonnet | about $3 |

The total is about $10 of the €25 cap. The remainder pays for an optional comparison row: the
same triage system run on Sonnet. That row shows whether the bigger model is worth its price.
These are estimates; the client's ledger records real spend from the first run on.

## Consequences

- Config pins one model ID per use (`generate`, `triage`, `judge`). Every results table names
  them.
- Claude Haiku 5.5 and Claude Sonnet 5.5 both think by default. The client sets effort
  explicitly per use (Haiku defaults to `medium`, Sonnet to `high`).
- Neither model accepts a forced `tool_choice`. The agent uses `auto` with strict tool schemas.
- Claude Haiku 5.5 has no server-side refusal fallback, so the client handles a refusal itself:
  it records the case as abstained.

# 0005: Claude as the hosted model

- **Status:** Accepted
- **Date:** 2026-12-05
- **Issue:** #1
- **Supersedes:** the provider choice and the client protocol in [0001](0001-model-provider-and-budget.md).
  0001's split between local and hosted models, and its budget, still apply.

## Decision

| Use | Model | Served by |
| --- | --- | --- |
| Day-to-day dev runs, smoke evals | Local chat model (`qwen3:32b`) | Ollama |
| Ticket generation, LLM judge, final held-out run | Claude Opus 5.5 (`claude-opus-5-5`) | Anthropic API |
| Embeddings, dev and final runs | Local embedding model (`nomic-embed-text`) | Ollama |

- **One client protocol: the Anthropic Messages API, through the official `anthropic` Python
  SDK.** Ollama serves the same API at `/v1/messages`, so moving between local and hosted means
  changing `base_url`, `model` and the credential in config, not code. This replaces the
  OpenAI-compatible protocol in 0001.
- **Embeddings go to Ollama's own embed API.** The Anthropic API has no embeddings endpoint.
  The embedding model is the same for dev and final runs, so the index never changes between
  them.
- **The Ollama address comes from config.** The default is `http://localhost:11434`. No machine
  names in the repo.
- **Credentials are never in the repo.** Hosted runs read `ANTHROPIC_API_KEY`, or a profile from
  `ant auth login`.
- **Exact model IDs are pinned in config.** Every results table names the model, the effort
  setting and the run date.

## Notes for the client (#15)

- Claude Opus 5.5 always thinks. Its depth is set with `output_config.effort`, which defaults to
  `medium`. The client sets effort explicitly per use, so results are reproducible.
- Forced `tool_choice` (`any` or a named tool) is rejected by Claude Opus 5.5. The agent uses
  `auto` with strict tool schemas, and structured outputs where JSON is all we need.
- A hosted call can end with `stop_reason: "refusal"`. The client handles it, and uses
  server-side fallbacks by default.
- Local and hosted responses are cached on disk by the same prompt hash. The budget ledger
  counts hosted calls only.

## Budget

Unchanged from 0001: a hard cap of €25 for all hosted spend, enforced by the client's ledger,
plus a matching spend limit in the Anthropic Console.

At $4 / $20 per million input / output tokens, ticket generation and judging fit the cap if
outputs stay short. The client's per-run cap stops a run before it overspends. If the cap gets
tight, using a cheaper Claude model for ticket generation or judging is a new decision record,
not a config tweak.

## Consequences

- `anthropic` becomes a dependency. The OpenAI SDK is never added.
- The smoke test runs one call against each config: local (Ollama) and hosted (Claude).
- The same model writes tickets and judges answers. The judge's agreement with hand ratings
  (#34) shows whether it favours its own output.

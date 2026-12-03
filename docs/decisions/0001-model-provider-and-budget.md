# 0001: Model provider and API budget

- **Status:** Accepted
- **Date:** 2026-11-24
- **Issue:** #1

## Context

Ticket generation, embeddings, the RAG system, the agent and the LLM judge all need a model.
Results must be reproducible and cheap. The code has to stay provider-agnostic.

## Decision

**Option D: local models for development, one hosted model for the numbers that count.**

| Use | Model | Why |
| --- | --- | --- |
| Day-to-day dev runs, smoke evals | Local model via Ollama | Free, offline, fast iteration |
| Ticket generation, LLM judge, final held-out run | One hosted model (OpenAI) | Strong tool calling and judging |
| Embeddings | Local embedding model via Ollama, for dev and final runs | Free, and the index stays the same across runs |

- Everything goes through one thin client that speaks the **OpenAI-compatible chat API**.
  Ollama serves the same API, so moving between local and hosted means changing
  `base_url`, `model` and the key in config, not changing code. Any other OpenAI-compatible
  provider (including Azure-hosted models) can be used the same way.
- Exact model names and versions are pinned in config when the LLM client is built. Every
  results table names the exact model and the date of the run.

## Budget

- **Hard cap: €25 total** for the whole project's hosted API spend.
- The LLM client enforces it: it tracks estimated spend per run in a local ledger and refuses
  to make a hosted call that would exceed the cap. Any eval run also takes a per-run cap.
- Set a matching hard spend limit in the provider's dashboard, as a second fence.

## Consequences

- Two configs (local and hosted) must keep working. The thin client and a smoke test for each
  keep that cheap.
- Final numbers depend on one hosted model. Ablations and the local-vs-hosted comparison are
  stretch items.

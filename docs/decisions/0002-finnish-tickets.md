# 0002: Finnish tickets in scope

- **Status:** Accepted
- **Date:** 2026-11-24
- **Issue:** #2

## Decision

**Yes.** About one third of the eval tickets are in Finnish (`language: fi`), the rest in
English (`language: en`).

- Finnish and English tickets come from the same generation script, so the extra cost is mostly
  spot-checking.
- Results are reported overall and by language.
- Knowledge base, runbooks, code and docs stay in English.

## Cut rule

Finnish tickets are 4th in the cut order. If week 2 slips, drop them first: regenerate as
English only, before touching the held-out eval or the baselines.

## Consequences

- The `Case` schema carries a `language` field.
- Hand-written hard cases may be in either language.

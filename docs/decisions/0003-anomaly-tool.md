# 0003: Stretch anomaly tool

- **Status:** Accepted on 2026-12-13
- **Date:** 2026-11-24
- **Issue:** #3

## Context

A `check_run_anomalies(run_id)` tool (robust z-scores on pay components) would show a
classical-ML tool inside an LLM agent. It costs about two sessions in week 6 and is 2nd in
the cut order.

## Decision

**Don't decide now.** Decide at the week 4 garden walk. The default is **later**: a separate
follow-up project.

Build it in week 6 only if both are true at that garden walk:

1. The MVP (agent and demo) shipped on time.
2. Week 5 (evaluation depth) looks on track.

## Follow-up

At the week 4 garden walk, add a line to this record with the outcome. Then either schedule
the two anomaly-tool issues or close them as "not planned", and close #3.

## Outcome on 2026-12-13


Include the tool in this release as requested at the MVP checkpoint. Keep it
opt-in via `POST /triage?system=agent&anomalies=true`. The normal agent retains
its three tools. A flag is evidence for manual review and does not establish a
catalogued diagnosis. Test injected examples separately from frozen eval-v1.
See [the measurements](../eval.md) and [tool traces](../../results/anomalies.json).

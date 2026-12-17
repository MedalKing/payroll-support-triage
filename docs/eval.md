# Evaluation set (`eval-v1`)

`data/eval/v1/` holds the frozen, versioned dev/test evaluation split built from all 159 cases
in `data/cases/` (`v1.jsonl`, `hard.jsonl`, and `unknown.jsonl`) with seed `42`.

## Guardrails

- **Held-out test fence:** `payroll_triage.eval_data.load_eval_split("test")` raises
  `TestSplitAccessError` unless `final=True` (CLI `--final`) is passed explicitly. Day-to-day
  prompting, retrieval tuning, and debugging run on `dev` only.
- **Frozen test hash:** `data/eval/v1/MANIFEST` records the SHA-256 hash of both splits, and
  `tests/test_eval_data.py` pins the `test.jsonl` hash directly. Any modification to `test.jsonl`
  (even if `MANIFEST` is also edited) fails CI.
- **No silent regeneration:** `python -m payroll_triage.eval_data build` refuses to overwrite
  existing files unless `--force` is passed.

## Split statistics (`eval-v1`)

| Metric | `dev` | `test` (held-out) | Total |
| --- | ---: | ---: | ---: |
| **Total cases** | **104** (65.4%) | **55** (34.6%) | **159** |
| Generated (`v1.jsonl`) | 80 | 40 | 120 |
| Hand-crafted hard (`hard.jsonl`) | 8 | 7 | 15 |
| Hand-crafted unknown (`unknown.jsonl`) | 16 | 8 | 24 |
| **English (`en`)** | 69 (66.3%) | 37 (67.3%) | 106 (66.7%) |
| **Finnish (`fi`)** | 35 (33.7%) | 18 (32.7%) | 53 (33.3%) |
| **Clear (`clear`)** | 60 (57.7%) | 29 (52.7%) | 89 (56.0%) |
| **Vague (`vague`)** | 44 (42.3%) | 26 (47.3%) | 70 (44.0%) |
| **Unknown share (`unknown=True`)** | **16 (15.4%)** | **8 (14.5%)** | **24 (15.1%)** |
| Distinct catalogued causes covered | 40 / 40 | 40 / 40 | 40 / 40 |

## Stratification design

- **Generated tickets (120 = 40 causes × 3):** every cause contributes 2 tickets to `dev` and 1
  to `test`, keeping ~1/3 Finnish and ~50/50 `clear`/`vague` in both splits.
- **Hard cases (15):** 8 in `dev` and 7 in `test`, stratified across `misleading_module`,
  `multi_cause`, and `red_herring` and balanced by language.
- **Unknown cases (24):** 16 in `dev` and 8 in `test` (~15% unknown share in both splits),
  stratified by language, category (`out_of_scope`, `uncatalogued`, `insufficient_info`), and
  presence of non-catalogued `WARN`/`ERROR` log lines.

## Frozen hashes

- `dev.jsonl`: `80f060e0285483a3a29f296fe0b04742896666d0174952ea49e6b796cb8d5377`
- `test.jsonl`: `aac53ca96cbf1e98323a3eccf9681a19a8ced0250a2a85721ccdfc81b110846b`

## Development measurements · 2026-12-13

[Full results](../results/dev.md) use the 104 dev tickets. The [held-out report](../results/final-eval-v1.md) covers the other 55 cases. Triage used `claude-haiku-5-5` and grading used `claude-sonnet-5-5`
with [triage v1](../prompts/triage.v1.md) and [judge v1](../prompts/judge.v1.md).
The judge batches up to ten cases at a time. Grading cost $0.181614 for RAG
and $0.181794 for the agent, separate from the inference column.

- **Top-1 / top-3** count hits on any labelled cause among 88 known tickets.
  A miss includes abstaining on a known case. Multi-cause tickets can receive
  credit after finding only one cause. Separate labels never enter the prompt.
- **Precision / recall** measure abstention on the 16 unknown tickets. A failed
  schema or citation check after one repair counts as a failure, never a successful
  abstention. The API returns a human-review fallback in that situation.
- **Retrieval** averages the fraction of true causes covered in the first five
  distinct runbooks per known case. BM25 and rank fusion with local
  `nomic-embed-text` tied at 1.000, so BM25 ships. To compare again, pull that
  model into Ollama and run `uv run python -m payroll_triage.benchmark`.
  Drain3 0.9.11 templating also left BM25 recall at 1.000, so it was removed.
- **Grounded** is the share of returned steps supported in full by their cited
  passage according to the judge. A valid citation alone is insufficient.
  RAG scored 58/88 and the agent 40/86. [Human agreement](#human-agreement)
  was weak. Both models belong to one family and share potential biases.
- **USD** counts incremental inference spend. Median and nearest-rank p95 are
  milliseconds per ticket with eight concurrent hosted requests allowed.
  Cached counts are chat cache hits. A replay measures local processing time.
- **Leaks** counts distinct seeded identifiers in outgoing requests to a recording
  fake provider. It exercises RAG, agent tool history and the judge. The
  unmasked control goes straight to the fake and never enters a network client.
- **TF-IDF** uses five deterministic folds by dev row index modulo five. Both
  vocabulary and classifier exclude the scored fold. Multi-label examples
  contribute one training row per label. Final scoring fits once on all dev.

### Ablations on dev

| Variant | Top-1 | Top-3 | Abstention precision | Recall | Leaked identifiers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Agent | 94.32% | 97.73% | 100% | 100% | 0 |
| No ranked retrieval, exact code lookup with checks only | 92.05% | 94.32% | 80% | 100% | — |
| No tools, single-call RAG | 100% | 100% | 100% | 100% | 0 |
| No masking, fake only | — | — | — | — | 289 |

Removing ranked search cost 2.27 percentage points of top-1 accuracy. The
no-tools comparison also changes the prompt and retrieval query. The fake
control only tests delivery of the identifiers. No diagnostic score is inferred.
See [error analysis](error-analysis.md).

### Abstention and anomalies

The original model abstention rule scored 100% precision and recall on both
systems. A 0.8 confidence floor reduced precision to 80% for RAG and 66.7% for
the agent, with recall still 100%. The [selected threshold](../config/triage.json)
keeps the original rule. This small, synthetic sample cannot establish calibration.

The optional anomaly tool compares each component with the run median using
0.67449 × deviation / MAD. It skips groups under five and zero MAD, and flags
absolute scores above 3.5. Three separate dev probes injected a tenfold salary
in consecutive runs of the same simulated company. Detection precision and
recall were both 3/3. The model used the tool on all three probes, yet correctly
abstained on only 2/3 both before and after. The misclassified month changed.
These are repeated checks of one failure pattern. The default agent retains
its original tools and replay scores. See [traces](../results/anomalies.json).
To repeat the hosted probes run `uv run python -m payroll_triage.anomaly_eval`.

### Reproduction and rating

`make eval-ci` recomputes baselines and replays the model and judge responses
by request hash. A miss fails closed, and a drop greater than two percentage
points in a quality metric fails the check. The cache includes only dev calls.
`make eval SYSTEM=rag PROFILE=hosted` is a separate live run and can spend credit.

## Human agreement

On 2026-12-16 the maintainer rated [30 dev steps](../results/ratings.csv)
without seeing the judge's votes. Seed 42 selected the first step of each of
30 sampled RAG answers with a checklist. The reviewer saw only the step and
the cited passage. A 1 required support for the entire step, including any
specific IDs and dates. The [v1 judge](../prompts/judge.v1.md) also saw only
those two texts. Its prompt asked for full support but did not explicitly
mention IDs or dates.

| Human rating | Sonnet supported | Sonnet unsupported |
| --- | ---: | ---: |
| Supported | 7 | 0 |
| Unsupported | 17 | 6 |

Agreement was **13/30 (43.3%)** and **Cohen's κ was 0.141**. Every disagreement
included an ID or date absent from the passage. For example, in row 3 the
passage explains how to check the ledger mapping but never identifies pay
type 1510. The ticket might supply that detail. This comparison cannot
establish whether the detail was correct or why the judge accepted it.

We kept v1 unchanged and report its grounded-step rate as an exploratory
model estimate. Agreement was weak on this small RAG sample, and agent
steps have no independent human rating. A future evaluation could check
case details against the ticket and procedural advice against the runbook
separately.

Reproduce the comparison offline with `uv run python -m payroll_triage.agreement`.

### Ticket detail audit

The agreement command also compares literal IDs, ISO dates, periods and
three- or four-digit numbers in the original steps against the passage
and then the ticket. Of 30 steps, 22 contained extra details. For 21 of
those, all matched the ticket exactly. The remaining flag was a standalone
year written as part of a date in the ticket. This is a diagnostic for
manual review. A matching number can refer to the wrong entity, and the
check misses other formats. It does not change the human or judge ratings.

Live redaction preserves simulator report references of the form
`ER-202701-1234`. Offline replay keeps the old masking for request hashes
so that the recorded answers and the human sample stay reproducible.

## Missing and misleading codes

On dev, 84 of 88 known tickets contain a catalogued code and none of the
16 unknowns do. Run `uv run python -m payroll_triage.stress` for eight
separate hand-written probes. These do not enter training or eval-v1.

| Evidence | Rules | BM25 top-five recall |
| --- | --- | --- |
| Missing logs | Abstained on both known cases | 2/2 |
| Unseen codes | Abstained on both known cases | 2/2 |
| Stale, contradictory codes | Wrong diagnosis on both | 2/2 |
| Unrelated requests with known codes | No abstentions on two unknowns | — |

The probes cover two causes with explicit symptoms. Retrieval alone makes
no abstention decision. No model was run on these probes.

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

# eval-v1 held-out run · 2026-12-16

One run of the frozen [eval-v1 split](../data/eval/v1/MANIFEST) with eight workers,
hosted profile, no reruns and no triage cache hits. The four systems used the
same 55 synthetic tickets. TF-IDF trained on dev only. The agent used its
three default tools. Triage used `claude-haiku-5-5` and grading used
`claude-sonnet-5-5`. Total spend was $0.2771 ($0.0787 triage and $0.1984 grading).

The agent ranked a correct cause first on 47/47 known tickets and abstained on
8/8 unknowns. RAG scored 45/47 and 7/8 respectively. It returned two validation
failures. A top-1 hit on a multi-cause ticket requires only one labelled cause.
This small synthetic set cannot establish performance on real support tickets.

The judge accepted 36/46 RAG steps and 31/47 agent steps. Treat these rates
as exploratory given [weak human agreement on dev](../docs/eval.md#human-agreement).
Neither diagnosis accuracy nor a valid citation guarantees sound advice.

## Results by language and ticket quality

Rates are fractions. Precision and recall refer to abstention. Retrieval is
runbook recall@5. USD excludes grading. Median and p95 are milliseconds per
ticket. The recording-provider audit found zero seeded identifiers across all
55 cases, so each subset also has zero. Dashes indicate inapplicable metrics.
See the [method](../docs/eval.md) for definitions.

| System | n | top1 | top3 | precision | recall | failures | grounded | retrieval | usd | median | p95 | cached | leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | 55 | 0.766 | 0.9574 | 0.8 | 1.0 | 0.0 | — | — | 0 | 0.05 | 0.11 | 0 | — |
| rules / en | 37 | 0.75 | 0.9688 | 0.8333 | 1.0 | 0.0 | — | — | 0 | 0.05 | 0.15 | 0 | — |
| rules / fi | 18 | 0.8 | 0.9333 | 0.75 | 1.0 | 0.0 | — | — | 0 | 0.03 | 0.11 | 0 | — |
| rules / clear | 29 | 0.7826 | 0.9565 | 0.8571 | 1.0 | 0.0 | — | — | 0 | 0.05 | 0.15 | 0 | — |
| rules / vague | 26 | 0.75 | 0.9583 | 0.6667 | 1.0 | 0.0 | — | — | 0 | 0.04 | 0.09 | 0 | — |
| tfidf | 55 | 0.8298 | 0.8723 | 0.5714 | 1.0 | 0.0 | — | — | 0 | 4.05 | 118.92 | 0 | — |
| tfidf / en | 37 | 0.8438 | 0.875 | 0.5556 | 1.0 | 0.0 | — | — | 0 | 4.52 | 141.09 | 0 | — |
| tfidf / fi | 18 | 0.8 | 0.8667 | 0.6 | 1.0 | 0.0 | — | — | 0 | 3.37 | 32.42 | 0 | — |
| tfidf / clear | 29 | 0.8696 | 0.8696 | 0.6667 | 1.0 | 0.0 | — | — | 0 | 3.9 | 118.92 | 0 | — |
| tfidf / vague | 26 | 0.7917 | 0.875 | 0.4 | 1.0 | 0.0 | — | — | 0 | 4.51 | 102.21 | 0 | — |
| rag | 55 | 0.9574 | 0.9574 | 1.0 | 0.875 | 0.0364 | 0.7826 | 1.0 | 0.0315 | 4094.15 | 9301.91 | 0 | 0 |
| rag / en | 37 | 0.9375 | 0.9375 | 1.0 | 0.8 | 0.0541 | 0.7419 | 1.0 | 0.0222 | 4232.96 | 9891.57 | 0 | 0 |
| rag / fi | 18 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.8667 | 1.0 | 0.0093 | 3840.905 | 9085.84 | 0 | 0 |
| rag / clear | 29 | 0.9565 | 0.9565 | 1.0 | 1.0 | 0.0345 | 0.7273 | 1.0 | 0.0173 | 4036.64 | 9301.91 | 0 | 0 |
| rag / vague | 26 | 0.9583 | 0.9583 | 1.0 | 0.5 | 0.0385 | 0.8333 | 1.0 | 0.0142 | 4193.995 | 5082.76 | 0 | 0 |
| agent | 55 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.6596 | 0.9894 | 0.0472 | 5287.52 | 10206.41 | 0 | 0 |
| agent / en | 37 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.5938 | 1.0 | 0.0326 | 5309.48 | 10206.41 | 0 | 0 |
| agent / fi | 18 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.8 | 0.9667 | 0.0146 | 4716.535 | 11837.34 | 0 | 0 |
| agent / clear | 29 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.6522 | 0.9783 | 0.0266 | 5448.72 | 11837.34 | 0 | 0 |
| agent / vague | 26 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.6667 | 1.0 | 0.0206 | 4781.32 | 6913.69 | 0 | 0 |

# Saldovik support triage

Saldovik ranks likely causes of English and Finnish support tickets for a fictional Nordic payroll and invoicing app, cites a runbook for the next check, and flags uncertain cases for human review.

**[Try the live demo](https://saldovik-demo.calmdesert-2585d0f9.swedencentral.azurecontainerapps.io/)** · No sign-in or API key required. The first visit after a quiet period may take a moment.

Select **Run triage** on the first ticket to see why a new hire missed a payment. Then try the feature request to see a handoff to human review. Use synthetic data only.

![A missing payment gets a cited check and a feature request goes to human review](docs/demo.gif)

[Watch the recording](docs/demo.mp4) · [Held-out results](results/final-eval-v1.md) · [Error analysis](docs/error-analysis.md)

## Why this task is hard

A new hire is missing a payment. The customer blames payroll, but the bank batch has one fewer payment than the payroll run has employees. A missing bank account could explain both observations. A support engineer needs a way to check that hypothesis before changing anything.

The demo shows the evidence behind each suggestion and the exact passage it cites. All tools are read-only. The assistant cannot change payroll or send payments.

## Hosted demo

Azure Container Apps runs the [v1.0.0 image](https://github.com/MedalKing/payroll-support-triage/releases/tag/v1.0.0) in Sweden Central with zero to one replica. Only Streamlit is public. FastAPI listens on loopback. With `TRIAGE_OFFLINE=1` and no model credentials, the demo makes no paid model calls. RAG and agent answers replay recorded examples. Edited tickets use the rules baseline.

The replica limit bounds concurrency at the container level. Azure compute, registry storage and logs can still consume subscription credits.

## Try it locally

From a clean checkout on Linux or macOS with [uv](https://docs.astral.sh/uv/) and Make installed, run

```sh
make demo
```

Open [the demo](http://127.0.0.1:8501), choose **rag (recorded)** or **agent (recorded)** and select **Run triage**. Try the missing payment, then the feature request. Recorded examples need no API key or local model. Edit an example to try the rules baseline on your own synthetic text.

For a self-contained container with live calls disabled, run

```sh
docker build -t saldovik-demo .
docker run --rm -p 127.0.0.1:8501:8501 saldovik-demo
```

## Held-out results

On 2026-12-16 we evaluated all systems once on 55 frozen synthetic tickets. The agent ranked a correct cause first on all 47 known tickets and abstained on all 8 unknowns. The judge found stronger passage support for the steps from retrieval-augmented generation (RAG).

| System | Top-1 | Top-3 | Abstention precision / recall | Grounded steps | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Error-code rules | 76.6% | 95.7% | 80% / 100% | — | 0.05 ms |
| TF-IDF + logistic regression | 83.0% | 87.2% | 57.1% / 100% | — | 4.05 ms |
| Single-call RAG | 95.7% | 95.7% | 100% / 87.5% | 78.3% | 4.09 s |
| Tool-calling agent | 100% | 100% | 100% / 100% | 66.0% | 5.29 s |

The agent got two more diagnoses right than RAG. Its median response took 1.2 seconds longer and its triage calls cost about 50% more ($0.0472 vs $0.0315 across 55 tickets). For a fast first check, RAG also had the higher passage-support score.

Both model systems used `claude-haiku-5-5`. Total spend was $0.2771 including grading by `claude-sonnet-5-5`. The [full report](results/final-eval-v1.md) breaks down retrieval, validation failures, cost and latency by language and ticket quality.

### How to interpret the scores

- **Diagnosis** counts a hit when any labelled cause appears in the requested rank range. A multi-cause ticket can score a hit even if another cause is missed. Abstention measures recognition of out-of-scope requests.
- **Grounding** asks whether the cited passage supports the entire suggested step. The judge and a human reviewer [often disagreed on dev](docs/eval.md#human-agreement), particularly on ticket-specific details absent from the passage. Both models belong to the same family. Treat these rates as exploratory.
- **Limits** include a small test set, repeated simulator templates and invented errors. Shared codes can point to several causes. In one [dev failure](docs/error-analysis.md), a supported checklist step still accompanied the wrong diagnosis. In [eight separate stress probes](docs/eval.md#missing-and-misleading-codes), rules failed every case when codes were absent, unfamiliar or misleading. These results cannot establish performance on real payroll tickets.

The table describes the original run. The current demo [checks whether citations match the diagnosis](docs/error-analysis.md#when-the-check-belongs-to-another-cause) before displaying advice. We have kept the held-out set frozen.

## How it works

```mermaid
flowchart TD
  UI[Streamlit] --> API[FastAPI]
  API --> Ticket[Ticket, errors and logs]
  Ticket --> Baselines[Rules or TF-IDF]
  Ticket --> RAG[RAG with BM25 passages]
  Ticket --> Agent[Bounded tool loop]
  Agent <--> Tools[Code lookup, runbook search and run context]
  RAG --> Client[Redaction, cache and cost checks]
  Agent <--> Client
  Client --> Check[Validate schema and retrieved citations]
  Baselines --> Result[Ranked causes and checklist or handoff]
  Check --> Result
```

The [API](src/payroll_triage/api.py) accepts ticket fields only. Ground truth stays in the evaluator. RAG retrieves distinct runbooks and allows a repair attempt if validation fails. The agent can request more evidence within a step and cost budget. An [optional anomaly tool](docs/decisions/0003-anomaly-tool.md) examines pay components separately from the standard evaluation.

### Data and privacy

The [simulator](src/sim/world.py) generates fictional employers, employees and pay runs. Fault injection supplies known labels. Model-written tickets and hand-crafted ambiguous and out-of-scope cases form the [frozen splits](docs/eval.md). The classifier trains on dev only. [Development scores](results/dev.md) use out-of-fold predictions. CI pins the held-out hash.

Use synthetic data only. The client masks simulator names, identity codes, Finnish IBANs, emails and phone numbers before cache lookup and model dispatch. A recording-provider audit found zero seeded identifiers in outgoing test requests. Pattern matching can miss unfamiliar personal data. Keep local outputs private.

## Development

```sh
uv sync --locked
make lint test
make eval-ci
make api
```

The offline evaluation replays recorded dev calls and fails on a cache miss. The [evaluation method](docs/eval.md) explains the metrics, ablations and judge agreement. The final evaluation is complete.

Open [API docs](http://127.0.0.1:8000/docs) for the shared schemas. Try `POST /triage?system=rules` with a JSON body containing `subject` and `body`. Optional fields include `language`, `error_messages` and `log_lines`. Other systems are `tfidf`, `rag` and `agent`. Use `cached=true` for an exact recorded model request.

Live requests default to Ollama. The hosted profile uses `TRIAGE_PROFILE=hosted` and `ANTHROPIC_API_KEY` and incurs charges. [Model configuration](config/models.yaml) sets rates and caps. The local ledger under `out/` does not follow a fresh clone.

## Sources and licences

[Saldovik](docs/app.md) uses original error messages and fictional workflows. [Source notes](docs/sources.md) credit the public specifications. Code uses the [MIT licence](LICENSE). Synthetic data and runbook text use [CC BY 4.0](LICENSE-DATA.md). See the [decision records](docs/decisions/README.md) and [release checklist](docs/release.md).

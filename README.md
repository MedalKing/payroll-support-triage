# Saldovik support triage

Match an English or Finnish support ticket to likely faults in a fictional Nordic payroll and invoicing app, with evidence and a cited next check.

![A missing payment gets a cited check and a feature request goes to human review](docs/demo.gif)

[Short recording](docs/demo.mp4) · [Dev results](results/dev.md) · [Error analysis](docs/error-analysis.md)

## Try it locally

Install [uv](https://docs.astral.sh/uv/) on Linux or macOS. From the repository root run
`make demo`, then open [the demo](http://127.0.0.1:8501). Pick an example, choose **rag (recorded)**
or **agent (recorded)** and run triage. The five examples replay cached dev responses without a
model or API key. Edit the ticket to try the rules baseline on your own synthetic input.

For the self-contained offline build run these commands. The container accepts no live model
requests. The API listens only inside the container.

```sh
docker build -t saldovik-demo .
docker run --rm -p 127.0.0.1:8501:8501 saldovik-demo
```

For the API alone, use `make api` and open [OpenAPI](http://127.0.0.1:8000/docs).
`POST /triage?system=rules` accepts a JSON object with `subject`, `body`, optional
`language`, `error_messages` and `log_lines`. The other systems are `tfidf`, `rag`
and `agent`. Use `cached=true` to replay an exact dev ticket. Live model requests
default to local Ollama. Choosing `TRIAGE_PROFILE=hosted` requires an API key
and spends credit. The optional anomaly check uses `system=agent&anomalies=true`.

## What the dev set showed

A support ticket can blame payroll when the real problem is a missing bank account.
The same error code can point to different causes. We compare four ways to rank
those causes and decide when to ask a person for help.

| System | Top-1 | Top-3 | Abstention precision / recall | Grounded steps |
| --- | ---: | ---: | ---: | ---: |
| Error-code rules | 79.5% | 95.5% | 80% / 100% | — |
| TF-IDF + logistic regression | 40.9% | 53.4% | 32% / 100% | — |
| Single-call RAG | 100% | 100% | 100% / 100% | 65.9% |
| Tool-calling agent | 94.3% | 97.7% | 100% / 100% | 46.5% |

Development run on 2026-12-13 with `claude-haiku-5-5` and judge `claude-sonnet-5-5`.
The [method](docs/eval.md) separates diagnosis from checklist support. Even when
RAG found a correct cause, the judge often flagged unsupported advice. Use the
passage link to check each recommendation. Treat the grounded-step column as
exploratory. The judge and human reviewer [agreed on 13 of 30 RAG steps](docs/eval.md#human-agreement)
(43.3%, Cohen’s κ 0.141). See the [held-out results](results/final-eval-v1.md) for the final comparison.

## How it works

```mermaid
flowchart LR
  A[Streamlit] --> B[FastAPI]
  B --> C[Ticket without labels]
  C --> D[Rules or TF-IDF]
  C --> E[Single-call RAG]
  C --> F[Agent with read-only tools]
  E --> G[BM25 runbooks]
  F --> G
  F --> H[Catalogue and simulator]
  E --> I[Masked model client]
  F --> I
  I --> J[Schema and citation checks]
  D --> K[Triage result]
  J --> K
```

All data is synthetic. [Saldovik](docs/app.md), its people and its errors are fictional.
[Sources](docs/sources.md) lists the public specifications. Synthetic templates,
small samples and similar model families can inflate scores. The project tests
triage without executing payroll changes. Pattern masking covers simulator identifiers
and cannot guarantee removal of arbitrary personal data. Use synthetic tickets only.

## Development

Needs [uv](https://docs.astral.sh/uv/). Python 3.15 is installed by uv if missing.

```sh
uv sync          # install
make test        # pytest
make lint        # ruff check + format check
make schema      # export JSON Schemas of the core models to schemas/
make check-terms # scan the repo for forbidden terms
make eval-ci     # reproduce dev metrics offline
make check       # lint, tests and local denylist
```

### Forbidden-terms check

The repo must never contain real company, product or people's names or real-system error texts.
`make check-terms` scans every tracked and untracked (non-ignored) file against a denylist that
lives **outside** the repo:

- locally: a gitignored `.forbidden-terms` file in the repo root, one term per line, `#` for comments;
- in CI: the `FORBIDDEN_TERMS` repository secret, same format.

It prints file, line and denylist entry number, never the term itself. If the secret is not set, CI
fails, except on pull requests from forks, which get no secrets and only warn.

### Core contract

`src/payroll_triage/schemas.py` holds the typed models shared by every system: `Cause`, `Case` and
`TriageResult`. Their JSON Schemas are committed in `schemas/`; a test fails if they drift.

### Cause catalogue

`data/catalogue.yaml` lists the failure causes of the fictional app: the label space of the eval.
`data/error_codes.yaml` defines each error code and message once. `payroll_triage.catalogue`
loads both and checks them against each other.

### Knowledge base

`kb/runbooks/RB-<cause>.md` holds one runbook per cause: when it applies, how to check, how to
fix, and how to prevent or escalate. All 40 causes in `data/catalogue.yaml` are covered. Each
section is a citable passage with a stable ID such as `RB-PAY-003#2`. `payroll_triage.kb`
validates front matter and passage headings and rejects malformed files.

### Model client

`payroll_triage.llm` provides one interface (`LLMClient`) for chat (with tool calling) and
embeddings, configured in `config/models.yaml`:

- **Providers:** one Anthropic SDK adapter covers both hosted Claude models (`hosted` profile)
  and local Ollama models (`local` profile); embeddings use Ollama's `/api/embed` endpoint.
  Set `OLLAMA_BASE_URL` to override the default `http://localhost:11434`.
- **Credentials:** API keys are read only from environment variables (`ANTHROPIC_API_KEY`).
- **Prompts:** versioned files under `prompts/<name>.v<version>.md` loaded via
  `payroll_triage.prompts`; responses record `prompt_version`.
- **Guardrails:** all outgoing text (system prompts, messages, tool arguments, tool
  descriptions/schema text, and embedding inputs) passes through a single redaction choke point
  before disk caching (`out/llm_cache/`) and before calling any provider. The built-in masker always runs,
  even when an extra redactor is supplied. A
  lock-protected JSONL budget ledger (`out/budget.jsonl`) reserves estimated spend before every
  uncached billed call and enforces both project and per-run USD caps.

### Frozen tickets

`data/cases/` holds 159 support cases ready for the eval split:

- `v1.jsonl`: 120 frozen support tickets (3 per cause across all 40 causes: 80 English, 40
  Finnish; 60 `clear`, 60 `vague`), paraphrased once from simulator faults using
  `claude-sonnet-5-5` via `python -m payroll_triage.tickets`. Each record carries its seed, model,
  and prompt version, and `MANIFEST.json` locks the file's SHA-256 hash. The generator refuses to
  overwrite existing frozen files unless `--force` is passed.
- `hard.jsonl`: 15 hand-crafted hard cases (10 EN, 5 FI: 5 misleading module, 5 multi-cause,
  5 red-herring logs), each with a one-line `difficulty_note`.
- `unknown.jsonl`: 24 hand-crafted unknown/out-of-scope cases (16 EN, 8 FI, `unknown=True`,
  15.1% of the full 159-case set, including cases with non-catalogued WARN/ERROR logs) to test
  abstention.

### Evaluation set

`data/eval/v1/` freezes the stratified dev/test split (`dev.jsonl`: 104 cases, `test.jsonl`: 55
cases) plus `MANIFEST` with counts and SHA-256 hashes. `payroll_triage.eval_data` refuses to load
`test` without `--final` (`final=True`), and CI pins the `test.jsonl` hash. See
[docs/eval.md](docs/eval.md) for split statistics.

### Simulator

```sh
uv run python -m sim generate --n 200 --seed 7   # world plus out/sim/cases.jsonl
uv run python -m sim world --seed 7              # only world.json and identifiers.json
```

`generate` injects catalogued faults into synthetic runs. Each line of `cases.jsonl` is a `Case`:
a template ticket, the user-facing error messages, log lines, and the injected cause as ground
truth. Every cause appears once before any repeats. The ticket generator rewrites English templates into English and Finnish.

`world.json` holds synthetic companies, employees, tax cards and three months of payroll runs.
The same seed gives byte-identical files. `identifiers.json` lists every personal identifier
generated (identity codes, IBANs, emails, phones, names) for the PII leakage test. Identity codes
use the 900–999 temporary range, and emails use the reserved `.example` domain.

## Decisions

See [`docs/decisions/`](docs/decisions/).

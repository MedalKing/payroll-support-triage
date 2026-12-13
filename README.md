# payroll-support-triage

LLM support triage assistant for a simulated payroll and invoicing system: RAG, tool calling and evals on synthetic data.

All data is synthetic. The payroll and invoicing app, [Saldovik](docs/app.md), and its companies, people and tickets are fictional. Public specs are only paraphrased and linked: see [docs/sources.md](docs/sources.md).

## Development

Needs [uv](https://docs.astral.sh/uv/). Python 3.15 is installed by uv if missing.

```sh
uv sync          # install
make test        # pytest
make lint        # ruff check + format check
make schema      # export JSON Schemas of the core models to schemas/
make check-terms # scan the repo for forbidden terms
make check       # everything CI runs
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
  before disk caching (`out/llm_cache/`) and before calling any provider. The default redactor is
  an identity function until the PII redactor plugs in; pass `redactor=...` to `LLMClient`. A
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
truth. Every cause appears once before any repeats. Tickets are plain templates in English until
#16 rewrites them.

`world.json` holds synthetic companies, employees, tax cards and three months of payroll runs.
The same seed gives byte-identical files. `identifiers.json` lists every personal identifier
generated (identity codes, IBANs, emails, phones, names) for the PII leakage test. Identity codes
use the 900–999 temporary range, and emails use the reserved `.example` domain.

## Decisions

See [`docs/decisions/`](docs/decisions/).

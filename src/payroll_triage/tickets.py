"""Generate, freeze and load LLM-paraphrased support tickets (#16).

Simulated faults from ``sim.faults.generate_cases`` start as plain English templates.
This module rewrites them into realistic English and Finnish tickets of mixed quality
(``clear`` or ``vague``) via :class:`payroll_triage.llm.LLMClient`, then freezes them
under ``data/cases/`` with a SHA-256 manifest so they are never regenerated silently.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from payroll_triage.catalogue import Catalogue, load_catalogue
from payroll_triage.llm import LLMClient, load_models_config
from payroll_triage.prompts import load_prompt
from payroll_triage.schemas import Case, Language, NonEmptyStr
from sim.faults import generate_cases
from sim.world import build_world

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES_DIR = REPO_ROOT / "data" / "cases"
SYSTEM_PROMPT_NAME = "ticket_rewrite_system"
SYSTEM_PROMPT_VERSION = 1
USER_PROMPT_NAME = "ticket_rewrite"
USER_PROMPT_VERSION = 1

TicketQuality = Literal["clear", "vague"]
HardCategory = Literal[
    "misleading_module",
    "multi_cause",
    "red_herring",
    "out_of_scope",
    "uncatalogued",
    "insufficient_info",
]

_CAUSE_ID_RE = re.compile(r"\b(?:PAY|TAX|REG|BNK|EIN|LED|ACL)-\d{3}\b", re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)
_INVOICE_CAUSES = frozenset({"LED-002", "LED-003"})
_COMPANY_RE = re.compile(r"Company:\s*([^.]+)\.")
_PERIOD_RE = re.compile(r"pay run\s+(\d{4}-\d{2})")


class TicketGenerationError(RuntimeError):
    """Ticket generation, parsing, or freeze verification failed."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _RewrittenText(_Strict):
    subject: NonEmptyStr
    body: NonEmptyStr


class TicketRecord(_Strict):
    """One frozen support ticket with its generation provenance."""

    case: Case
    quality: TicketQuality
    seed: int
    model: NonEmptyStr
    prompt_version: NonEmptyStr


_HARD_CATEGORIES = frozenset({"misleading_module", "multi_cause", "red_herring"})
_UNKNOWN_CATEGORIES = frozenset({"out_of_scope", "uncatalogued", "insufficient_info"})


class HandWrittenRecord(_Strict):
    """One hand-crafted hard or unknown/out-of-scope case (#17, #18)."""

    case: Case
    quality: TicketQuality
    category: HardCategory
    difficulty_note: NonEmptyStr

    @model_validator(mode="after")
    def _category_matches_case(self) -> HandWrittenRecord:
        if self.category in _UNKNOWN_CATEGORIES:
            if not self.case.unknown:
                raise ValueError(f"category {self.category!r} requires case.unknown=True")
        elif self.category in _HARD_CATEGORIES:
            if self.case.unknown:
                raise ValueError(f"category {self.category!r} requires case.unknown=False")
            if self.category == "multi_cause" and len(self.case.cause_ids) < 2:
                raise ValueError("category 'multi_cause' requires at least 2 cause_ids")
            if self.category != "multi_cause" and len(self.case.cause_ids) != 1:
                raise ValueError(f"category {self.category!r} requires exactly 1 cause_id")
        return self


class TicketManifest(_Strict):
    """Integrity and summary metadata for a frozen ticket dataset."""

    file: NonEmptyStr
    count: int
    seed: int
    model: NonEmptyStr
    prompt_version: NonEmptyStr
    sha256: NonEmptyStr
    by_language: dict[Language, int]
    by_quality: dict[TicketQuality, int]


def plan_assignments(
    cases: list[Case],
    seed: int,
) -> list[tuple[Language, TicketQuality]]:
    """Deterministically assign ``(language, quality)`` per case.

    For 120 cases (3 per cause across 40 causes), each cause gets 2 ``en`` and 1 ``fi``
    ticket (33.3% Finnish), and overall quality is balanced 50/50 within each language.
    """
    rng = random.Random(seed + 1009)
    per_cause_seen: Counter[str] = Counter()
    languages: list[Language] = []
    for case in cases:
        cause_key = case.cause_ids[0] if case.cause_ids else "__unknown__"
        idx = per_cause_seen[cause_key]
        per_cause_seen[cause_key] += 1
        # Every 3rd occurrence of a cause is Finnish (1/3 FI, 2/3 EN).
        languages.append("fi" if idx % 3 == 2 else "en")

    # Assign 50/50 clear vs vague within each language group, shuffled deterministically.
    qualities: list[TicketQuality] = ["clear"] * len(cases)
    for lang in ("en", "fi"):
        indices = [i for i, item_lang in enumerate(languages) if item_lang == lang]
        rng.shuffle(indices)
        half = len(indices) // 2
        for pos, idx in enumerate(indices):
            qualities[idx] = "clear" if pos < half else "vague"

    return list(zip(languages, qualities, strict=True))


def _parse_rewrite_json(raw_text: str, case_id: str) -> _RewrittenText:
    text = raw_text.strip()
    fence = _JSON_FENCE_RE.match(text)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise TicketGenerationError(f"{case_id}: model did not return valid JSON: {err}") from err
    try:
        parsed = _RewrittenText.model_validate(data)
    except ValidationError as err:
        raise TicketGenerationError(f"{case_id}: invalid rewrite JSON shape: {err}") from err
    if _CAUSE_ID_RE.search(parsed.subject) or _CAUSE_ID_RE.search(parsed.body):
        raise TicketGenerationError(f"{case_id}: rewritten ticket leaked an internal cause ID")
    return parsed


def _context_note_for(case: Case, cause_id: str, module: str) -> str:
    """Build a module-appropriate context note without leaking payroll terms into invoice cases."""
    company_m = _COMPANY_RE.search(case.body)
    company = company_m.group(1).strip() if company_m else "the customer company"
    period_m = _PERIOD_RE.search(case.body)
    period = period_m.group(1) if period_m else "the current period"

    if module == "EIN" or cause_id in _INVOICE_CAUSES:
        return (
            f"Company: {company}, purchase invoice workflow for accounting period {period}. "
            "This is a purchase invoicing / ledger issue, not a payroll run."
        )
    if cause_id == "TAX-004":
        return (
            f"Company: {company}. The company migrated to Saldovik mid-year (in July) without "
            "importing prior year-to-date income, noticed on an autumn payroll run."
        )
    return case.body


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def rewrite_case(
    case: Case,
    *,
    catalogue: Catalogue,
    client: LLMClient,
    language: Language,
    quality: TicketQuality,
    seed: int,
) -> TicketRecord:
    """Paraphrase one simulated case into a realistic EN/FI ticket."""
    cause_id = case.cause_ids[0]
    cause = catalogue.causes[cause_id]
    sys_prompt = load_prompt(SYSTEM_PROMPT_NAME, SYSTEM_PROMPT_VERSION).render()
    user_prompt = load_prompt(USER_PROMPT_NAME, USER_PROMPT_VERSION).render(
        language=language,
        quality=quality,
        module=cause.module,
        cause_title=cause.title,
        symptoms="\n".join(f"- {s}" for s in cause.symptoms),
        error_messages="\n".join(f"- {m}" for m in case.error_messages) or "(none — silent fault)",
        template_body=_context_note_for(case, cause_id, cause.module),
    )
    resp = client.chat("generate", user_prompt, system=sys_prompt, max_tokens=2048)
    if resp.refused:
        raise TicketGenerationError(f"{case.id}: model refused ticket generation")
    rewritten = _parse_rewrite_json(resp.text, case.id)
    updated_case = Case(
        id=case.id,
        language=language,
        subject=rewritten.subject,
        body=rewritten.body,
        error_messages=list(case.error_messages),
        log_lines=list(case.log_lines),
        cause_ids=list(case.cause_ids),
        unknown=case.unknown,
    )
    return TicketRecord(
        case=updated_case,
        quality=quality,
        seed=seed,
        model=resp.model,
        prompt_version=resp.prompt_version,
    )


def generate_and_freeze(
    *,
    n: int = 120,
    seed: int = 7,
    out_dir: Path = DEFAULT_CASES_DIR,
    profile: str = "hosted",
    client: LLMClient | None = None,
    workers: int = 6,
    force: bool = False,
) -> tuple[Path, Path]:
    """Generate ``n`` tickets and freeze them under ``out_dir`` with a manifest."""
    if n <= 0:
        raise TicketGenerationError(f"n must be positive, got {n}")
    jsonl_path = out_dir / "v1.jsonl"
    manifest_path = out_dir / "MANIFEST.json"
    if not force:
        existing = [p for p in (jsonl_path, manifest_path) if p.exists()]
        if existing:
            names = ", ".join(str(p) for p in existing)
            raise TicketGenerationError(
                f"{names} already exists; refusing to overwrite frozen tickets without --force"
            )

    catalogue = load_catalogue()
    world = build_world(seed)
    base_cases = generate_cases(world, catalogue, n, seed)
    assignments = plan_assignments(base_cases, seed)

    llm = LLMClient(load_models_config(), profile=profile) if client is None else client
    records: list[TicketRecord | None] = [None] * len(base_cases)

    def _run_one(idx: int) -> tuple[int, TicketRecord]:
        lang, qual = assignments[idx]
        rec = rewrite_case(
            base_cases[idx],
            catalogue=catalogue,
            client=llm,
            language=lang,
            quality=qual,
            seed=seed,
        )
        return idx, rec

    if workers <= 1:
        for i in range(len(base_cases)):
            idx, rec = _run_one(i)
            records[idx] = rec
    else:
        pool = ThreadPoolExecutor(max_workers=workers)
        futures = [pool.submit(_run_one, i) for i in range(len(base_cases))]
        try:
            for fut in as_completed(futures):
                idx, rec = fut.result()
                records[idx] = rec
        except BaseException:
            for fut in futures:
                fut.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        else:
            pool.shutdown(wait=True)

    final_records = [r for r in records if r is not None]
    assert len(final_records) == len(base_cases)

    content = "".join(r.model_dump_json() + "\n" for r in final_records)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    lang_counts: dict[Language, int] = {
        "en": sum(1 for r in final_records if r.case.language == "en"),
        "fi": sum(1 for r in final_records if r.case.language == "fi"),
    }
    qual_counts: dict[TicketQuality, int] = {
        "clear": sum(1 for r in final_records if r.quality == "clear"),
        "vague": sum(1 for r in final_records if r.quality == "vague"),
    }
    manifest = TicketManifest(
        file=jsonl_path.name,
        count=len(final_records),
        seed=seed,
        model=final_records[0].model,
        prompt_version=final_records[0].prompt_version,
        sha256=digest,
        by_language=lang_counts,
        by_quality=qual_counts,
    )
    manifest_text = manifest.model_dump_json(indent=2) + "\n"

    _atomic_write(jsonl_path, content)
    _atomic_write(manifest_path, manifest_text)
    return jsonl_path, manifest_path


def load_tickets(path: Path = DEFAULT_CASES_DIR / "v1.jsonl") -> list[TicketRecord]:
    """Load and validate all frozen tickets from a JSONL file."""
    return [
        TicketRecord.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_manifest(path: Path = DEFAULT_CASES_DIR / "MANIFEST.json") -> TicketManifest:
    return TicketManifest.model_validate_json(path.read_text(encoding="utf-8"))


def load_handwritten(path: Path) -> list[HandWrittenRecord]:
    """Load and validate hand-crafted cases from a JSONL file."""
    return [
        HandWrittenRecord.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_hard_cases(path: Path = DEFAULT_CASES_DIR / "hard.jsonl") -> list[HandWrittenRecord]:
    records = load_handwritten(path)
    for rec in records:
        if rec.case.unknown:
            raise TicketGenerationError(
                f"{path.name}: {rec.case.id} has unknown=True in hard cases file"
            )
    return records


def load_unknown_cases(path: Path = DEFAULT_CASES_DIR / "unknown.jsonl") -> list[HandWrittenRecord]:
    records = load_handwritten(path)
    for rec in records:
        if not rec.case.unknown:
            raise TicketGenerationError(
                f"{path.name}: {rec.case.id} has unknown=False in unknown cases file"
            )
    return records


def load_all_cases(cases_dir: Path = DEFAULT_CASES_DIR) -> list[Case]:
    """Load all cases (generated + hard + unknown) as validated ``Case`` objects."""
    generated = [r.case for r in load_tickets(cases_dir / "v1.jsonl")]
    hard = [r.case for r in load_hard_cases(cases_dir / "hard.jsonl")]
    unknown = [r.case for r in load_unknown_cases(cases_dir / "unknown.jsonl")]
    return generated + hard + unknown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m payroll_triage.tickets", description=__doc__)
    parser.add_argument("--n", type=int, default=120, help="number of tickets to generate")
    parser.add_argument("--seed", type=int, default=7, help="simulator and assignment seed")
    parser.add_argument("--profile", default="hosted", help="model profile from config/models.yaml")
    parser.add_argument("--out", type=Path, default=DEFAULT_CASES_DIR, help="output directory")
    parser.add_argument("--workers", type=int, default=6, help="concurrent LLM requests")
    parser.add_argument("--force", action="store_true", help="overwrite an existing frozen file")
    args = parser.parse_args(argv)

    jsonl_path, manifest_path = generate_and_freeze(
        n=args.n,
        seed=args.seed,
        out_dir=args.out,
        profile=args.profile,
        workers=args.workers,
        force=args.force,
    )
    print(jsonl_path)
    print(manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

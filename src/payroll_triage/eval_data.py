"""Versioned dev/test evaluation split with hash pinning and a ``--final`` fence (#19).

``data/eval/v1/{dev,test}.jsonl`` and ``data/eval/v1/MANIFEST`` freeze the stratified
dev/test split across all generated, hard, and unknown cases. Dev tooling must never
load ``test`` without passing ``final=True`` (CLI ``--final``).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from payroll_triage.schemas import Case, Language, NonEmptyStr
from payroll_triage.tickets import (
    DEFAULT_CASES_DIR,
    HardCategory,
    TicketQuality,
    load_hard_cases,
    load_tickets,
    load_unknown_cases,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVAL_DIR = REPO_ROOT / "data" / "eval" / "v1"
EVAL_VERSION = "eval-v1"

EvalSplit = Literal["dev", "test"]
CaseSource = Literal["generated", "hard", "unknown"]


class EvalDataError(RuntimeError):
    """Eval split data or manifest is missing, malformed, or tampered."""


class TestSplitAccessError(EvalDataError):
    """Attempted to load the held-out test split without ``final=True`` / ``--final``."""

    __test__ = False


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class EvalCase(_Strict):
    """One case in a frozen eval split with stratification metadata."""

    case: Case
    source: CaseSource
    quality: TicketQuality
    category: HardCategory | None = None
    difficulty_note: NonEmptyStr | None = None


class SplitStats(_Strict):
    file: NonEmptyStr
    count: int
    sha256: NonEmptyStr
    by_language: dict[Language, int]
    by_quality: dict[TicketQuality, int]
    by_source: dict[CaseSource, int]
    unknown_count: int
    unknown_share: float


class EvalManifest(_Strict):
    version: NonEmptyStr
    seed: int
    total_count: int
    splits: dict[EvalSplit, SplitStats]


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


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stratified_split(
    cases_dir: Path,
    seed: int,
) -> tuple[list[EvalCase], list[EvalCase]]:
    """Build a deterministic ~65/35 dev/test split stratified by cause, source, language & quality.

    - Generated (120 = 40 causes x 3): 2 per cause to dev, 1 per cause to test (80/40),
      balancing Finnish (~1/3) and clear/vague (~50/50) across both splits.
    - Hard (15 = 3 categories x 5): 8 dev / 7 test stratified by category and language.
    - Unknown (24 = 16 EN + 8 FI): 16 dev / 8 test stratified by language and category,
      giving ~15% unknown share in both dev and test.
    """
    rng = random.Random(seed)
    dev: list[EvalCase] = []
    test: list[EvalCase] = []

    # 1. Generated tickets: 3 per cause (2 EN + 1 FI) -> 1 to test, 2 to dev per cause.
    gen_records = load_tickets(cases_dir / "v1.jsonl")
    by_cause: dict[str, list[EvalCase]] = defaultdict(list)
    for rec in gen_records:
        ec = EvalCase(case=rec.case, source="generated", quality=rec.quality)
        by_cause[rec.case.cause_ids[0]].append(ec)

    causes = sorted(by_cause)
    rng.shuffle(causes)
    # 13 causes (~1/3 of 40) contribute their Finnish ticket to test; 27 contribute an EN ticket.
    fi_to_test = set(causes[:13])
    test_qual_balance: Counter[str] = Counter()
    for cid in causes:
        group = list(by_cause[cid])
        rng.shuffle(group)
        if cid in fi_to_test:
            chosen = next(ec for ec in group if ec.case.language == "fi")
        else:
            en_candidates = [ec for ec in group if ec.case.language == "en"]
            # Prefer whichever quality is currently under-represented in test
            en_candidates.sort(key=lambda ec: test_qual_balance[ec.quality])
            chosen = en_candidates[0]
        test.append(chosen)
        test_qual_balance[chosen.quality] += 1
        for ec in group:
            if ec.case.id != chosen.case.id:
                dev.append(ec)

    # 2. Hard cases (15 = 3 categories x 5): 8 dev / 7 test, stratified by category & language.
    hard_records = load_hard_cases(cases_dir / "hard.jsonl")
    by_hard_cat: dict[str, list[EvalCase]] = defaultdict(list)
    for hrec in hard_records:
        ec = EvalCase(
            case=hrec.case,
            source="hard",
            quality=hrec.quality,
            category=hrec.category,
            difficulty_note=hrec.difficulty_note,
        )
        by_hard_cat[hrec.category].append(ec)

    # 2 to test from misleading_module, 2 from multi_cause, 3 from red_herring -> 7 test / 8 dev
    test_quota_hard = {"misleading_module": 2, "multi_cause": 2, "red_herring": 3}
    for cat_name in ("misleading_module", "multi_cause", "red_herring"):
        group = list(by_hard_cat[cat_name])
        rng.shuffle(group)
        # Keep language balanced by sorting FI/EN interleaved
        fi_items = [ec for ec in group if ec.case.language == "fi"]
        en_items = [ec for ec in group if ec.case.language == "en"]
        quota = test_quota_hard[cat_name]
        # Give 1 FI to test for misleading_module & multi_cause, 0 for red_herring (which has 1 FI)
        fi_take = min(len(fi_items), 1 if cat_name != "red_herring" else 0)
        en_take = quota - fi_take
        chosen_ids = {ec.case.id for ec in fi_items[:fi_take] + en_items[:en_take]}
        for ec in group:
            (test if ec.case.id in chosen_ids else dev).append(ec)

    # 3. Unknown cases (24 = 16 EN + 8 FI): 16 dev / 8 test (1/3 to test per language)
    unk_records = load_unknown_cases(cases_dir / "unknown.jsonl")
    unk_cases = [
        EvalCase(
            case=urec.case,
            source="unknown",
            quality=urec.quality,
            category=urec.category,
            difficulty_note=urec.difficulty_note,
        )
        for urec in unk_records
    ]
    for lang, take_test in (("en", 5), ("fi", 3)):
        pool = [ec for ec in unk_cases if ec.case.language == lang]
        rng.shuffle(pool)
        # Sort by (category, has_warn_or_error) so test gets a spread across categories & log types
        pool.sort(
            key=lambda ec: (
                ec.category or "",
                any("WARN" in line or "ERROR" in line for line in ec.case.log_lines),
            )
        )
        if len(pool) < take_test:
            raise EvalDataError(f"Need at least {take_test} unknown cases in {lang}")
        # With step >= 1 the evenly spaced indices are distinct and in bounds.
        step = len(pool) / take_test
        test_indices = {round(i * step) for i in range(take_test)}
        for idx, ec in enumerate(pool):
            (test if idx in test_indices else dev).append(ec)

    # Deterministic order within each split (sorted by case ID)
    dev.sort(key=lambda ec: ec.case.id)
    test.sort(key=lambda ec: ec.case.id)
    return dev, test


def _stats_for(filename: str, items: list[EvalCase], digest: str) -> SplitStats:
    by_lang: dict[Language, int] = {
        "en": sum(1 for x in items if x.case.language == "en"),
        "fi": sum(1 for x in items if x.case.language == "fi"),
    }
    by_qual: dict[TicketQuality, int] = {
        "clear": sum(1 for x in items if x.quality == "clear"),
        "vague": sum(1 for x in items if x.quality == "vague"),
    }
    by_src: dict[CaseSource, int] = {
        "generated": sum(1 for x in items if x.source == "generated"),
        "hard": sum(1 for x in items if x.source == "hard"),
        "unknown": sum(1 for x in items if x.source == "unknown"),
    }
    unk = sum(1 for x in items if x.case.unknown)
    return SplitStats(
        file=filename,
        count=len(items),
        sha256=digest,
        by_language=by_lang,
        by_quality=by_qual,
        by_source=by_src,
        unknown_count=unk,
        unknown_share=round(unk / len(items), 4) if items else 0.0,
    )


def build_eval_split(
    *,
    seed: int = 42,
    cases_dir: Path = DEFAULT_CASES_DIR,
    out_dir: Path = DEFAULT_EVAL_DIR,
    force: bool = False,
) -> EvalManifest:
    """Create and freeze ``dev.jsonl``, ``test.jsonl``, and ``MANIFEST``."""
    dev_path = out_dir / "dev.jsonl"
    test_path = out_dir / "test.jsonl"
    manifest_path = out_dir / "MANIFEST"
    if not force:
        existing = [p for p in (dev_path, test_path, manifest_path) if p.exists()]
        if existing:
            names = ", ".join(str(p) for p in existing)
            raise EvalDataError(f"{names} already exists; refusing to overwrite without --force")

    dev, test = _stratified_split(cases_dir, seed)
    dev_content = "".join(ec.model_dump_json() + "\n" for ec in dev)
    test_content = "".join(ec.model_dump_json() + "\n" for ec in test)
    dev_hash = _sha256_bytes(dev_content.encode("utf-8"))
    test_hash = _sha256_bytes(test_content.encode("utf-8"))

    manifest = EvalManifest(
        version=EVAL_VERSION,
        seed=seed,
        total_count=len(dev) + len(test),
        splits={
            "dev": _stats_for("dev.jsonl", dev, dev_hash),
            "test": _stats_for("test.jsonl", test, test_hash),
        },
    )
    manifest_content = manifest.model_dump_json(indent=2) + "\n"

    _atomic_write(dev_path, dev_content)
    _atomic_write(test_path, test_content)
    _atomic_write(manifest_path, manifest_content)
    return manifest


def load_eval_manifest(eval_dir: Path = DEFAULT_EVAL_DIR) -> EvalManifest:
    manifest_path = eval_dir / "MANIFEST"
    if not manifest_path.is_file():
        raise EvalDataError(f"eval manifest not found: {manifest_path}")
    try:
        manifest = EvalManifest.model_validate_json(manifest_path.read_bytes())
    except ValidationError as err:
        raise EvalDataError(f"Invalid eval manifest: {manifest_path}") from err
    if manifest.version != EVAL_VERSION or set(manifest.splits) != {"dev", "test"}:
        raise EvalDataError(f"Expected {EVAL_VERSION} with dev and test splits")
    for name, stats in manifest.splits.items():
        if stats.file != f"{name}.jsonl":
            raise EvalDataError(f"Unexpected filename for {name} split")
    if manifest.splits["dev"].sha256 == manifest.splits["test"].sha256:
        raise EvalDataError("Dev and test hashes must differ")
    if manifest.total_count != sum(stats.count for stats in manifest.splits.values()):
        raise EvalDataError("Incorrect total count in eval manifest")
    return manifest


def load_eval_split(
    split: EvalSplit,
    *,
    final: bool = False,
    eval_dir: Path = DEFAULT_EVAL_DIR,
) -> list[EvalCase]:
    """Load ``dev`` or ``test`` split after verifying its manifest hash.

    Loading ``test`` without ``final=True`` raises :class:`TestSplitAccessError`.
    """
    if split == "test" and final is not True:
        raise TestSplitAccessError(
            "Refusing to load the held-out test split without --final (final=True). "
            "Use the dev split for day-to-day development."
        )
    manifest = load_eval_manifest(eval_dir)
    stats = manifest.splits[split]
    path = eval_dir / stats.file
    if path.is_symlink():
        raise EvalDataError(f"Refusing symlink for {split} split")
    if not path.is_file():
        raise EvalDataError(f"eval split file not found: {path}")
    raw = path.read_bytes()
    actual_hash = _sha256_bytes(raw)
    if actual_hash != stats.sha256:
        raise EvalDataError(
            f"{path.name} hash mismatch: expected {stats.sha256}, got {actual_hash}"
        )
    items = [EvalCase.model_validate_json(line) for line in raw.splitlines() if line.strip()]
    if _stats_for(path.name, items, actual_hash) != stats:
        raise EvalDataError(f"Incorrect manifest statistics for {split}")
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m payroll_triage.eval_data", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build", help="build and freeze the versioned dev/test split")
    b.add_argument("--seed", type=int, default=42)
    b.add_argument("--cases-dir", type=Path, default=DEFAULT_CASES_DIR)
    b.add_argument("--out", type=Path, default=DEFAULT_EVAL_DIR)
    b.add_argument("--force", action="store_true")

    ld = sub.add_parser("load", allow_abbrev=False, help="verify and inspect an eval split")
    ld.add_argument("--split", choices=("dev", "test"), default="dev")
    ld.add_argument("--final", action="store_true", help="required to load the held-out test split")
    ld.add_argument("--eval-dir", type=Path, default=DEFAULT_EVAL_DIR)

    args = parser.parse_args(argv)
    if args.command == "build":
        manifest = build_eval_split(
            seed=args.seed,
            cases_dir=args.cases_dir,
            out_dir=args.out,
            force=args.force,
        )
        print(manifest.model_dump_json(indent=2))
        return 0
    if args.command == "load":
        try:
            items = load_eval_split(args.split, final=args.final, eval_dir=args.eval_dir)
        except EvalDataError as err:
            print(f"ERROR: {err}", file=sys.stderr)
            return 2
        print(f"Loaded {len(items)} cases from {args.split} ({args.eval_dir})")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

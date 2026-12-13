from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import pytest

from payroll_triage.catalogue import load_catalogue
from payroll_triage.llm import (
    BudgetLedger,
    ChatTarget,
    DiskCache,
    LLMClient,
    Message,
    ProviderChatResult,
    ToolDef,
    Usage,
    load_models_config,
)
from payroll_triage.tickets import (
    DEFAULT_CASES_DIR,
    TicketGenerationError,
    generate_and_freeze,
    load_manifest,
    load_tickets,
    plan_assignments,
)
from sim.faults import generate_cases
from sim.world import build_world

_CAUSE_ID_RE = re.compile(r"\b(?:PAY|TAX|REG|BNK|EIN|LED|ACL)-\d{3}\b", re.IGNORECASE)


class FakeRewriteProvider:
    def __init__(self, *, text: str | None = None, stop_reason: str = "end_turn") -> None:
        self._text = text
        self._stop_reason = stop_reason
        self.calls = 0

    def complete(
        self,
        *,
        target: ChatTarget,
        system: str | None,
        messages: Sequence[Message],
        tools: Sequence[ToolDef],
        max_tokens: int,
    ) -> ProviderChatResult:
        self.calls += 1
        text = self._text
        if text is None:
            text = json.dumps(
                {
                    "subject": f"Saldovik issue #{self.calls}",
                    "body": "We hit a problem in Saldovik (SV-PAY-2104). Please check.",
                }
            )
        return ProviderChatResult(
            text=text,
            stop_reason=self._stop_reason,
            usage=Usage(input_tokens=200, output_tokens=60),
        )


def _client(tmp_path: Path, provider: FakeRewriteProvider) -> LLMClient:
    return LLMClient(
        load_models_config(),
        profile="local",
        chat_provider=provider,
        cache=DiskCache(tmp_path / "cache"),
        ledger=BudgetLedger(tmp_path / "budget.jsonl", cap_usd=10.0),
    )


def test_plan_assignments_balances_language_and_quality() -> None:
    cat = load_catalogue()
    cases = generate_cases(build_world(7), cat, 120, 7)
    assignments = plan_assignments(cases, 7)

    assert len(assignments) == 120
    langs = Counter(lang for lang, _ in assignments)
    quals = Counter(qual for _, qual in assignments)
    assert langs == {"en": 80, "fi": 40}
    assert quals == {"clear": 60, "vague": 60}

    by_cause: dict[str, Counter[str]] = {}
    for case, (lang, _) in zip(cases, assignments, strict=True):
        by_cause.setdefault(case.cause_ids[0], Counter())[lang] += 1
    assert len(by_cause) == 40
    for counts in by_cause.values():
        assert counts == {"en": 2, "fi": 1}


def test_generate_and_freeze_guards_overwrite_and_invalid_n(tmp_path: Path) -> None:
    client = _client(tmp_path, FakeRewriteProvider())
    out = tmp_path / "cases"
    jsonl_path, manifest_path = generate_and_freeze(
        n=6, seed=7, out_dir=out, client=client, workers=1
    )
    orig_jsonl = jsonl_path.read_text(encoding="utf-8")
    orig_manifest = manifest_path.read_text(encoding="utf-8")
    assert len(load_tickets(jsonl_path)) == 6

    # Refuses overwrite when JSONL exists
    with pytest.raises(TicketGenerationError, match="already exists"):
        generate_and_freeze(n=6, seed=7, out_dir=out, client=client, workers=1)

    # Refuses overwrite when standalone manifest exists
    standalone = tmp_path / "manifest_only"
    standalone.mkdir()
    (standalone / "MANIFEST.json").write_text("{}", encoding="utf-8")
    with pytest.raises(TicketGenerationError, match="already exists"):
        generate_and_freeze(n=2, seed=7, out_dir=standalone, client=client, workers=1)

    # Invalid n <= 0 raises before touching existing files even with --force
    with pytest.raises(TicketGenerationError, match="positive"):
        generate_and_freeze(n=0, seed=7, out_dir=out, client=client, workers=1, force=True)
    assert jsonl_path.read_text(encoding="utf-8") == orig_jsonl
    assert manifest_path.read_text(encoding="utf-8") == orig_manifest

    # Forced replacement succeeds cleanly
    generate_and_freeze(n=3, seed=7, out_dir=out, client=client, workers=1, force=True)
    assert len(load_tickets(jsonl_path)) == 3
    assert load_manifest(manifest_path).count == 3


@pytest.mark.parametrize(
    ("raw_text", "stop_reason", "match"),
    [
        (json.dumps({"subject": "PAY-001 problem", "body": "Locked."}), "end_turn", "cause ID"),
        (
            json.dumps({"subject": "Locked", "body": "Looks like tax-004 here."}),
            "end_turn",
            "cause ID",
        ),
        ("not json at all", "end_turn", "valid JSON"),
        (json.dumps({"subject": "Ok", "body": "Fine", "extra": 1}), "end_turn", "JSON shape"),
        (json.dumps({"subject": "   ", "body": "Fine"}), "end_turn", "JSON shape"),
        ("", "refusal", "refused"),
    ],
)
def test_rewrite_validation_rejects_bad_outputs(
    tmp_path: Path, raw_text: str, stop_reason: str, match: str
) -> None:
    provider = FakeRewriteProvider(text=raw_text, stop_reason=stop_reason)
    client = _client(tmp_path, provider)
    with pytest.raises(TicketGenerationError, match=match):
        generate_and_freeze(n=1, seed=7, out_dir=tmp_path / "out", client=client, workers=1)


def test_frozen_v1_dataset_integrity() -> None:
    jsonl_path = DEFAULT_CASES_DIR / "v1.jsonl"
    manifest_path = DEFAULT_CASES_DIR / "MANIFEST.json"
    assert jsonl_path.is_file(), "frozen data/cases/v1.jsonl missing"
    assert manifest_path.is_file(), "frozen data/cases/MANIFEST.json missing"

    records = load_tickets(jsonl_path)
    manifest = load_manifest(manifest_path)
    cat = load_catalogue()

    digest = hashlib.sha256(jsonl_path.read_bytes()).hexdigest()
    assert manifest.sha256 == digest
    assert manifest.count == len(records) == 120

    # Independently count languages and qualities from records and verify against manifest
    actual_langs = Counter(r.case.language for r in records)
    actual_quals = Counter(r.quality for r in records)
    assert dict(actual_langs) == manifest.by_language == {"en": 80, "fi": 40}
    assert dict(actual_quals) == manifest.by_quality == {"clear": 60, "vague": 60}

    # Verify assignments match deterministic seeded planner
    base_cases = generate_cases(build_world(manifest.seed), cat, manifest.count, manifest.seed)
    expected_assignments = plan_assignments(base_cases, manifest.seed)
    actual_assignments = [(r.case.language, r.quality) for r in records]
    assert actual_assignments == expected_assignments

    ids = [r.case.id for r in records]
    assert len(ids) == len(set(ids))
    bodies = [r.case.body for r in records]
    assert len(bodies) == len(set(bodies))

    cause_counts = Counter(cid for r in records for cid in r.case.cause_ids)
    assert set(cause_counts) == set(cat.causes)
    assert all(count == 3 for count in cause_counts.values())

    for rec in records:
        assert rec.model == manifest.model
        assert rec.prompt_version == manifest.prompt_version
        assert rec.seed == manifest.seed
        assert not _CAUSE_ID_RE.search(rec.case.subject), f"{rec.case.id} leaked cause ID"
        assert not _CAUSE_ID_RE.search(rec.case.body), f"{rec.case.id} leaked cause ID"

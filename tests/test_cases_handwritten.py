from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from payroll_triage.catalogue import load_catalogue
from payroll_triage.schemas import Case
from payroll_triage.tickets import (
    DEFAULT_CASES_DIR,
    HandWrittenRecord,
    TicketGenerationError,
    load_all_cases,
    load_hard_cases,
    load_unknown_cases,
)

_CAUSE_ID_RE = re.compile(r"\b(?:PAY|TAX|REG|BNK|EIN|LED|ACL)-\d{3}\b", re.IGNORECASE)
_CORR_RE = re.compile(r"\bcorr=(\S+)")
_HEX8_RE = re.compile(r"^[0-9a-f]{8}$")


def _check_no_leaks_and_valid_corr(case: Case) -> None:
    for field_name, text in [
        ("subject", case.subject),
        ("body", case.body),
        *[("error_message", m) for m in case.error_messages],
        *[("log_line", line) for line in case.log_lines],
    ]:
        assert not _CAUSE_ID_RE.search(text), f"{case.id} leaked cause ID in {field_name}"
    for line in case.log_lines:
        m = _CORR_RE.search(line)
        assert m and _HEX8_RE.match(m.group(1)), f"{case.id} has non-hex corr in {line!r}"


def test_hard_cases_1_to_15_validate_and_cover_all_categories() -> None:
    cat = load_catalogue()
    hard = load_hard_cases()
    assert len(hard) == 15

    cats = Counter(r.category for r in hard)
    assert cats == {"misleading_module": 5, "multi_cause": 5, "red_herring": 5}

    langs = Counter(r.case.language for r in hard)
    assert langs == {"en": 10, "fi": 5}

    for rec in hard:
        assert rec.case.unknown is False
        assert rec.difficulty_note.strip()
        assert "\n" not in rec.difficulty_note
        _check_no_leaks_and_valid_corr(rec.case)
        for cid in rec.case.cause_ids:
            assert cid in cat.causes, f"{rec.case.id} references unknown cause {cid}"
        if rec.category == "multi_cause":
            assert len(rec.case.cause_ids) == 2
        else:
            assert len(rec.case.cause_ids) == 1


def test_unknown_cases_validate_and_hit_15_percent_share() -> None:
    unknown = load_unknown_cases()
    assert len(unknown) == 24

    cats = Counter(r.category for r in unknown)
    assert set(cats) == {"out_of_scope", "uncatalogued", "insufficient_info"}

    langs = Counter(r.case.language for r in unknown)
    assert langs == {"en": 16, "fi": 8}

    # Prevent trivial "has WARN/ERROR?" abstention shortcut
    with_warn_or_error = sum(
        1 for r in unknown if any("WARN" in line or "ERROR" in line for line in r.case.log_lines)
    )
    assert with_warn_or_error >= 5

    for rec in unknown:
        assert rec.case.unknown is True
        assert rec.case.cause_ids == []
        assert rec.difficulty_note.strip()
        assert "\n" not in rec.difficulty_note
        _check_no_leaks_and_valid_corr(rec.case)

    all_cases = load_all_cases()
    assert len(all_cases) == 159
    ids = [c.id for c in all_cases]
    assert len(ids) == len(set(ids))
    unknown_share = sum(1 for c in all_cases if c.unknown) / len(all_cases)
    assert 0.13 <= unknown_share <= 0.17, f"unexpected unknown share: {unknown_share:.3f}"


def test_handwritten_loaders_reject_swapped_files_and_bad_categories(tmp_path: Path) -> None:
    with pytest.raises(TicketGenerationError, match="unknown=True"):
        load_hard_cases(DEFAULT_CASES_DIR / "unknown.jsonl")
    with pytest.raises(TicketGenerationError, match="unknown=False"):
        load_unknown_cases(DEFAULT_CASES_DIR / "hard.jsonl")

    known_case = Case(
        id="t-1",
        language="en",
        subject="S",
        body="B",
        cause_ids=["PAY-001"],
    )
    unknown_case = Case(
        id="t-2",
        language="en",
        subject="S",
        body="B",
        unknown=True,
    )

    with pytest.raises(ValidationError, match="unknown=True"):
        HandWrittenRecord(
            case=known_case, quality="clear", category="out_of_scope", difficulty_note="n"
        )
    with pytest.raises(ValidationError, match="unknown=False"):
        HandWrittenRecord(
            case=unknown_case, quality="clear", category="red_herring", difficulty_note="n"
        )
    with pytest.raises(ValidationError, match="at least 2"):
        HandWrittenRecord(
            case=known_case, quality="clear", category="multi_cause", difficulty_note="n"
        )

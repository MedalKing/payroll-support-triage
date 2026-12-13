from __future__ import annotations

import re
from collections import Counter

from payroll_triage.catalogue import load_catalogue
from payroll_triage.tickets import load_all_cases, load_hard_cases, load_unknown_cases

_CAUSE_ID_RE = re.compile(r"\b(?:PAY|TAX|REG|BNK|EIN|LED|ACL)-\d{3}\b", re.IGNORECASE)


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
        assert not _CAUSE_ID_RE.search(rec.case.subject), f"{rec.case.id} leaked cause ID"
        assert not _CAUSE_ID_RE.search(rec.case.body), f"{rec.case.id} leaked cause ID"
        for cid in rec.case.cause_ids:
            assert cid in cat.causes, f"{rec.case.id} references unknown cause {cid}"
        if rec.category == "multi_cause":
            assert len(rec.case.cause_ids) == 2
        else:
            assert len(rec.case.cause_ids) == 1


def test_unknown_cases_16_to_30_validate_and_provide_unknown_share() -> None:
    unknown = load_unknown_cases()
    assert len(unknown) == 15

    langs = Counter(r.case.language for r in unknown)
    assert langs == {"en": 10, "fi": 5}

    for rec in unknown:
        assert rec.case.unknown is True
        assert rec.case.cause_ids == []
        assert rec.difficulty_note.strip()
        assert "\n" not in rec.difficulty_note
        assert not _CAUSE_ID_RE.search(rec.case.subject), f"{rec.case.id} leaked cause ID"
        assert not _CAUSE_ID_RE.search(rec.case.body), f"{rec.case.id} leaked cause ID"

    all_cases = load_all_cases()
    assert len(all_cases) == 150
    ids = [c.id for c in all_cases]
    assert len(ids) == len(set(ids))
    unknown_share = sum(1 for c in all_cases if c.unknown) / len(all_cases)
    assert 0.10 <= unknown_share <= 0.20, f"unexpected unknown share: {unknown_share:.3f}"

import re
from pathlib import Path

import pytest

from payroll_triage.catalogue import load_catalogue
from payroll_triage.kb import KbError, load_runbooks, parse_runbook, passages

CATALOGUE = load_catalogue()
RUNBOOKS = load_runbooks()


def test_runbooks_exist_for_at_least_half_the_catalogue() -> None:
    assert len(RUNBOOKS) * 2 >= len(CATALOGUE.causes)


@pytest.mark.parametrize("rb", RUNBOOKS.values(), ids=lambda rb: rb.id)
def test_runbook_matches_its_cause(rb) -> None:
    cause = CATALOGUE.causes[rb.cause]
    assert rb.title == cause.title
    assert list(rb.error_codes) == cause.error_codes
    assert [p.heading for p in rb.passages] == [
        "When this applies",
        "Check",
        "Fix",
        "Prevent or escalate",
    ]
    when = rb.passages[0].text
    for code in cause.error_codes:
        assert code in when or code in rb.passages[1].text, f"{code} not explained"


def test_passage_ids_are_unique_across_the_kb() -> None:
    ids = [p.id for rb in RUNBOOKS.values() for p in rb.passages]
    assert len(ids) == len(set(ids)) == len(passages(RUNBOOKS))


def test_cross_references_point_to_catalogued_causes() -> None:
    for rb in RUNBOOKS.values():
        for p in rb.passages:
            for ref in re.findall(r"RB-([A-Z]{3}-\d{3})\b", p.text):
                assert ref in CATALOGUE.causes, f"{p.id} refers to unknown RB-{ref}"
                assert ref != rb.cause, f"{p.id} refers to itself"


GOOD = """---
id: RB-PAY-001
cause: PAY-001
title: T
error_codes: [SV-PAY-2104]
---

# RB-PAY-001: T

## RB-PAY-001#1 When this applies

Text.

## RB-PAY-001#2 Check

More.
"""


@pytest.mark.parametrize(
    ("name", "text", "match"),
    [
        ("RB-PAY-002.md", GOOD, "file name"),
        ("RB-PAY-001.md", GOOD.replace("#2 Check", "#3 Check"), "should be RB-PAY-001#2"),
        ("RB-PAY-001.md", GOOD.replace("More.", ""), "empty"),
        ("RB-PAY-001.md", GOOD.replace("---\n", "", 1), "front matter"),
        ("RB-PAY-001.md", GOOD.replace("cause: PAY-001", "cause: PAY-009"), "RB-<cause>"),
    ],
)
def test_malformed_runbooks_are_rejected(tmp_path: Path, name: str, text: str, match: str) -> None:
    path = tmp_path / name
    path.write_text(text)
    with pytest.raises(KbError, match=match):
        parse_runbook(path)


def test_good_runbook_parses(tmp_path: Path) -> None:
    path = tmp_path / "RB-PAY-001.md"
    path.write_text(GOOD)
    rb = parse_runbook(path)
    assert [p.id for p in rb.passages] == ["RB-PAY-001#1", "RB-PAY-001#2"]
    assert rb.passages[1].text == "More."

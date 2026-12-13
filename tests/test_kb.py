import re
from pathlib import Path

import pytest

from payroll_triage.catalogue import load_catalogue
from payroll_triage.kb import KbError, load_runbooks, parse_runbook, passages

CATALOGUE = load_catalogue()
RUNBOOKS = load_runbooks()


def test_runbooks_exist_for_first_half_of_catalogue() -> None:
    assert len(RUNBOOKS) * 2 >= len(CATALOGUE.causes)
    expected = {
        cid
        for cid in CATALOGUE.causes
        if cid.startswith(("PAY-", "TAX-", "REG-")) or cid in {"BNK-001", "BNK-002"}
    }
    loaded_causes = {rb.cause for rb in RUNBOOKS.values()}
    assert expected <= loaded_causes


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


def test_shared_error_codes_have_reciprocal_references() -> None:
    by_code: dict[str, list[str]] = {}
    for rb in RUNBOOKS.values():
        for code in rb.error_codes:
            by_code.setdefault(code, []).append(rb.cause)
    for code, causes in by_code.items():
        if len(causes) < 2:
            continue
        for cause in causes:
            rb = RUNBOOKS[f"RB-{cause}"]
            full_text = "\n".join(p.text for p in rb.passages)
            for sibling in causes:
                if sibling != cause:
                    assert f"RB-{sibling}" in full_text, (
                        f"{rb.id} shares {code} with RB-{sibling} but does not reference it"
                    )


def test_passage_ids_are_unique_across_the_kb() -> None:
    ids = [p.id for rb in RUNBOOKS.values() for p in rb.passages]
    assert len(ids) == len(set(ids)) == len(passages(RUNBOOKS))


def test_cross_references_point_to_catalogued_causes() -> None:
    all_passages = passages(RUNBOOKS)
    for rb in RUNBOOKS.values():
        for p in rb.passages:
            for ref, passage_num in re.findall(r"\bRB-([A-Z]{2,5}-\d{3})(?:#(\d+))?\b", p.text):
                assert ref in CATALOGUE.causes, f"{p.id} refers to unknown RB-{ref}"
                assert ref != rb.cause, f"{p.id} refers to itself"
                if passage_num:
                    assert int(passage_num) >= 1, f"{p.id} has invalid passage ref #{passage_num}"
                    target_rb = f"RB-{ref}"
                    if target_rb in RUNBOOKS:
                        assert f"{target_rb}#{passage_num}" in all_passages, (
                            f"{p.id} refers to missing passage {target_rb}#{passage_num}"
                        )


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
        (
            "RB-PAY-001.md",
            GOOD.replace("error_codes: [SV-PAY-2104]", "error_codes: SV-PAY-2104"),
            "invalid front matter",
        ),
        ("RB-PAY-001.md", GOOD.replace("title: T\n", ""), "invalid front matter"),
        ("RB-PAY-001.md", "---\n- not-a-mapping\n---\n\n## RB-PAY-001#1 T\n\nBody.\n", "mapping"),
        (
            "RB-PAY-001.md",
            GOOD.replace("title: T", "title: [unclosed"),
            "invalid YAML front matter",
        ),
        (
            "RB-PAY-001.md",
            GOOD.replace("title: T", "title: T\nextra_field: 1"),
            "invalid front matter",
        ),
        (
            "RB-PAY-001.md",
            GOOD + "\n## RB-PAY-001#3\n\nTrailing.\n",
            "malformed passage heading",
        ),
        (
            "RB-PAY-001.md",
            GOOD.replace("## RB-PAY-001#2 Check", "## RB-PAY-001#2"),
            "malformed passage heading",
        ),
        (
            "RB-PAY-001.md",
            GOOD.replace("## RB-PAY-001#2 Check", "##   "),
            "malformed passage heading",
        ),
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

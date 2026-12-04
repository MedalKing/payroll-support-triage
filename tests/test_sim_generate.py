import json
import re
from pathlib import Path

import pytest

from payroll_triage.catalogue import load_catalogue
from payroll_triage.schemas import Case
from sim.__main__ import main
from sim.faults import generate_cases, render_signature
from sim.world import build_world

CATALOGUE = load_catalogue()
WORLD = build_world(seed=7)
CASES = generate_cases(WORLD, CATALOGUE, n=len(CATALOGUE.causes), seed=7)
LOG_LINE = re.compile(
    r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (INFO|WARN|ERROR) \[[A-Z]{3}\] run=R-\S+ "
    r"company=C-\d+ corr=[0-9a-f]{8} \S"
)


def test_every_catalogue_cause_is_generated() -> None:
    assert sorted(c.cause_ids[0] for c in CASES) == sorted(CATALOGUE.causes)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.cause_ids[0])
def test_case_is_consistent_with_its_cause(case: Case) -> None:
    cause = CATALOGUE.causes[case.cause_ids[0]]
    assert Case.model_validate_json(case.model_dump_json()) == case
    assert len(case.error_messages) == len(cause.error_codes)
    for line in case.log_lines:
        assert LOG_LINE.match(line), line
    for text in [*case.error_messages, *case.log_lines, case.subject, case.body]:
        assert not re.search(r"\{\w+\}", text), f"unfilled placeholder: {text}"
    fault = case.log_lines[-1]
    if cause.error_codes:
        assert " ERROR " in fault
        assert any(f"code={c}" in fault for c in cause.error_codes)
    else:
        assert " WARN " in fault
        assert case.error_messages == []


def test_same_seed_gives_same_cases_and_other_seed_differs() -> None:
    again = generate_cases(build_world(seed=7), CATALOGUE, n=len(CASES), seed=7)
    assert again == CASES
    assert generate_cases(WORLD, CATALOGUE, n=len(CASES), seed=8) != CASES


def test_cli_generate_is_byte_identical(tmp_path: Path) -> None:
    for name in ("a", "b"):
        assert main(["generate", "--n", "50", "--seed", "3", "--out", str(tmp_path / name)]) == 0
    for f in ("world.json", "identifiers.json", "cases.jsonl"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()
    lines = (tmp_path / "a" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 50
    for line in lines:
        Case.model_validate(json.loads(line))


def test_render_signature_fills_open_keys() -> None:
    ctx = {"date": "D0", "earlier_date": "D-", "later_date": "D+", "n": 4, "diff": "0.02"}
    assert render_signature("[X] a=1 b= c_valid_to< d_from> diff_abs<0.05", ctx) == (
        "[X] a=1 b=4 c_valid_to=D- d_from=D+ diff_abs=0.02"
    )

from pathlib import Path

import pytest
from pydantic import ValidationError

from payroll_triage.schemas import EXPORTS, Case, Cause, TriageResult, schema_json

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"

CAUSE = {
    "id": "PAY-003",
    "title": "Tax card not applied to the run",
    "module": "PAY",
    "description": "The employee's new withholding rate was saved after the run was locked.",
    "symptoms": ["Net pay uses the old withholding rate"],
    "error_codes": ["SV-PAY-2104"],
    "log_signature": "code=SV-PAY-2104",
}

CASE = {
    "id": "case-0001",
    "language": "fi",
    "subject": "Väärä ennakonpidätys",
    "body": "Palkka laskettiin vanhalla veroprosentilla.",
    "error_messages": [],
    "log_lines": ["run=R-2031 status=LOCKED"],
    "cause_ids": ["PAY-003"],
}

RESULT = {
    "causes": [
        {"cause_id": "PAY-003", "confidence": 0.8, "evidence": ["log: run R-2031 locked"]},
        {"cause_id": "PAY-011", "confidence": 0.1, "evidence": ["ticket mentions tax rate"]},
    ],
    "steps": [{"text": "Check when the tax card was saved", "citation": "RB-PAY-003#2"}],
}


def test_valid_examples_parse() -> None:
    assert Cause.model_validate(CAUSE).id == "PAY-003"
    assert Case.model_validate(CASE).cause_ids == ["PAY-003"]
    assert Case.model_validate({**CASE, "cause_ids": [], "unknown": True}).unknown
    assert TriageResult.model_validate(RESULT).causes[0].cause_id == "PAY-003"
    unknown = TriageResult.model_validate({"unknown": True, "unknown_reason": "No match"})
    assert unknown.causes == []


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param({**RESULT, "steps": [{"text": "Do something"}]}, id="step-without-citation"),
        pytest.param(
            {**RESULT, "steps": [{"text": "Do something", "citation": "see the docs"}]},
            id="step-with-malformed-citation",
        ),
        pytest.param(
            {**RESULT, "causes": [{"cause_id": "PAY-003", "confidence": 1.2, "evidence": ["x"]}]},
            id="confidence-above-1",
        ),
        pytest.param(
            {**RESULT, "causes": [{"cause_id": "PAY-003", "confidence": -0.1, "evidence": ["x"]}]},
            id="confidence-below-0",
        ),
        pytest.param({**RESULT, "unknown": True, "unknown_reason": "?"}, id="causes-and-unknown"),
        pytest.param({"unknown": True}, id="unknown-without-reason"),
        pytest.param(
            {"unknown": True, "unknown_reason": "No match", "steps": RESULT["steps"]},
            id="unknown-with-steps",
        ),
        pytest.param(
            {**RESULT, "causes": [{"cause_id": "PAY-003", "confidence": True, "evidence": ["x"]}]},
            id="bool-confidence-not-coerced",
        ),
        pytest.param(
            {**RESULT, "causes": [{"cause_id": "PAY-003", "confidence": "0.5", "evidence": ["x"]}]},
            id="string-confidence-not-coerced",
        ),
        pytest.param(
            {"unknown": "true", "unknown_reason": "No match"}, id="string-bool-not-coerced"
        ),
        pytest.param({"steps": RESULT["steps"]}, id="no-causes-not-unknown"),
        pytest.param({**RESULT, "steps": []}, id="causes-without-steps"),
        pytest.param({**RESULT, "causes": RESULT["causes"][::-1]}, id="not-ranked"),
        pytest.param({**RESULT, "extra": 1}, id="extra-field"),
    ],
)
def test_bad_triage_results_are_rejected(bad: dict) -> None:
    with pytest.raises(ValidationError):
        TriageResult.model_validate(bad)


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param({**CASE, "unknown": True}, id="cause-ids-and-unknown"),
        pytest.param({**CASE, "cause_ids": []}, id="no-ground-truth"),
        pytest.param({**CASE, "cause_ids": ["PAY-003", "PAY-003"]}, id="duplicate-cause"),
        pytest.param({**CASE, "language": "sv"}, id="unsupported-language"),
        pytest.param({**CASE, "cause_ids": ["pay-3"]}, id="malformed-cause-id"),
    ],
)
def test_bad_cases_are_rejected(bad: dict) -> None:
    with pytest.raises(ValidationError):
        Case.model_validate(bad)


@pytest.mark.parametrize(
    "bad",
    [
        {**CAUSE, "symptoms": []},
        {**CAUSE, "module": "payroll"},
        {**CAUSE, "module": "TAX"},
        {**CAUSE, "error_codes": ["PAY-2104"]},
        {**CAUSE, "error_codes": ["SV-PAY-6104"]},
        {**CAUSE, "error_codes": ["SV-PAY-2104", "SV-PAY-2104"]},
        {k: v for k, v in CAUSE.items() if k != "log_signature"},
    ],
)
def test_bad_causes_are_rejected(bad: dict) -> None:
    with pytest.raises(ValidationError):
        Cause.model_validate(bad)


def test_silent_cause_without_error_codes_is_allowed() -> None:
    assert Cause.model_validate({**CAUSE, "error_codes": []}).error_codes == []


@pytest.mark.parametrize("name", sorted(EXPORTS))
def test_committed_json_schema_is_up_to_date(name: str) -> None:
    committed = (SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8")
    assert committed == schema_json(EXPORTS[name]), "run `make schema` and commit the result"


def test_no_stale_schema_files() -> None:
    committed = {p.name for p in SCHEMA_DIR.glob("*.schema.json")}
    assert committed == {f"{name}.schema.json" for name in EXPORTS}


@pytest.mark.parametrize("bad_id", ["PAY-\u0663\u0660\u0661", "PAY-03"])
def test_ids_need_ascii_digits(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        Cause.model_validate({**CAUSE, "id": bad_id})


def test_citation_passage_starts_at_one() -> None:
    step = {"text": "Check", "citation": "RB-PAY-003#0"}
    with pytest.raises(ValidationError):
        TriageResult.model_validate({**RESULT, "steps": [step]})

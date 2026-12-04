"""Core typed contract shared by the simulator, baselines, RAG, agent, API and eval.

- :class:`ErrorCode`: one error code Saldovik can show, with its message template.
- :class:`Cause`: one entry in the cause catalogue.
- :class:`Case`: one support ticket with its error messages, log lines and ground truth.
- :class:`TriageResult`: what every triage system returns.

All models are strict: unknown fields are rejected, types are not coerced (``"0.5"`` or
``True`` is not a confidence) and instances are immutable.
Run ``python -m payroll_triage.schemas`` (or ``make schema``) to export JSON Schemas.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

CauseId = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,5}-[0-9]{3}$")]
"""Cause ID, e.g. ``PAY-003``: module prefix plus a three-digit number."""

Citation = Annotated[str, StringConstraints(pattern=r"^RB-[A-Z]{2,5}-[0-9]{3}#[1-9][0-9]*$")]
"""Citable knowledge-base passage, e.g. ``RB-PAY-003#2``: runbook ID plus passage number."""

ErrorCodeId = Annotated[str, StringConstraints(pattern=r"^SV-[A-Z]{3}-[1-5][0-9]{3}$")]
"""Saldovik error code, e.g. ``SV-BNK-3012``: module, class (1-5), number. See docs/app.md."""

Module = Literal["PAY", "TAX", "REG", "BNK", "EIN", "LED", "ACL"]
"""Module prefixes of the fictional app. See docs/app.md."""

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

Language = Literal["en", "fi"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def _check_unique(ids: list[str], what: str) -> None:
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate {what}")


class ErrorCode(_Strict):
    """One error code the app can show, defined once in the error-code registry."""

    code: ErrorCodeId
    message: NonEmptyStr = Field(
        description="Message shown to the user; the simulator fills the {placeholders}."
    )


class Cause(_Strict):
    """One root cause in the catalogue.

    The cause ID prefix must equal its module. Error codes may belong to another module: a cause
    often surfaces downstream. Several causes may share an error code; telling them apart is the
    triage task. A cause with no error codes fails silently and shows only in data or logs.
    """

    id: CauseId
    title: NonEmptyStr
    module: Module = Field(description="Module of the fictional app the cause lives in.")
    description: NonEmptyStr
    symptoms: list[NonEmptyStr] = Field(min_length=1, description="What a user or log would show.")
    error_codes: list[ErrorCodeId] = Field(
        default_factory=list, description="Error codes this cause can produce."
    )
    log_signature: NonEmptyStr = Field(
        description="Fragment of a log line that typically points to this cause."
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.id.split("-", 1)[0] != self.module:
            raise ValueError(f"cause id {self.id} must start with its module {self.module}")
        _check_unique(self.error_codes, "error_codes")
        return self


class Case(_Strict):
    """One support ticket with its context and ground truth.

    Ground truth is either one or more cause IDs (a ticket can show symptoms of two causes)
    or ``unknown=True`` when no catalogued cause applies. Never both.
    """

    id: NonEmptyStr
    language: Language
    subject: NonEmptyStr
    body: NonEmptyStr
    error_messages: list[NonEmptyStr] = Field(default_factory=list)
    log_lines: list[NonEmptyStr] = Field(default_factory=list)
    cause_ids: list[CauseId] = Field(default_factory=list)
    unknown: bool = False

    @model_validator(mode="after")
    def _ground_truth(self) -> Self:
        _check_unique(self.cause_ids, "cause_ids")
        if self.unknown and self.cause_ids:
            raise ValueError("a case is either unknown or has cause_ids, not both")
        if not self.unknown and not self.cause_ids:
            raise ValueError("a case needs cause_ids or unknown=True")
        return self


class RankedCause(_Strict):
    """One candidate cause with a confidence and the evidence behind it."""

    cause_id: CauseId
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[NonEmptyStr] = Field(
        min_length=1, description="Quotes or pointers into the ticket, errors, logs or tool output."
    )


class ChecklistStep(_Strict):
    """One diagnosis or fix step. Every step must cite a knowledge-base passage."""

    text: NonEmptyStr
    citation: Citation


class TriageResult(_Strict):
    """Output of every triage system.

    Either ranked causes (highest confidence first) with checklist steps, or an explicit
    ``unknown=True`` with a reason. Never both.
    """

    causes: list[RankedCause] = Field(default_factory=list)
    steps: list[ChecklistStep] = Field(default_factory=list)
    unknown: bool = False
    unknown_reason: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        _check_unique([c.cause_id for c in self.causes], "cause_id in causes")
        if self.unknown:
            if self.causes:
                raise ValueError("unknown=True cannot come with causes")
            if self.steps:
                raise ValueError("unknown=True cannot come with checklist steps")
            if self.unknown_reason is None:
                raise ValueError("unknown=True needs an unknown_reason")
            return self
        if self.unknown_reason is not None:
            raise ValueError("unknown_reason is only allowed with unknown=True")
        if not self.causes:
            raise ValueError("a result needs causes or unknown=True")
        if not self.steps:
            raise ValueError("a result with causes needs at least one checklist step")
        confidences = [c.confidence for c in self.causes]
        if confidences != sorted(confidences, reverse=True):
            raise ValueError("causes must be ranked by confidence, highest first")
        return self


EXPORTS: dict[str, type[BaseModel]] = {
    "error_code": ErrorCode,
    "cause": Cause,
    "case": Case,
    "triage_result": TriageResult,
}


def schema_json(model: type[BaseModel]) -> str:
    """Stable JSON Schema text for ``model``."""
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


def export(out_dir: Path) -> list[Path]:
    """Write one ``<name>.schema.json`` per exported model into ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in EXPORTS.items():
        path = out_dir / f"{name}.schema.json"
        path.write_text(schema_json(model), encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("schemas")
    for p in export(target):
        print(p)

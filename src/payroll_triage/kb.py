"""Load the knowledge base: one Markdown runbook per cause, split into citable passages.

A runbook file ``kb/runbooks/RB-<CAUSE>.md`` has YAML front matter (``id``, ``cause``,
``title``, ``error_codes``) and one ``## RB-<CAUSE>#<n> <heading>`` section per passage,
numbered from 1. The passage ID is what triage results cite (see ``schemas.Citation``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from payroll_triage.schemas import CauseId, Citation, ErrorCodeId, NonEmptyStr

KB_DIR = Path(__file__).resolve().parents[2] / "kb"
_H2_LINE = re.compile(r"^##(?:[ \t].*|$)", re.M)
_PASSAGE_HEADING = re.compile(r"^## (\S+) (\S.*)$")
_CITATION = TypeAdapter(Citation)


class KbError(ValueError):
    """A runbook file does not follow the format."""


class _FrontMatter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: NonEmptyStr
    cause: CauseId
    title: NonEmptyStr
    error_codes: list[ErrorCodeId] = Field(default_factory=list)


@dataclass(frozen=True)
class Passage:
    id: str
    heading: str
    text: str


@dataclass(frozen=True)
class Runbook:
    id: str
    cause: str
    title: str
    error_codes: tuple[str, ...]
    passages: tuple[Passage, ...]


def parse_runbook(path: Path) -> Runbook:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        raise KbError(f"{path.name}: missing front matter")
    front_text, body = text[4:].split("\n---\n", 1)
    try:
        raw_front = yaml.safe_load(front_text)
    except yaml.YAMLError as err:
        raise KbError(f"{path.name}: invalid YAML front matter: {err}") from err
    if not isinstance(raw_front, dict):
        raise KbError(f"{path.name}: front matter must be a mapping")
    try:
        front = _FrontMatter.model_validate(raw_front)
    except ValidationError as err:
        raise KbError(f"{path.name}: invalid front matter: {err}") from err

    rb_id = front.id
    if path.stem != rb_id:
        raise KbError(f"{path.name}: file name must equal id {rb_id!r}")
    if rb_id != f"RB-{front.cause}":
        raise KbError(f"{path.name}: id must be RB-<cause>")

    h2_matches = list(_H2_LINE.finditer(body))
    if not h2_matches:
        raise KbError(f"{path.name}: no passages")
    passages = []
    for n, m in enumerate(h2_matches, start=1):
        heading_match = _PASSAGE_HEADING.match(m.group(0))
        if not heading_match:
            raise KbError(f"{path.name}: malformed passage heading {m.group(0)!r}")
        pid = heading_match.group(1)
        if pid != f"{rb_id}#{n}":
            raise KbError(f"{path.name}: passage {pid} should be {rb_id}#{n}")
        try:
            _CITATION.validate_python(pid)
        except ValidationError as err:
            raise KbError(f"{path.name}: passage id {pid} is not citable") from err
        end = h2_matches[n].start() if n < len(h2_matches) else len(body)
        content = body[m.end() : end].strip()
        if not content:
            raise KbError(f"{path.name}: passage {pid} is empty")
        passages.append(Passage(id=pid, heading=heading_match.group(2).strip(), text=content))
    return Runbook(
        id=rb_id,
        cause=front.cause,
        title=front.title,
        error_codes=tuple(front.error_codes),
        passages=tuple(passages),
    )


def load_runbooks(kb_dir: Path = KB_DIR) -> dict[str, Runbook]:
    """All runbooks by ID."""
    return {rb.id: rb for rb in map(parse_runbook, sorted((kb_dir / "runbooks").glob("*.md")))}


def passages(runbooks: dict[str, Runbook]) -> dict[str, Passage]:
    """Every passage by its citable ID."""
    return {p.id: p for rb in runbooks.values() for p in rb.passages}

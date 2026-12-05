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
from pydantic import TypeAdapter, ValidationError

from payroll_triage.schemas import Citation

KB_DIR = Path(__file__).resolve().parents[2] / "kb"
_PASSAGE = re.compile(r"^## (\S+) (.+)$", re.M)
_CITATION = TypeAdapter(Citation)


class KbError(ValueError):
    """A runbook file does not follow the format."""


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
    front = yaml.safe_load(front_text)
    rb_id = front.get("id")
    if path.stem != rb_id:
        raise KbError(f"{path.name}: file name must equal id {rb_id!r}")
    if rb_id != f"RB-{front.get('cause')}":
        raise KbError(f"{path.name}: id must be RB-<cause>")

    matches = list(_PASSAGE.finditer(body))
    if not matches:
        raise KbError(f"{path.name}: no passages")
    passages = []
    for n, m in enumerate(matches, start=1):
        pid = m.group(1)
        if pid != f"{rb_id}#{n}":
            raise KbError(f"{path.name}: passage {pid} should be {rb_id}#{n}")
        try:
            _CITATION.validate_python(pid)
        except ValidationError as err:
            raise KbError(f"{path.name}: passage id {pid} is not citable") from err
        end = matches[n].start() if n < len(matches) else len(body)
        content = body[m.end() : end].strip()
        if not content:
            raise KbError(f"{path.name}: passage {pid} is empty")
        passages.append(Passage(id=pid, heading=m.group(2).strip(), text=content))
    return Runbook(
        id=rb_id,
        cause=front["cause"],
        title=front["title"],
        error_codes=tuple(front.get("error_codes") or ()),
        passages=tuple(passages),
    )


def load_runbooks(kb_dir: Path = KB_DIR) -> dict[str, Runbook]:
    """All runbooks by ID."""
    return {rb.id: rb for rb in map(parse_runbook, sorted((kb_dir / "runbooks").glob("*.md")))}


def passages(runbooks: dict[str, Runbook]) -> dict[str, Passage]:
    """Every passage by its citable ID."""
    return {p.id: p for rb in runbooks.values() for p in rb.passages}

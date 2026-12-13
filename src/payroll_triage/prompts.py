"""Versioned prompt templates stored under ``prompts/<name>.v<version>.md``.

Prompts live on disk with YAML front matter (``name``, ``version``, optional ``description``)
so callers never embed prompt strings inline in Python code and every model response records
the exact prompt version that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from string import Formatter

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from payroll_triage.schemas import NonEmptyStr

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


class PromptError(ValueError):
    """A prompt file is missing, malformed, or rendered with wrong variables."""


class _PromptFrontMatter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: NonEmptyStr
    version: int = Field(ge=1)
    description: NonEmptyStr | None = None


@dataclass(frozen=True)
class RenderedPrompt:
    """A rendered prompt paired with its stable version identifier (e.g. ``smoke@v1``)."""

    name: str
    version: int
    text: str

    @property
    def version_id(self) -> str:
        return f"{self.name}@v{self.version}"


@dataclass(frozen=True)
class PromptTemplate:
    """One versioned prompt template loaded from ``prompts/``."""

    name: str
    version: int
    description: str | None
    template: str

    @property
    def version_id(self) -> str:
        return f"{self.name}@v{self.version}"

    @property
    def variables(self) -> frozenset[str]:
        fields = set()
        for _, field_name, _, _ in Formatter().parse(self.template):
            if field_name is not None:
                if not field_name.isidentifier():
                    raise PromptError(f"{self.version_id}: unsupported placeholder {field_name!r}")
                fields.add(field_name)
        return frozenset(fields)

    def render(self, **kwargs: str) -> RenderedPrompt:
        expected = self.variables
        provided = set(kwargs)
        missing = sorted(expected - provided)
        extra = sorted(provided - expected)
        if missing or extra:
            parts = []
            if missing:
                parts.append(f"missing {missing}")
            if extra:
                parts.append(f"unexpected {extra}")
            raise PromptError(f"{self.version_id}: {', '.join(parts)}")
        return RenderedPrompt(
            name=self.name,
            version=self.version,
            text=self.template.format(**kwargs),
        )


def parse_prompt(path: Path) -> PromptTemplate:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        raise PromptError(f"{path.name}: missing front matter")
    front_text, body = text[4:].split("\n---\n", 1)
    try:
        raw = yaml.safe_load(front_text)
    except yaml.YAMLError as err:
        raise PromptError(f"{path.name}: invalid YAML front matter: {err}") from err
    if not isinstance(raw, dict):
        raise PromptError(f"{path.name}: front matter must be a mapping")
    try:
        front = _PromptFrontMatter.model_validate(raw)
    except ValidationError as err:
        raise PromptError(f"{path.name}: invalid front matter: {err}") from err
    expected_name = f"{front.name}.v{front.version}.md"
    if path.name != expected_name:
        raise PromptError(f"{path.name}: file name must equal {expected_name!r}")
    body = body.strip()
    if not body:
        raise PromptError(f"{path.name}: prompt body is empty")
    tpl = PromptTemplate(
        name=front.name,
        version=front.version,
        description=front.description,
        template=body,
    )
    _ = tpl.variables  # validate placeholders at load time
    return tpl


def load_prompt(name: str, version: int, prompts_dir: Path = PROMPTS_DIR) -> PromptTemplate:
    """Load ``prompts/<name>.v<version>.md``."""
    path = prompts_dir / f"{name}.v{version}.md"
    if not path.is_file():
        raise PromptError(f"prompt file not found: {path.name}")
    return parse_prompt(path)

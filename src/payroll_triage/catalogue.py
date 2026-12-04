"""Load the cause catalogue and the error-code registry from ``data/``.

``load_catalogue`` validates every entry through the schemas and checks the two files against
each other: IDs and codes are unique, every code a cause names is defined, and every defined
code is used by at least one cause.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from payroll_triage.schemas import Cause, ErrorCode

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class CatalogueError(ValueError):
    """The catalogue and the error-code registry do not fit together."""


@dataclass(frozen=True)
class Catalogue:
    causes: dict[str, Cause]
    error_codes: dict[str, ErrorCode]


def _load_list(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise CatalogueError(f"{path.name}: expected a list of entries")
    return data


def _index[T](items: list[T], key: str, what: str) -> dict[str, T]:
    out: dict[str, T] = {}
    for item in items:
        k = getattr(item, key)
        if k in out:
            raise CatalogueError(f"duplicate {what}: {k}")
        out[k] = item
    return out


def load_catalogue(data_dir: Path = DATA_DIR) -> Catalogue:
    codes = _index(
        [ErrorCode.model_validate(e) for e in _load_list(data_dir / "error_codes.yaml")],
        "code",
        "error code",
    )
    causes = _index(
        [Cause.model_validate(e) for e in _load_list(data_dir / "catalogue.yaml")],
        "id",
        "cause id",
    )
    used = {code for cause in causes.values() for code in cause.error_codes}
    if undefined := sorted(used - codes.keys()):
        raise CatalogueError(f"error codes used but not defined: {', '.join(undefined)}")
    if unused := sorted(codes.keys() - used):
        raise CatalogueError(f"error codes defined but used by no cause: {', '.join(unused)}")
    return Catalogue(causes=causes, error_codes=codes)

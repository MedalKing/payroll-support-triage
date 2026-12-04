import re
from collections import Counter
from pathlib import Path
from typing import get_args

import pytest

from payroll_triage.catalogue import CatalogueError, load_catalogue
from payroll_triage.schemas import Module

ROOT = Path(__file__).resolve().parents[1]
CAT = load_catalogue()


def test_catalogue_size_and_module_coverage() -> None:
    assert 30 <= len(CAT.causes) <= 40
    per_module = Counter(c.module for c in CAT.causes.values())
    assert set(per_module) == set(get_args(Module))
    assert min(per_module.values()) >= 3, per_module


def test_cause_with_error_codes_names_one_in_its_log_signature() -> None:
    for cause in CAT.causes.values():
        if cause.error_codes:
            assert any(code in cause.log_signature for code in cause.error_codes), cause.id


def test_codes_quoted_in_app_doc_exist() -> None:
    quoted = set(re.findall(r"SV-[A-Z]{3}-\d{4}", (ROOT / "docs" / "app.md").read_text()))
    assert quoted <= CAT.error_codes.keys()


def _write(tmp: Path, codes: str, causes: str) -> Path:
    (tmp / "error_codes.yaml").write_text(codes)
    (tmp / "catalogue.yaml").write_text(causes)
    return tmp


CODE = "- code: SV-PAY-2104\n  message: Locked.\n"
CAUSE = """- id: {id}
  title: T
  module: PAY
  description: D
  symptoms: [S]
  error_codes: [{code}]
  log_signature: code={code}
"""


@pytest.mark.parametrize(
    ("codes", "causes", "match"),
    [
        (CODE * 2, CAUSE.format(id="PAY-001", code="SV-PAY-2104"), "duplicate error code"),
        (
            CODE,
            CAUSE.format(id="PAY-001", code="SV-PAY-2104") * 2,
            "duplicate cause id",
        ),
        (CODE, CAUSE.format(id="PAY-001", code="SV-PAY-2105"), "not defined"),
        (
            CODE + "- code: SV-PAY-2105\n  message: Other.\n",
            CAUSE.format(id="PAY-001", code="SV-PAY-2104"),
            "used by no cause",
        ),
        ("{}", CAUSE.format(id="PAY-001", code="SV-PAY-2104"), "expected a list"),
    ],
)
def test_inconsistent_files_are_rejected(
    tmp_path: Path, codes: str, causes: str, match: str
) -> None:
    with pytest.raises(CatalogueError, match=match):
        load_catalogue(_write(tmp_path, codes, causes))

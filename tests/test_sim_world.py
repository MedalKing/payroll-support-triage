import json
import random
from datetime import date
from pathlib import Path

import pytest

from sim import ids
from sim.__main__ import main
from sim.world import build_world, get_run_context, identifiers, write_world

WORLD = build_world(seed=7)


def test_same_seed_gives_byte_identical_files(tmp_path: Path) -> None:
    a = write_world(build_world(seed=11), tmp_path / "a")
    b = write_world(build_world(seed=11), tmp_path / "b")
    assert [p.read_bytes() for p in a] == [p.read_bytes() for p in b]


def test_cli_writes_the_same_bytes_as_the_library(tmp_path: Path) -> None:
    assert main(["world", "--seed", "11", "--out", str(tmp_path / "cli")]) == 0
    lib = write_world(build_world(seed=11), tmp_path / "lib")
    for p in lib:
        assert (tmp_path / "cli" / p.name).read_bytes() == p.read_bytes()


def test_different_seed_gives_a_different_world() -> None:
    assert build_world(seed=8) != WORLD


def test_known_check_digit_examples() -> None:
    assert ids.hetu_is_valid("131052-308T")
    assert not ids.hetu_is_valid("131052-308U")
    assert ids.iban_is_valid("FI2112345600000785")
    assert not ids.iban_is_valid("FI2112345600000786")


def test_generated_identifiers_are_valid_and_synthetic() -> None:
    for e in WORLD["employees"]:
        assert ids.hetu_is_valid(e["personal_id"]), e["personal_id"]
        assert 900 <= int(e["personal_id"][7:10]) <= 999, "outside the 900-999 test range"
        assert ids.iban_is_valid(e["iban"]), e["iban"]
        assert e["email"].endswith(".example")
    for c in WORLD["companies"]:
        assert ids.business_id_is_valid(c["business_id"]), c["business_id"]
        assert ids.iban_is_valid(c["paying_iban"])


@pytest.mark.parametrize("female", [True, False])
def test_hetu_encodes_sex_and_century(female: bool) -> None:
    rng = random.Random(0)
    for born in (date(1999, 12, 31), date(2003, 1, 2)):
        code = ids.hetu(rng, born, female)
        assert ids.hetu_is_valid(code)
        assert code[6] == ("-" if born.year < 2000 else "A")
        assert (int(code[7:10]) % 2 == 0) == female


def test_identifier_export_covers_every_employee(tmp_path: Path) -> None:
    exported = json.loads(write_world(WORLD, tmp_path)[1].read_text(encoding="utf-8"))
    assert exported == identifiers(WORLD)
    for e in WORLD["employees"]:
        assert e["personal_id"] in exported["personal_id"]
        assert e["iban"] in exported["iban"]
        assert e["email"] in exported["email"]
        assert e["phone"] in exported["phone"]
        assert f"{e['first_name']} {e['last_name']}" in exported["full_name"]


def test_payslips_add_up() -> None:
    for run in WORLD["runs"]:
        for s in run["payslips"]:
            deductions = s["withholding_cents"] + s["pension_cents"] + s["unemployment_cents"]
            assert s["net_cents"] == s["gross_cash_cents"] - deductions
            assert s["net_cents"] > 0


def test_get_run_context() -> None:
    run_id = WORLD["runs"][0]["id"]
    ctx = get_run_context(run_id, WORLD)
    assert ctx["run"]["id"] == run_id
    assert ctx["company"]["id"] == ctx["run"]["company_id"]
    assert {e["id"] for e in ctx["employees"]} == {s["employee_id"] for s in ctx["run"]["payslips"]}
    with pytest.raises(KeyError):
        get_run_context("R-0000-2027-01", WORLD)

"""Seeded synthetic world: companies, employees, tax cards and payroll runs.

``build_world(seed)`` returns plain dicts and lists, so the world serialises to stable JSON.
``write_world`` stores it as ``world.json`` plus ``identifiers.json``: every personal
identifier generated, for the PII leakage test. ``get_run_context(run_id)`` reads one run back
with its company and employees, as the triage agent will.

Money is in integer cents. Rates are invented for the simulation, not real statutory rates.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sim import ids

YEAR = 2027
MONTHS = (1, 2, 3)

FIRST_NAMES_F = (
    "Aino", "Anni", "Eeva", "Elina", "Emilia", "Hanna", "Helmi", "Iida", "Johanna", "Katja",
    "Laura", "Linnea", "Maria", "Minna", "Noora", "Pia", "Riikka", "Sanna", "Tiina", "Venla",
)  # fmt: skip
FIRST_NAMES_M = (
    "Aleksi", "Antti", "Eetu", "Elias", "Henrik", "Jari", "Joni", "Juha", "Kalle", "Lauri",
    "Markus", "Mikko", "Niko", "Oskari", "Pekka", "Sami", "Teemu", "Tuomas", "Ville", "Onni",
)  # fmt: skip
LAST_NAMES = (
    "Aaltonen", "Heikkinen", "Hiltunen", "Holmberg", "Hämäläinen", "Karjalainen", "Koivisto",
    "Korhonen", "Laaksonen", "Lehtonen", "Lindqvist", "Mattila", "Miettinen", "Mäkelä",
    "Niemi", "Nurmi", "Ojala", "Peltonen", "Rantanen", "Salminen", "Sjöberg", "Toivonen",
    "Turunen", "Virtanen",
)  # fmt: skip
COMPANY_STEMS = ("Kaarna", "Lumivaara", "Pohjanranta", "Revontie", "Tuulikallio", "Hirvisaari")
COMPANY_TRADES = ("Logistiikka", "Rakenne", "Hoivapalvelut", "Tekniikka", "Kuljetus", "Ravintolat")

# Pay types of the fictional app. ``kind``: salary, hourly, overtime or benefit.
PAY_TYPES: dict[str, dict[str, str]] = {
    "1000": {"name": "Monthly salary", "kind": "salary"},
    "1100": {"name": "Hourly wage", "kind": "hourly"},
    "1200": {"name": "Overtime 50%", "kind": "overtime"},
    "3100": {"name": "Meal benefit", "kind": "benefit"},
    "3200": {"name": "Phone benefit", "kind": "benefit"},
}
PENSION_RATE = 0.07  # invented employee pension contribution
UNEMPLOYMENT_RATE = 0.01  # invented employee unemployment contribution
DEFAULT_WITHHOLDING = 0.60  # rate used when no tax card is on file


def _slug(text: str) -> str:
    table = str.maketrans({"ä": "a", "ö": "o", "å": "a", " ": "-"})
    return text.lower().translate(table)


def _pay_date(year: int, month: int) -> date:
    """15th of the month, moved back to Friday if it falls on a weekend."""
    d = date(year, month, 15)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _employee(rng: random.Random, company: dict[str, Any], number: int) -> dict[str, Any]:
    female = rng.random() < 0.5
    first = rng.choice(FIRST_NAMES_F if female else FIRST_NAMES_M)
    last = rng.choice(LAST_NAMES)
    born = date(rng.randrange(1962, 2005), rng.randrange(1, 13), rng.randrange(1, 29))
    hourly = rng.random() < 0.35
    base_rate = round(rng.uniform(8.0, 32.0), 1)
    return {
        "id": f"E-{company['id'][2:]}-{number:03d}",
        "company_id": company["id"],
        "first_name": first,
        "last_name": last,
        "personal_id": ids.hetu(rng, born, female),
        "email": f"{_slug(first)}.{_slug(last)}{number}@{company['domain']}",
        "phone": ids.phone(rng),
        "iban": ids.iban(rng),
        "pay_basis": "hourly" if hourly else "monthly",
        "monthly_salary_cents": 0 if hourly else rng.randrange(2400, 6200) * 100,
        "hourly_wage_cents": rng.randrange(1500, 3200) if hourly else 0,
        "benefits": sorted(rng.sample(("3100", "3200"), k=rng.randrange(0, 3))),
        "tax_card": {
            "year": YEAR,
            "base_rate": base_rate,
            "additional_rate": round(base_rate + rng.uniform(8.0, 18.0), 1),
            "income_limit_cents": rng.randrange(30000, 80000) * 100,
        },
    }


def _rows(rng: random.Random, emp: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    if emp["pay_basis"] == "monthly":
        rows.append(
            {"pay_type": "1000", "quantity": 1, "amount_cents": emp["monthly_salary_cents"]}
        )
    else:
        hours = rng.randrange(60, 165)
        rows.append(
            {
                "pay_type": "1100",
                "quantity": hours,
                "amount_cents": hours * emp["hourly_wage_cents"],
            }
        )
    if rng.random() < 0.2:
        hours = rng.randrange(2, 16)
        hourly = emp["hourly_wage_cents"] or emp["monthly_salary_cents"] // 160
        rows.append(
            {"pay_type": "1200", "quantity": hours, "amount_cents": hours * hourly * 3 // 2}
        )
    benefit_values = {"3100": 13000, "3200": 2000}
    rows.extend(
        {"pay_type": b, "quantity": 1, "amount_cents": benefit_values[b]} for b in emp["benefits"]
    )
    return rows


def _payslip(emp: dict[str, Any], rows: list[dict[str, Any]], ytd_cents: int) -> dict[str, Any]:
    cash = sum(r["amount_cents"] for r in rows if PAY_TYPES[r["pay_type"]]["kind"] != "benefit")
    taxable = sum(r["amount_cents"] for r in rows)
    card = emp["tax_card"]
    below = max(0, min(taxable, card["income_limit_cents"] - ytd_cents))
    above = taxable - below
    withholding = round(below * card["base_rate"] / 100 + above * card["additional_rate"] / 100)
    pension = round(cash * PENSION_RATE)
    unemployment = round(cash * UNEMPLOYMENT_RATE)
    return {
        "employee_id": emp["id"],
        "rows": rows,
        "gross_cash_cents": cash,
        "taxable_cents": taxable,
        "withholding_cents": withholding,
        "pension_cents": pension,
        "unemployment_cents": unemployment,
        "net_cents": cash - withholding - pension - unemployment,
        "iban": emp["iban"],
    }


def build_world(seed: int, n_companies: int = 4) -> dict[str, Any]:
    rng = random.Random(seed)
    stems = rng.sample(COMPANY_STEMS, n_companies)
    companies, employees, runs = [], [], []
    for c, stem in enumerate(stems, start=1):
        trade = rng.choice(COMPANY_TRADES)
        company = {
            "id": f"C-{1000 + c * 37}",
            "name": f"{stem} {trade} Oy",
            "business_id": ids.business_id(rng),
            "domain": f"{_slug(stem)}.example",
            "paying_iban": ids.iban(rng),
        }
        companies.append(company)
        staff = [_employee(rng, company, n) for n in range(1, rng.randrange(8, 31))]
        employees.extend(staff)
        ytd = {e["id"]: 0 for e in staff}
        for month in MONTHS:
            period = f"{YEAR}-{month:02d}"
            slips = []
            for emp in staff:
                slip = _payslip(emp, _rows(rng, emp), ytd[emp["id"]])
                ytd[emp["id"]] += slip["taxable_cents"]
                slips.append(slip)
            runs.append(
                {
                    "id": f"R-{company['id'][2:]}-{period}",
                    "company_id": company["id"],
                    "period": period,
                    "pay_date": _pay_date(YEAR, month).isoformat(),
                    "status": "PAID",
                    "payslips": slips,
                }
            )
    return {
        "seed": seed,
        "pay_types": PAY_TYPES,
        "companies": companies,
        "employees": employees,
        "runs": runs,
    }


def identifiers(world: dict[str, Any]) -> dict[str, list[str]]:
    """Every personal identifier in the world, by kind, sorted. Input to the leakage test."""
    emps = world["employees"]
    return {
        "personal_id": sorted({e["personal_id"] for e in emps}),
        "iban": sorted({e["iban"] for e in emps}),
        "email": sorted({e["email"] for e in emps}),
        "phone": sorted({e["phone"] for e in emps}),
        "full_name": sorted({f"{e['first_name']} {e['last_name']}" for e in emps}),
    }


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def write_world(world: dict[str, Any], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / "world.json", out_dir / "identifiers.json"]
    paths[0].write_text(_dump(world), encoding="utf-8")
    paths[1].write_text(_dump(identifiers(world)), encoding="utf-8")
    return paths


def load_world(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def get_run_context(run_id: str, world: dict[str, Any]) -> dict[str, Any]:
    """One run with its company and the employees paid in it. ``KeyError`` if unknown."""
    run = next((r for r in world["runs"] if r["id"] == run_id), None)
    if run is None:
        raise KeyError(run_id)
    paid = {s["employee_id"] for s in run["payslips"]}
    return {
        "run": run,
        "company": next(c for c in world["companies"] if c["id"] == run["company_id"]),
        "employees": [e for e in world["employees"] if e["id"] in paid],
        "pay_types": world["pay_types"],
    }

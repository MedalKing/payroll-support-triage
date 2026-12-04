"""Simulator part 2: inject a catalogued fault into a synthetic run and write a support case.

For each case we pick a cause, a run from the world and an affected employee, then emit:

- the user-facing error messages of the cause's error codes, with placeholders filled in;
- log lines: a few normal lines from the same run, plus the cause's log signature rendered
  as a full log line in the format of docs/app.md;
- a plain template ticket in English (#16 rewrites tickets with an LLM).

Ground truth is the injected cause ID. Everything is driven by the catalogue data, so a new
cause needs no code here.
"""

from __future__ import annotations

import random
import re
from datetime import date, datetime, timedelta
from typing import Any

from payroll_triage.catalogue import Catalogue
from payroll_triage.schemas import Case, Cause
from sim import ids

_OPEN_KEY = re.compile(r"(\w+)(?:=|<|>)(\S*)?(?=\s|$)")

NORMAL_LINES = {
    "PAY": ("action=calculate status=OK employees={n}", "action=approve status=OK"),
    "TAX": ("fetch status=200 updated={n}", "card_source=file rows={n}"),
    "REG": ("report status=ACCEPTED count={n}", "report status=SENT count={n}"),
    "BNK": ("batch status=SENT payments={n}", "batch status=ACCEPTED payments={n}"),
    "EIN": ("inbox received={n}", "invoice status=APPROVED"),
    "LED": ("journal=payroll status=POSTED", "journal=purchases status=POSTED"),
    "ACL": ("signin status=OK", "role_check status=OK"),
}


def _value_for(key: str, op: str, ctx: dict[str, Any]) -> str:
    """A plausible value for a ``key=`` / ``key<`` / ``key>`` fragment in a log signature.

    For dates, ``<`` means a date before the pay date and ``>`` one after it.
    """
    if key.endswith(("_to", "_from", "_date")) or "valid" in key:
        return {"<": ctx["earlier_date"], ">": ctx["later_date"]}.get(op, ctx["date"])
    if key == "diff_abs":
        return ctx["diff"]
    if key.endswith("_by"):
        return ctx["user"]
    if key.endswith("_of"):
        return ctx["invoice"].replace("INV", "INV-PREV")
    return str(ctx["n"])


def render_signature(signature: str, ctx: dict[str, Any]) -> str:
    """Turn a catalogue log signature into concrete ``key=value`` pairs.

    Complete pairs (``status=DRAFT``) are kept. Open ones (``duplicate_of=``) and comparisons
    (``access_valid_to<``, ``diff_abs<0.05``) get a value from the context.
    """

    def fill(m: re.Match[str]) -> str:
        key, rest = m.group(1), m.group(2) or ""
        op = m.group(0)[len(key)]
        if op == "=" and rest:
            return m.group(0)
        return f"{key}={_value_for(key, op, ctx)}"

    return _OPEN_KEY.sub(fill, signature)


def _context(rng: random.Random, world: dict[str, Any], cause: Cause) -> dict[str, Any]:
    run = rng.choice(world["runs"])
    company = next(c for c in world["companies"] if c["id"] == run["company_id"])
    slip = rng.choice(run["payslips"])
    emp = next(e for e in world["employees"] if e["id"] == slip["employee_id"])
    pay_date = date.fromisoformat(run["pay_date"])
    total = len(run["payslips"])
    when = datetime(pay_date.year, pay_date.month, pay_date.day, 8) - timedelta(
        days=rng.randrange(0, 4), minutes=rng.randrange(0, 600)
    )
    compact = run["period"].replace("-", "")
    line_sum = rng.randrange(10000, 900000)
    diff = rng.choice((1, 2, 3))
    return {
        "cause": cause,
        "run": run,
        "company_obj": company,
        "employee_obj": emp,
        "when": when,
        "corr": f"{rng.getrandbits(32):08x}",
        "employee": emp["id"].rsplit("-", 1)[1],
        "company": company["id"],
        "period": run["period"],
        "date": pay_date.isoformat(),
        "earlier_date": (pay_date - timedelta(days=rng.randrange(1, 40))).isoformat(),
        "later_date": (pay_date + timedelta(days=rng.randrange(1, 40))).isoformat(),
        "year": pay_date.year,
        "n": rng.randrange(1, min(4, total)),
        "total": total,
        "row": rng.randrange(2, 200),
        "paytype": rng.choice(sorted(world["pay_types"])),
        "seconds": 120,
        "report": f"ER-{compact}-{rng.randrange(1000, 9999)}",
        "batch": f"B-{pay_date:%Y%m%d}-{rng.randrange(1, 4):02d}",
        "invoice": f"INV{rng.randrange(10000, 99999)}",
        "business_id": ids.business_id(rng),
        "supplier": f"S-{rng.randrange(100, 999)}",
        "address": f"0037{company['business_id'].replace('-', '')}",
        "line_sum": f"{line_sum / 100:.2f}",
        "invoice_total": f"{(line_sum + diff) / 100:.2f}",
        "diff": f"{diff / 100:.2f}",
        "amount": "0.01",
        "journal": f"J-{compact}-{rng.randrange(10, 99)}",
        "vat_code": f"V{rng.randrange(10, 30)}",
        "user": f"U-{rng.randrange(100, 999)}",
        "time": f"{when:%H:%M}",
    }


def _log_line(ctx: dict[str, Any], minutes: int, level: str, module: str, body: str) -> str:
    ts = ctx["when"] + timedelta(minutes=minutes)
    return (
        f"{ts:%Y-%m-%dT%H:%M:%SZ} {level} [{module}] run={ctx['run']['id']} "
        f"company={ctx['company']} corr={ctx['corr']} {body}"
    )


def inject(
    rng: random.Random, world: dict[str, Any], catalogue: Catalogue, cause: Cause
) -> dict[str, Any]:
    """Messages and log lines for one occurrence of ``cause``, plus the context used."""
    ctx = _context(rng, world, cause)
    messages = [catalogue.error_codes[c].message.format_map(ctx) for c in cause.error_codes]

    lines = []
    for i, module in enumerate(rng.sample(sorted(NORMAL_LINES), 3)):
        lines.append(
            _log_line(ctx, i, "INFO", module, rng.choice(NORMAL_LINES[module]).format_map(ctx))
        )
    sig = render_signature(cause.log_signature, ctx)
    module, _, body = sig.partition("] ")
    level = "ERROR" if cause.error_codes else "WARN"
    if cause.error_codes:
        code = next((c for c in cause.error_codes if c in sig), cause.error_codes[0])
        body += f' msg="{catalogue.error_codes[code].message.format_map(ctx)}"'
    lines.append(_log_line(ctx, 5, level, module.lstrip("["), body))
    return {"error_messages": messages, "log_lines": lines, "context": ctx}


def _ticket(rng: random.Random, cause: Cause, ctx: dict[str, Any]) -> tuple[str, str]:
    emp = ctx["employee_obj"]
    symptom = rng.choice(cause.symptoms)
    body = [
        "Hello,",
        "",
        f"{symptom}. This is for {ctx['company_obj']['name']}, pay run {ctx['period']}.",
    ]
    if rng.random() < 0.5:
        body.append(f"It concerns at least {emp['first_name']} {emp['last_name']}.")
    others = [s for s in cause.symptoms if s != symptom]
    if others and rng.random() < 0.5:
        body.append(f"Also: {others[0].lower()}.")
    body += ["", "Can you help?"]
    return symptom, "\n".join(body)


def generate_cases(world: dict[str, Any], catalogue: Catalogue, n: int, seed: int) -> list[Case]:
    """``n`` single-cause cases. Every cause appears once before any appears twice."""
    rng = random.Random(seed)
    causes = sorted(catalogue.causes.values(), key=lambda c: c.id)
    order: list[Cause] = []
    while len(order) < n:
        batch = causes[:]
        rng.shuffle(batch)
        order.extend(batch)
    cases = []
    for i, cause in enumerate(order[:n], start=1):
        injected = inject(rng, world, catalogue, cause)
        subject, body = _ticket(rng, cause, injected["context"])
        cases.append(
            Case(
                id=f"sim-{seed}-{i:05d}",
                language="en",
                subject=subject,
                body=body,
                error_messages=injected["error_messages"],
                log_lines=injected["log_lines"],
                cause_ids=[cause.id],
            )
        )
    return cases

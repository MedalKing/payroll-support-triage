"""Separate dev-only anomalies. Frozen split and catalogue stay unchanged."""

import json
from pathlib import Path

from payroll_triage.anomalies import check_run_anomalies
from payroll_triage.llm import LLMClient
from payroll_triage.reasoning import Trace, diagnose
from payroll_triage.retrieval import Index
from payroll_triage.systems import Ticket
from sim.world import build_world


def cases():
    world = build_world(7)
    for run in world["runs"][:3]:
        salary = [
            (i, r)
            for i, s in enumerate(run["payslips"], 1)
            for r in s["rows"]
            if r["pay_type"] == "1000"
        ]
        slip, row = salary[0]
        row["amount_cents"] *= 10
        ticket = Ticket(
            subject="Unexpected salary spike",
            body="A salary looks unusually high. "
            "Check for outliers in this run. Is there a catalogued fault?",
            log_lines=["run=" + run["id"]],
        )
        yield world, run, slip, ticket


if __name__ == "__main__":
    client = LLMClient(profile="hosted")
    rows = []
    for world, run, slip, ticket in cases():
        flags = check_run_anomalies(run)
        for enabled in (False, True):
            trace = Trace()
            answer = diagnose(
                ticket, Index(), client, trace, agent=True, anomalies=enabled, simulator=world
            )
            rows.append(
                dict(
                    run=run["id"],
                    enabled=enabled,
                    injected=slip,
                    flags=flags.model_dump(),
                    calls=trace.calls,
                    unknown=answer.unknown,
                    failed=trace.failed,
                )
            )
    Path("results/anomalies.json").write_text(json.dumps(rows, indent=2) + "\n")

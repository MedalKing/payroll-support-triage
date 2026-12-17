"""Small hand-written probes outside eval-v1. No fitting or network calls."""

from payroll_triage.retrieval import Index
from payroll_triage.systems import Ticket, rules

# Scenario, expected cause (None means out of scope), description, log.
PROBES = [
    (
        "missing",
        "BNK-003",
        "One employee has no bank account and was left out of the payment batch.",
        "",
    ),
    (
        "missing",
        "LED-001",
        "The journal stopped. The new pay type has an empty ledger account.",
        "",
    ),
    (
        "unseen",
        "BNK-003",
        "A payment was skipped because the employee bank account is blank.",
        "SV-BNK-5999",
    ),
    (
        "unseen",
        "LED-001",
        "No ledger account is set on this pay type. Payroll posting failed.",
        "SV-LED-5999",
    ),
    (
        "stale",
        "LED-001",
        "Banking is fixed. Today's journal failed on a pay type with no ledger account.",
        "Yesterday SV-BNK-1004",
    ),
    (
        "stale",
        "BNK-003",
        "Posting succeeded. An employee without a bank account is absent from the batch.",
        "Last month SV-LED-4002",
    ),
    (
        "unrelated",
        None,
        "Could we change the dashboard colours? Old alert attached by mistake.",
        "SV-BNK-1004",
    ),
    (
        "unrelated",
        None,
        "Can I export my avatar? This resolved error is in my signature.",
        "SV-LED-4002",
    ),
]


def probe():
    index = Index()
    for scenario, truth, body, log in PROBES:
        ticket = Ticket(subject="Support", body=body, log_lines=[log] if log else [])
        answer = rules(ticket)
        prediction = None if answer.unknown else answer.causes[0].cause_id
        hits = [p.id.split("#")[0][3:] for p in index.search(ticket.text())]
        yield scenario, truth, prediction, hits


if __name__ == "__main__":
    for scenario, truth, prediction, hits in probe():
        print(scenario, "expected", truth, "rules", prediction, "BM25 top five", hits)

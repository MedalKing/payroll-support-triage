"""Blind dev checklist ratings, one row per sampled step."""

import csv
import random
import re
from pathlib import Path

from sklearn.metrics import accuracy_score, cohen_kappa_score

from payroll_triage.evaluation import grade, load_eval_split, model_steps, replay_client, run
from payroll_triage.kb import passages
from payroll_triage.systems import Ticket, books

# Literal simulator identifiers, ISO dates/periods and three- or four-digit numbers.
DETAIL = re.compile(r"\b(?:[A-Z]+(?:-[A-Z]+)*-?\d+(?:-\d+)*|\d{4}-\d{2}(?:-\d{2})?|\d{3,4})\b")


def detail_audit(data, tickets):
    """Count sampled steps containing details absent from the passage, then check the ticket."""
    checked = missing = 0
    for key, (step, passage, _) in data.items():
        details = set(DETAIL.findall(step)) - set(DETAIL.findall(passage))
        if details:
            checked += 1
            missing += bool(details - set(DETAIL.findall(tickets[key].text())))
    return checked, missing


def sample(records):
    kb = passages(books())
    candidates = [r for r in records if r["votes"]]
    return {
        r["id"]: (
            model_steps(r)[0]["text"],
            kb[model_steps(r)[0]["citation"]].text,
            r["votes"][0],
        )
        for r in random.Random(42).sample(candidates, 30)
    }


def agreement(data, ratings):
    if set(data) != set(ratings) or any(v not in ("0", "1") for v in ratings.values()):
        raise ValueError("Rate each of the 30 rows with 0 or 1.")
    truth = [int(ratings[key]) for key in data]
    judge = [int(row[2]) for row in data.values()]
    return accuracy_score(truth, judge), cohen_kappa_score(truth, judge)


if __name__ == "__main__":
    path = Path("results/ratings.csv")
    client = replay_client()
    records = run("rag", load_eval_split("dev"), client=client)
    grade(client, records)
    data = sample(records)
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != len(data) or any(
        data.get(r["case"], ())[:2] != (r["step"], r["passage"]) for r in rows
    ):
        raise ValueError("Rating sheet does not match the sampled steps")
    accuracy, kappa = agreement(data, {r["case"]: r["supported"] for r in rows})
    print(f"Accuracy {accuracy:.3f}, Cohen's kappa {kappa:.3f}")
    tickets = {r.case.id: Ticket.from_case(r.case) for r in load_eval_split("dev")}
    checked, missing = detail_audit(data, tickets)
    print(f"Steps with extra details: {checked}, absent from ticket: {missing}")

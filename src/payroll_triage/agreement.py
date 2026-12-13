"""Blind dev checklist ratings, one row per sampled step."""

import csv
import random
from pathlib import Path

from sklearn.metrics import accuracy_score, cohen_kappa_score

from payroll_triage.evaluation import grade, load_eval_split, replay_client, run
from payroll_triage.kb import passages
from payroll_triage.systems import books


def sample(records):
    kb = passages(books())
    candidates = [r for r in records if r["votes"]]
    return {
        r["id"]: (
            r["result"]["steps"][0]["text"],
            kb[r["result"]["steps"][0]["citation"]].text,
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
    if not path.exists():
        with path.open("x", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["case", "supported", "step", "passage"])
            writer.writerows((k, "", s, p) for k, (s, p, _) in data.items())
    else:
        with path.open(newline="") as f:
            rows = list(csv.DictReader(f))
        if len(rows) != 30 or any(data[r["case"]][:2] != (r["step"], r["passage"]) for r in rows):
            raise ValueError("Rating sheet does not match the sampled steps")
        accuracy, kappa = agreement(data, {r["case"]: r["supported"] for r in rows})
        print(f"Accuracy {accuracy:.3f}, Cohen's kappa {kappa:.3f}")

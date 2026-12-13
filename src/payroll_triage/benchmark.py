"""Compare runbook recall on known dev cases only."""

from payroll_triage.llm import LLMClient
from payroll_triage.retrieval import Index
from payroll_triage.systems import Ticket, load_eval_split


def recall(index, transform=lambda lines: lines):
    scores = []
    for row in load_eval_split("dev"):
        if row.case.unknown:
            continue
        ticket = Ticket.from_case(row.case)
        ticket.log_lines = transform(ticket.log_lines)
        found = {p.id.split("#")[0][3:] for p in index.search(ticket.text())}
        scores.append(len(found.intersection(row.case.cause_ids)) / len(row.case.cause_ids))
    return sum(scores) / len(scores)


if __name__ == "__main__":
    print("bm25", recall(Index()), flush=True)
    print("hybrid", recall(Index(LLMClient())), flush=True)

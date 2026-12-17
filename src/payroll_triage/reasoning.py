"""Single-call retrieval and bounded, read-only tool use."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import StrictBool, TypeAdapter, ValidationError

from payroll_triage.kb import passages
from payroll_triage.llm import Message, TicketBudgetExceededError
from payroll_triage.privacy import redact
from payroll_triage.prompts import load_prompt
from payroll_triage.schemas import ChecklistStep, TriageResult
from payroll_triage.systems import books, unknown
from payroll_triage.tools import ANOMALY, DEFS, CodeInfo, Hit, Hits, execute, search

THRESHOLD = json.loads((Path(__file__).resolve().parents[2] / "config/triage.json").read_text())[
    "threshold"
]


@dataclass
class Trace:
    calls: list[str] = field(default_factory=list)
    retrieved: list[str] = field(default_factory=list)
    cost: float = 0
    failed: bool = False
    cached: int = 0
    requests: int = 0
    replaced_steps: list[ChecklistStep] = field(default_factory=list)

    def fail(self, reason):
        self.failed = True
        return unknown(reason)


def align_steps(answer, trace):
    """Keep the original model steps for evaluation only."""
    if answer.unknown:
        return answer
    primary = answer.causes[0].cause_id
    cited = {s.citation.split("#")[0][3:] for s in answer.steps}
    if primary in cited and cited <= {c.cause_id for c in answer.causes}:
        return answer
    trace.replaced_steps = answer.steps
    check = books()["RB-" + primary].passages[1]
    trace.retrieved.append(check.id)
    return answer.model_copy(update={"steps": [ChecklistStep(citation=check.id, text=check.text)]})


def diagnose(
    ticket,
    index,
    client,
    trace,
    *,
    agent=False,
    limit=5,
    cap=0.03,
    retrieval=True,
    anomalies=False,
    simulator=None,
):
    mode = "Use the provided passages."
    if agent:
        mode = "Call search_kb before diagnosing. Use at most two rounds of tools."
    tools = DEFS
    if not retrieval:
        tools = [t for t in DEFS if t.name != "search_kb"]
        mode = "Search disabled. Use lookup_error_code for exact matches and their checks."
    if anomalies and agent:
        tools = [*tools, ANOMALY]
        mode += " For unusual amounts call check_run_anomalies. Flags alone do not prove a cause."
    system = load_prompt("triage", 1).render(mode=mode)
    history = [Message(role="user", content=ticket.model_dump_json())]
    if not agent and retrieval:
        hits = search(index, ticket.text())
        trace.retrieved.extend(h.citation for h in hits.hits)
        history[0] = Message(
            role="user", content=history[0].content + "\n" + hits.model_dump_json()
        )
    repaired = False
    for step in range(limit if agent else 2):
        try:
            response = client.chat(
                "triage",
                system=system,
                history=history,
                tools=tools if agent and step < limit - 1 and not repaired else (),
                remaining_usd=cap - trace.cost,
            )
        except TicketBudgetExceededError:
            return trace.fail("Ticket budget reached.")
        trace.cost += response.cost_usd
        trace.requests += 1
        trace.cached += int(response.cached)
        if response.refused:
            return trace.fail("Model refused.")
        if agent and response.tool_calls:
            history.append(
                Message(role="assistant", content=response.text, tool_calls=response.tool_calls)
            )
            if len(response.tool_calls) > 5:
                return trace.fail("Too many tool calls.")
            for call in response.tool_calls:
                result = execute(call, index, ticket, simulator=simulator, anomalies=anomalies)
                if not retrieval and isinstance(result, CodeInfo):
                    result = Hits(
                        hits=[
                            Hit(citation=p.id, text=p.text)
                            for cid in result.causes
                            for p in books()["RB-" + cid].passages[1:2]
                        ]
                    )
                trace.calls.append(call.name if result else "invalid")
                if isinstance(result, Hits):
                    trace.retrieved.extend(h.citation for h in result.hits)
                history.append(
                    Message(
                        role="tool",
                        tool_call_id=call.id,
                        content=redact(result.model_dump_json()) if result else "Invalid request",
                    )
                )
            continue
        try:
            answer = TriageResult.model_validate_json(response.text)
            allowed = {pid.split("#")[0][3:] for pid in trace.retrieved}
            if all(s.citation in trace.retrieved for s in answer.steps) and all(
                c.cause_id in allowed for c in answer.causes
            ):
                if answer.causes and answer.causes[0].confidence < THRESHOLD:
                    return unknown("Below confidence threshold.")
                return align_steps(answer, trace)
        except ValidationError:
            pass
        if repaired:
            break
        repaired = True
        history.extend(
            [
                Message(role="assistant", content=response.text or "Invalid"),
                Message(
                    role="user", content="Repair the JSON. Use only retrieved causes and citations."
                ),
            ]
        )
    return trace.fail("No valid grounded response within the step limit.")


def judge(client, steps):
    kb = passages(books())
    pairs = [dict(step=s.text, passage=kb[s.citation].text) for s in steps]
    if not pairs:
        return [], 0
    prompt = load_prompt("judge", 1).render(pairs=json.dumps(pairs, ensure_ascii=False))
    response = client.chat("judge", prompt, max_tokens=2048)
    votes = TypeAdapter(list[StrictBool]).validate_json(response.text)
    if len(votes) != len(steps):
        raise ValueError("Wrong number of judge votes")
    return votes, response.cost_usd

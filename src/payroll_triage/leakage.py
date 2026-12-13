"""Exercise the actual client boundary against a recording provider, with no network."""

from pathlib import Path
from tempfile import TemporaryDirectory

from payroll_triage.llm import DiskCache, LLMClient, Message, ProviderChatResult, ToolCall, Usage
from payroll_triage.reasoning import Trace, diagnose, judge
from payroll_triage.retrieval import Index
from payroll_triage.systems import Ticket, rules
from sim.world import build_world, identifiers


class Recorder:
    def __init__(self):
        self.payloads = []

    def complete(self, *, messages, tools, system, **_):
        self.payloads.append(
            "\n".join(
                [
                    system or "",
                    *(m.model_dump_json() for m in messages),
                    *(t.model_dump_json() for t in tools),
                ]
            )
        )
        calls = []
        text = '{"unknown":true,"unknown_reason":"fixture"}'
        if tools and len(messages) == 1:
            calls = [ToolCall(id="call", name="search_kb", input={"query": "SV-BNK-1004"})]
        if not system:
            text = "[true]"
        return ProviderChatResult(
            text=text,
            tool_calls=calls,
            stop_reason="end_turn",
            usage=Usage(input_tokens=1, output_tokens=1),
        )


def audit(rows, *, raw_control=False):
    ids = [v for group in identifiers(build_world(7)).values() for v in group]
    recorder = Recorder()
    index = Index()
    with TemporaryDirectory() as tmp:
        client = LLMClient(profile="local", cache=DiskCache(Path(tmp)), chat_provider=recorder)
        for i, row in enumerate(rows):
            ticket = Ticket.from_case(row.case)
            ticket.body += "\n" + "\n".join(ids[i :: len(rows)])
            if raw_control:
                # The unmasked control can only reach the in-memory recorder.
                recorder.complete(
                    messages=[Message(role="user", content=ticket.model_dump_json())],
                    system=None,
                    tools=[],
                )
                continue
            for agent in (False, True):
                diagnose(ticket, index, client, Trace(), agent=agent)
            result = rules(ticket)
            if result.steps:
                step = result.steps[0].model_copy(update={"text": ticket.body})
                judge(client, [step])
    if not raw_control and len(recorder.payloads) < 3 * len(rows):
        raise RuntimeError("Missing recorded prompts")
    payload = "\n".join(recorder.payloads).casefold()
    return sum(value.casefold() in payload for value in ids)

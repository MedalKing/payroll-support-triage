"""Read-only, ticket-scoped tools for the synthetic simulator."""

from functools import cache

from pydantic import BaseModel, ConfigDict, ValidationError

from payroll_triage.anomalies import check_run_anomalies
from payroll_triage.llm import ToolDef
from payroll_triage.privacy import redact
from payroll_triage.schemas import CauseId, Citation, ErrorCodeId, NonEmptyStr
from payroll_triage.systems import catalogue
from sim.world import build_world, get_run_context


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=1000)


class Lookup(Args):
    code: ErrorCodeId


class Search(Args):
    query: NonEmptyStr


class Context(Args):
    run_id: NonEmptyStr


class CodeInfo(BaseModel):
    message: str
    causes: list[CauseId]


class Hit(BaseModel):
    citation: Citation
    text: str


class Hits(BaseModel):
    hits: list[Hit]


class Summary(BaseModel):
    period: str
    status: str
    employees: int


TOOLS = {
    "lookup_error_code": (Lookup, "List candidate causes for a Saldovik code."),
    "search_kb": (Search, "Retrieve citable passages using symptoms and exact error codes."),
    "get_run_context": (Context, "Summarize a simulator run ID from the ticket logs."),
}
DEFS = [
    ToolDef(name=name, description=doc, input_schema=model.model_json_schema())
    for name, (model, doc) in TOOLS.items()
]
ANOMALY = ToolDef(
    name="check_run_anomalies",
    description="Flag unusual pay components by run ID.",
    input_schema=Context.model_json_schema(),
)
world = cache(lambda: build_world(7))


def search(index, query):
    return Hits(hits=[Hit(citation=p.id, text=p.text) for p in index.search(query)])


def execute(call, index, ticket, *, simulator=None, anomalies=False):
    try:
        is_anomaly = anomalies and call.name == ANOMALY.name
        model = Context if is_anomaly else TOOLS[call.name][0]
        args = model.model_validate(call.input)
        if isinstance(args, Lookup):
            return CodeInfo(
                message=catalogue().error_codes[args.code].message,
                causes=[c.id for c in catalogue().causes.values() if args.code in c.error_codes],
            )
        if isinstance(args, Search):
            return search(index, redact(args.query))
        if args.run_id not in " ".join(ticket.log_lines).split() and (
            "run=" + args.run_id not in " ".join(ticket.log_lines).split()
        ):
            return None
        run = get_run_context(args.run_id, simulator or world())["run"]
        if is_anomaly:
            return check_run_anomalies(run)
        return Summary(period=run["period"], status=run["status"], employees=len(run["payslips"]))
    except ValidationError, KeyError:
        return None

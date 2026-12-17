"""Local triage endpoint. Demo mode is offline."""

import os
from functools import cache
from typing import Literal

from fastapi import FastAPI, HTTPException

from payroll_triage.evaluation import replay_client
from payroll_triage.llm import LLMClient, LlmError
from payroll_triage.reasoning import Trace, diagnose
from payroll_triage.retrieval import Index
from payroll_triage.schemas import TriageResult
from payroll_triage.systems import Ticket, load_eval_split, rules, train

app = FastAPI(title="Saldovik support triage")
classifier = cache(train)
index = cache(Index)
replay = cache(replay_client)


@cache
def recorded_tickets():
    return {Ticket.from_case(row.case).model_dump_json() for row in load_eval_split("dev")}


def model_client():
    return LLMClient(profile=os.getenv("TRIAGE_PROFILE", "local"))


@app.post("/triage")
def triage(
    ticket: Ticket,
    system: Literal["rules", "tfidf", "rag", "agent"] = "rules",
    anomalies: bool = False,
    cached: bool = False,
) -> TriageResult:
    if system == "rules":
        return rules(ticket)
    if cached and system in ("rag", "agent"):
        if ticket.model_dump_json() not in recorded_tickets():
            raise HTTPException(422, "Replay requires an unchanged example.")
        try:
            return diagnose(ticket, index(), replay(), Trace(), agent=system == "agent")
        except RuntimeError as err:
            raise HTTPException(422, "Replay requires an unchanged example.") from err
    if os.getenv("TRIAGE_OFFLINE") == "1":
        raise HTTPException(403, "Live models are disabled.")
    if system == "tfidf":
        return classifier()(ticket)
    try:
        return diagnose(
            ticket, index(), model_client(), Trace(), agent=system == "agent", anomalies=anomalies
        )
    except LlmError as err:
        raise HTTPException(503, "Model unavailable or spending limit reached.") from err

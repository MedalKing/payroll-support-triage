"""Local triage endpoint. Demo mode is offline and rules-only."""

import os
from functools import cache
from typing import Literal

from fastapi import FastAPI, HTTPException

from payroll_triage.llm import LLMClient, LlmError
from payroll_triage.reasoning import Trace, diagnose
from payroll_triage.retrieval import Index
from payroll_triage.schemas import TriageResult
from payroll_triage.systems import Ticket, rules, train

app = FastAPI(title="Saldovik support triage")
classifier = cache(train)
index = cache(Index)


def model_client():
    return LLMClient(profile=os.getenv("TRIAGE_PROFILE", "local"))


@app.post("/triage")
def triage(
    ticket: Ticket,
    system: Literal["rules", "tfidf", "rag", "agent"] = "rules",
    anomalies: bool = False,
) -> TriageResult:
    if system == "rules":
        return rules(ticket)
    if os.getenv("TRIAGE_OFFLINE") == "1":
        raise HTTPException(403, "Only the offline rules demo is enabled.")
    if system == "tfidf":
        return classifier()(ticket)
    try:
        return diagnose(
            ticket, index(), model_client(), Trace(), agent=system == "agent", anomalies=anomalies
        )
    except LlmError as err:
        raise HTTPException(503, "Model unavailable or spending limit reached.") from err

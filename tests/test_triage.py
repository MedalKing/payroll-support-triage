import pytest
from fastapi.testclient import TestClient

from payroll_triage import api, systems
from payroll_triage.agreement import agreement
from payroll_triage.anomalies import check_run_anomalies
from payroll_triage.anomaly_eval import cases
from payroll_triage.evaluation import compare, metrics, replay_client, table
from payroll_triage.leakage import Recorder, audit
from payroll_triage.llm import BudgetLedger, DiskCache, LLMClient, ToolCall
from payroll_triage.privacy import redact
from payroll_triage.reasoning import Trace, diagnose
from payroll_triage.retrieval import Index
from payroll_triage.schemas import TriageResult
from payroll_triage.systems import Ticket, load_eval_split, rules
from payroll_triage.tools import DEFS, TOOLS, execute, world


@pytest.fixture(scope="module")
def ticket():
    return Ticket.from_case(load_eval_split("dev")[0].case)


@pytest.mark.parametrize(
    "value",
    [
        "010101-901K",
        "010101A901K",
        "FI12 3456 7890 1234 56",
        "+358 40 1234567",
        "040 1234567",
        "foo+test@example.example",
        "Aino Niemi",
    ],
)
def test_redaction(value):
    for prefix in ("", r"\n", "note: "):
        assert value not in redact(prefix + value)
    assert redact("SV-ACL-4001 R-1037-2027-01") == "SV-ACL-4001 R-1037-2027-01"


def test_no_leaks():
    assert audit(load_eval_split("dev")) == 0
    assert audit(load_eval_split("dev"), raw_control=True) == 289


def test_dev_only(monkeypatch, ticket):
    splits = []

    def record(split):
        splits.append(split)
        return load_eval_split(split)

    monkeypatch.setattr(systems, "load_eval_split", record)
    assert isinstance(systems.train()(ticket), TriageResult)
    assert splits == ["dev"]


def test_metrics():
    def record(truth, pred):
        return dict(
            truth=truth,
            result={"causes": [{"cause_id": c, "confidence": 0.6} for c in pred]},
            retrieved=[],
            failed=False,
            ms=5,
            cost=0,
            cached=0,
        )

    rows = [record(["a", "b"], ["x", "b"]), record([], []), record(["c"], [])]
    m = metrics(rows)
    assert (m["top1"], m["top3"], m["precision"], m["recall"]) == (0, 0.5, 0.5, 1)
    assert metrics(rows, 0.8)["top3"] == 0
    assert "fixture" in table({"fixture": m})
    with pytest.raises(SystemExit):
        compare(m, {**m, "top3": 0.53}, True)
    compare(m, {**m, "top3": 0.52}, True)


def test_tools(ticket):
    index = Index()
    run = world()["runs"][0]
    scoped = Ticket(subject="test", body="test", log_lines=["run=" + run["id"]])
    for tool in DEFS:
        assert tool.input_schema == TOOLS[tool.name][0].model_json_schema()
        assert (
            execute(ToolCall(id="1", name=tool.name, input={"extra": "x"}), index, ticket) is None
        )

    def call(name, **args):
        return execute(ToolCall(id="1", name=name, input=args), index, scoped)

    assert call("get_run_context", run_id=run["id"]).employees == len(run["payslips"])
    assert call("get_run_context", run_id=world()["runs"][1]["id"]) is None
    assert "BNK-003" in call("lookup_error_code", code="SV-BNK-1004").causes
    assert call("search_kb", query="SV-BNK-1004").hits[0].citation.startswith("RB-BNK-003")


def test_anomaly_precision_and_recall():
    for _, run, slip, _ in cases():
        assert [(f.slip, f.component) for f in check_run_anomalies(run).flags] == [(slip, "1000")]
    assert not check_run_anomalies({"payslips": []}).flags


def test_invalid_citation_repairs_once(ticket, tmp_path):
    class Bad(Recorder):
        def complete(self, **kwargs):
            result = rules(ticket).model_dump()
            result["steps"][0]["citation"] = "RB-ACL-999#1"
            import json

            return super().complete(**kwargs).model_copy(update={"text": json.dumps(result)})

    provider = Bad()
    client = LLMClient(chat_provider=provider, cache=DiskCache(tmp_path))
    trace = Trace()
    assert diagnose(ticket, Index(), client, trace).unknown
    assert trace.failed and len(provider.payloads) == 2


def test_agent_caps(ticket, tmp_path):
    provider = Recorder()
    client = LLMClient(
        profile="hosted",
        chat_provider=provider,
        cache=DiskCache(tmp_path),
        ledger=BudgetLedger(tmp_path / "ledger", 1),
    )
    trace = Trace()
    assert diagnose(ticket, Index(), client, trace, agent=True, cap=0).unknown
    assert trace.failed
    assert not provider.payloads
    trace = Trace()
    assert diagnose(ticket, Index(), client, trace, agent=True, limit=2).unknown
    assert trace.requests == 2 and trace.calls == ["search_kb"]
    assert "RB-BNK-003" in provider.payloads[-1]


def test_offline_miss():
    with pytest.raises(RuntimeError, match="Uncached"):
        replay_client().cache.get("chat", "missing")


def test_api(ticket, monkeypatch, tmp_path):
    monkeypatch.delenv("TRIAGE_OFFLINE", raising=False)
    client = TestClient(api.app)
    fake = LLMClient(chat_provider=Recorder(), cache=DiskCache(tmp_path))
    monkeypatch.setattr(api, "model_client", lambda: fake)
    for system in ("rules", "rag", "agent"):
        response = client.post("/triage?system=" + system, json=ticket.model_dump())
        assert response.status_code == 200
        TriageResult.model_validate(response.json())
    assert client.post("/triage", json={**ticket.model_dump(), "unknown": True}).status_code == 422
    assert client.post("/triage", json={}).status_code == 422
    monkeypatch.setenv("TRIAGE_OFFLINE", "1")
    assert client.post("/triage?system=agent", json=ticket.model_dump()).status_code == 403

    assert (
        client.post("/triage?system=agent&cached=true", json=ticket.model_dump()).status_code == 200
    )
    assert (
        client.post(
            "/triage?system=rag&cached=true", json={**ticket.model_dump(), "body": "uncached"}
        ).status_code
        == 422
    )


def test_agreement():
    data = {"a": ("", "", True), "b": ("", "", False)}
    assert agreement(data, {"a": "1", "b": "0"}) == (1, 1)
    with pytest.raises(ValueError):
        agreement(data, {"a": ""})


def test_report_redaction():
    assert redact("ER-202701-1234 010101-901K") == "ER-202701-1234 [HETU]"
    assert redact("ER-010101-901K ER-202713-1234") == "ER-[HETU] ER-[HETU]"


@pytest.mark.parametrize("secondary", [True, False])
def test_wrong_runbook_replaced(ticket, secondary):
    from types import SimpleNamespace

    proposed = rules(ticket)
    if secondary:
        proposed.causes.append(proposed.causes[0].model_copy(update={"cause_id": "BNK-001"}))
    proposed.steps[0] = proposed.steps[0].model_copy(
        update={"citation": "RB-BNK-001#1", "text": "Wrong advice"}
    )
    response = SimpleNamespace(
        text=proposed.model_dump_json(), cost_usd=0, cached=False, refused=False
    )
    trace = Trace()
    result = diagnose(ticket, Index(), SimpleNamespace(chat=lambda *a, **k: response), trace)
    assert "RB-BNK-001#1" in trace.retrieved
    assert trace.replaced_steps == proposed.steps
    assert result == proposed.model_copy(update={"steps": rules(ticket).steps})
    assert result.steps[0].citation in trace.retrieved


@pytest.mark.parametrize("refused", [True, False])
def test_abort_is_not_correct_abstention(ticket, refused):
    from types import SimpleNamespace

    calls = [ToolCall(id=str(i), name="search_kb", input={"query": "bank"}) for i in range(6)]
    response = SimpleNamespace(
        text="", cost_usd=0, cached=False, refused=refused, tool_calls=[] if refused else calls
    )
    trace = Trace()
    result = diagnose(
        ticket, Index(), SimpleNamespace(chat=lambda *a, **k: response), trace, agent=True
    )
    assert result.unknown and trace.failed
    row = dict(
        truth=[],
        result=result.model_dump(),
        retrieved=[],
        failed=trace.failed,
        ms=0,
        cost=0,
        cached=0,
    )
    assert metrics([row])["recall"] == 0


def test_ticket_details():
    from payroll_triage.agreement import detail_audit

    ticket = Ticket(subject="Pay type 1510", body="2027-01-03 U-1534")
    data = {"x": ("Check 1510 on 2027-01-03 for U-153", "Check 1510", True)}
    assert detail_audit(data, {"x": ticket}) == (1, 1)
    ticket.body += " U-153"
    assert detail_audit(data, {"x": ticket}) == (1, 0)


def test_stress_retrieval():
    from payroll_triage.stress import probe

    known = [(truth, hits) for _, truth, _, hits in probe() if truth]
    assert len(known) == 6 and all(truth in hits for truth, hits in known)


def test_edited_finnish_ticket(monkeypatch):
    import io
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    submitted = []

    def submit(request, timeout):
        submitted.append(Ticket.model_validate_json(request.data))
        return io.BytesIO(rules(submitted[-1]).model_dump_json().encode())

    monkeypatch.setenv("TRIAGE_OFFLINE", "1")
    monkeypatch.setattr("urllib.request.urlopen", submit)
    app = AppTest.from_file(str(Path(api.__file__).with_name("page.py"))).run()
    app.selectbox[0].select_index(2).run()
    app.text_area[0].input("Uusi aihe\nUusi viesti").run()
    assert app.radio[0].options == ["rules"]
    app.button[0].click().run()
    assert not app.exception
    assert submitted == [Ticket(subject="Uusi aihe", body="Uusi viesti", language="fi")]

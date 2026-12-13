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
    assert diagnose(ticket, Index(), client, Trace(), agent=True, cap=0).unknown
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

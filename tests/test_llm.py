from __future__ import annotations

import io
import json
import threading
import urllib.error
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest

from payroll_triage.llm import (
    AnthropicChatProvider,
    BudgetExceededError,
    BudgetLedger,
    ChatTarget,
    ConfigError,
    DiskCache,
    EmbedTarget,
    LedgerError,
    LLMClient,
    Message,
    MissingApiKeyError,
    OllamaEmbedProvider,
    ProviderChatResult,
    ProviderError,
    ToolCall,
    ToolDef,
    UnsupportedOptionError,
    Usage,
    load_models_config,
)
from payroll_triage.prompts import PromptError, load_prompt, parse_prompt


class FakeChatProvider:
    def __init__(
        self,
        *,
        text: str = "ready",
        tool_calls: list[ToolCall] | None = None,
        stop_reason: str = "end_turn",
        input_tokens: int = 100,
        output_tokens: int = 50,
    ) -> None:
        self.calls: list[dict] = []
        self._text = text
        self._tool_calls = tool_calls or []
        self._stop_reason = stop_reason
        self._input_tokens = input_tokens
        self._output_tokens = output_tokens

    def complete(
        self,
        *,
        target: ChatTarget,
        system: str | None,
        messages: Sequence[Message],
        tools: Sequence[ToolDef],
        max_tokens: int,
    ) -> ProviderChatResult:
        self.calls.append(
            {
                "target": target,
                "system": system,
                "messages": list(messages),
                "tools": list(tools),
                "max_tokens": max_tokens,
            }
        )
        return ProviderChatResult(
            text=self._text,
            tool_calls=list(self._tool_calls),
            stop_reason=self._stop_reason,
            usage=Usage(input_tokens=self._input_tokens, output_tokens=self._output_tokens),
        )


class FakeEmbedProvider:
    def __init__(self, vectors: list[list[float]] | None = None) -> None:
        self.calls: list[tuple[EmbedTarget, list[str]]] = []
        self._vectors = vectors

    def embed(self, *, target: EmbedTarget, texts: Sequence[str]) -> list[list[float]]:
        items = list(texts)
        self.calls.append((target, items))
        if self._vectors is not None:
            return self._vectors
        return [[float(len(t)), 1.0] for t in items]


def _make_client(
    tmp_path: Path,
    *,
    profile: str = "hosted",
    cap_usd: float = 27.0,
    per_run_cap_usd: float | None = 5.0,
    chat_provider: FakeChatProvider | None = None,
    embed_provider: FakeEmbedProvider | None = None,
    redactor=None,
    env: dict[str, str] | None = None,
) -> tuple[LLMClient, FakeChatProvider, FakeEmbedProvider]:
    cfg = load_models_config()
    chat = chat_provider or FakeChatProvider()
    embed = embed_provider or FakeEmbedProvider()
    kwargs: dict = {}
    if redactor is not None:
        kwargs["redactor"] = redactor
    if env is not None:
        kwargs["env"] = env
    client = LLMClient(
        cfg,
        profile=profile,
        chat_provider=chat,
        embed_provider=embed,
        cache=DiskCache(tmp_path / "cache"),
        ledger=BudgetLedger(
            tmp_path / "budget.jsonl",
            cap_usd=cap_usd,
            per_run_cap_usd=per_run_cap_usd,
        ),
        **kwargs,
    )
    return client, chat, embed


# --- Config & provider switching -------------------------------------------


def test_default_config_loads_and_matches_decisions() -> None:
    cfg = load_models_config()
    assert cfg.default_profile == "local"
    assert cfg.budget.cap_usd == 27.0
    assert cfg.budget.per_run_cap_usd == 5.0
    assert cfg.target_for("generate", "hosted").model == "claude-sonnet-5-5"
    assert cfg.target_for("triage", "hosted").model == "claude-haiku-5-5"
    assert cfg.target_for("judge", "hosted").model == "claude-sonnet-5-5"
    assert cfg.target_for("triage", "local").provider == "ollama"
    assert cfg.embeddings.model == "nomic-embed-text"


def test_switching_profile_changes_provider_without_code_change(tmp_path: Path) -> None:
    prompt = load_prompt("smoke", 1).render(word="ok")

    local_client, local_chat, _ = _make_client(tmp_path / "a", profile="local")
    r_local = local_client.chat("triage", prompt)
    assert r_local.provider == "ollama"
    assert r_local.model == "qwen3:32b"
    assert r_local.cost_usd == 0.0
    assert local_chat.calls[0]["target"].is_billed is False

    hosted_client, hosted_chat, _ = _make_client(tmp_path / "b", profile="hosted")
    r_hosted = hosted_client.chat("triage", prompt)
    assert r_hosted.provider == "anthropic"
    assert r_hosted.model == "claude-haiku-5-5"
    assert r_hosted.cost_usd > 0.0
    assert hosted_chat.calls[0]["target"].is_billed is True


def test_config_rejects_inline_api_key_and_inconsistent_billing(tmp_path: Path) -> None:
    raw = load_models_config().model_dump()
    bad_key = tmp_path / "bad_key.yaml"
    bad_key.write_text(
        json.dumps(raw).replace('"api_key_env"', '"api_key"'),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="invalid config"):
        load_models_config(bad_key)

    raw_unbilled = load_models_config().model_dump()
    raw_unbilled["profiles"]["hosted"]["triage"]["billed"] = False
    bad_billed = tmp_path / "bad_billed.yaml"
    bad_billed.write_text(json.dumps(raw_unbilled), encoding="utf-8")
    with pytest.raises(ConfigError, match="billed=True"):
        load_models_config(bad_billed)


def test_keys_come_only_from_environment_variables() -> None:
    cfg = load_models_config()
    hosted = cfg.target_for("triage", "hosted")
    with pytest.raises(MissingApiKeyError, match="ANTHROPIC_API_KEY"):
        hosted.resolved_api_key(env={})
    assert hosted.resolved_api_key(env={"ANTHROPIC_API_KEY": "sk-test-123"}) == "sk-test-123"

    local = cfg.target_for("triage", "local")
    assert local.resolved_base_url(env={}) == "http://localhost:11434"
    assert (
        local.resolved_base_url(env={"OLLAMA_BASE_URL": "http://100.64.0.10:11434"})
        == "http://100.64.0.10:11434"
    )

    env_only_ollama = ChatTarget(provider="ollama", model="qwen3:32b", base_url_env="OLLAMA_URL")
    with pytest.raises(ConfigError, match="OLLAMA_URL"):
        env_only_ollama.resolved_base_url(env={})


# --- Versioned prompts -----------------------------------------------------


def test_smoke_prompt_loads_and_renders() -> None:
    tpl = load_prompt("smoke", 1)
    assert tpl.version_id == "smoke@v1"
    rendered = tpl.render(word="ready")
    assert rendered.text == "Reply with the single word: ready"
    assert rendered.version_id == "smoke@v1"


def test_prompt_render_and_validation_rejects_bad_inputs(tmp_path: Path) -> None:
    tpl = load_prompt("smoke", 1)
    with pytest.raises(PromptError, match="missing"):
        tpl.render()
    with pytest.raises(PromptError, match="unexpected"):
        tpl.render(word="ready", extra="nope")

    with pytest.raises(PromptError, match="invalid prompt name"):
        load_prompt("../secret", 1, tmp_path)

    bad_spec = tmp_path / "spec.v1.md"
    bad_spec.write_text("---\nname: spec\nversion: 1\n---\nValue: {word:>10}\n", encoding="utf-8")
    with pytest.raises(PromptError, match="format specifiers"):
        parse_prompt(bad_spec)

    bad_conv = tmp_path / "conv.v1.md"
    bad_conv.write_text("---\nname: conv\nversion: 1\n---\nValue: {word!r}\n", encoding="utf-8")
    with pytest.raises(PromptError, match="conversions"):
        parse_prompt(bad_conv)

    bad_name = tmp_path / "wrong.v1.md"
    bad_name.write_text("---\nname: smoke\nversion: 1\n---\nHello\n", encoding="utf-8")
    with pytest.raises(PromptError, match="file name"):
        parse_prompt(bad_name)


# --- Disk cache ------------------------------------------------------------


def test_second_identical_chat_call_hits_cache_and_corrupt_cache_recovers(tmp_path: Path) -> None:
    client, chat, _ = _make_client(tmp_path, profile="hosted")
    prompt = load_prompt("smoke", 1).render(word="ready")

    first = client.chat("triage", prompt)
    second = client.chat("triage", prompt)

    assert len(chat.calls) == 1
    assert first.cached is False
    assert first.cost_usd > 0.0
    assert second.cached is True
    assert second.cost_usd == 0.0
    assert second.text == first.text
    assert second.prompt_version == "smoke@v1"

    # Corrupt the cache file on disk: next call must recover as a cache miss.
    for path in (tmp_path / "cache" / "chat").glob("*.json"):
        path.write_text("{corrupt json", encoding="utf-8")
    third = client.chat("triage", prompt)
    assert third.cached is False
    assert len(chat.calls) == 2


def test_cache_key_separates_endpoints_and_prompt_versions(tmp_path: Path) -> None:
    prompt = load_prompt("smoke", 1).render(word="same")
    shared_cache = DiskCache(tmp_path / "cache")
    chat_a = FakeChatProvider(text="from-a")
    chat_b = FakeChatProvider(text="from-b")
    cfg = load_models_config()

    client_a = LLMClient(
        cfg,
        profile="local",
        chat_provider=chat_a,
        cache=shared_cache,
        ledger=BudgetLedger(tmp_path / "b.jsonl", cap_usd=10.0),
        env={"OLLAMA_BASE_URL": "http://100.64.0.1:11434"},
    )
    client_b = LLMClient(
        cfg,
        profile="local",
        chat_provider=chat_b,
        cache=shared_cache,
        ledger=BudgetLedger(tmp_path / "b.jsonl", cap_usd=10.0),
        env={"OLLAMA_BASE_URL": "http://100.64.0.2:11434"},
    )
    assert client_a.chat("triage", prompt).text == "from-a"
    assert client_b.chat("triage", prompt).text == "from-b"
    assert len(chat_a.calls) == 1
    assert len(chat_b.calls) == 1

    p1 = tmp_path / "demo.v1.md"
    p2 = tmp_path / "demo.v2.md"
    p1.write_text("---\nname: demo\nversion: 1\n---\nSame text\n", encoding="utf-8")
    p2.write_text("---\nname: demo\nversion: 2\n---\nSame text\n", encoding="utf-8")
    r1 = client_a.chat("triage", load_prompt("demo", 1, tmp_path).render())
    r2 = client_a.chat("triage", load_prompt("demo", 2, tmp_path).render())
    assert r1.prompt_version == "demo@v1"
    assert r2.prompt_version == "demo@v2"
    assert len(chat_a.calls) == 3


def test_second_identical_embed_call_hits_cache(tmp_path: Path) -> None:
    client, _, embed = _make_client(tmp_path, profile="local")

    first = client.embed(["hello", "world"])
    second = client.embed(["hello", "world"])

    assert len(embed.calls) == 1
    assert first.cached is False
    assert second.cached is True
    assert second.vectors == first.vectors


# --- Budget cap & ledger integrity -----------------------------------------


def test_exceeding_project_or_per_run_cap_raises_before_call(tmp_path: Path) -> None:
    # Sonnet max_tokens=1024 at $15/M output estimates > $0.01536 per call.
    client, chat, _ = _make_client(
        tmp_path / "proj", profile="hosted", cap_usd=0.01, per_run_cap_usd=None
    )
    prompt = load_prompt("smoke", 1).render(word="ready")

    with pytest.raises(BudgetExceededError, match="project budget cap"):
        client.chat("generate", prompt)
    assert len(chat.calls) == 0

    # Large tool definition increases estimated input cost above cap.
    big_tool = ToolDef(
        name="lookup",
        description="x" * 60_000,
        input_schema={"type": "object", "properties": {}},
    )
    client_tools, chat_tools, _ = _make_client(
        tmp_path / "tools", profile="hosted", cap_usd=0.05, per_run_cap_usd=None
    )
    with pytest.raises(BudgetExceededError):
        client_tools.chat("generate", prompt, tools=[big_tool], max_tokens=10)
    assert len(chat_tools.calls) == 0

    # Per-run cap stops before project cap.
    client_run, chat_run, _ = _make_client(
        tmp_path / "run", profile="hosted", cap_usd=27.0, per_run_cap_usd=0.01
    )
    with pytest.raises(BudgetExceededError, match="per-run budget cap"):
        client_run.chat("generate", prompt)
    assert len(chat_run.calls) == 0


def test_concurrent_reservations_cannot_overspend_cap(tmp_path: Path) -> None:
    # Cap allows exactly one $0.016 Sonnet call, not two concurrent ones.
    ledger = BudgetLedger(tmp_path / "budget.jsonl", cap_usd=0.025)
    barrier = threading.Barrier(2)
    results: list[str] = []
    errors: list[Exception] = []

    def worker() -> None:
        barrier.wait()
        try:
            res_id = ledger.reserve(0.016)
            results.append(res_id)
        except Exception as err:
            errors.append(err)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == 1
    assert len(errors) == 1
    assert isinstance(errors[0], BudgetExceededError)
    ledger.release(results[0])


def test_corrupted_ledger_fails_closed(tmp_path: Path) -> None:
    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{not-json\n", encoding="utf-8")
    with pytest.raises(LedgerError, match=":1:"):
        BudgetLedger(bad_json, cap_usd=10.0).spent_usd()

    neg = tmp_path / "neg.jsonl"
    neg.write_text('{"cost_usd": -1.0}\n', encoding="utf-8")
    with pytest.raises(LedgerError, match=":1:"):
        BudgetLedger(neg, cap_usd=10.0).spent_usd()

    nan_file = tmp_path / "nan.jsonl"
    nan_file.write_text('{"cost_usd": NaN}\n', encoding="utf-8")
    with pytest.raises(LedgerError, match=":1:"):
        BudgetLedger(nan_file, cap_usd=10.0).spent_usd()


def test_local_unbilled_calls_do_not_consume_budget(tmp_path: Path) -> None:
    client, chat, _ = _make_client(
        tmp_path, profile="local", cap_usd=0.0001, per_run_cap_usd=0.0001
    )
    r = client.chat("generate", load_prompt("smoke", 1).render(word="free"))
    assert r.cost_usd == 0.0
    assert client.ledger.spent_usd() == 0.0
    assert len(chat.calls) == 1


# --- Choke point redaction (messages + tool definitions + history) ---------


def test_redaction_choke_point_covers_messages_tools_and_embeddings(tmp_path: Path) -> None:
    def redact(text: str) -> str:
        return text.replace("SECRET-ID", "[REDACTED]")

    tool = ToolDef(
        name="lookup_employee",
        description="Fetch employee SECRET-ID",
        input_schema={
            "type": "object",
            "title": "Lookup for SECRET-ID",
            "properties": {
                "emp": {
                    "type": "string",
                    "description": "ID like SECRET-ID",
                    "examples": ["SECRET-ID"],
                    "default": "SECRET-ID",
                }
            },
        },
    )
    history = [
        Message(role="user", content="Check SECRET-ID"),
        Message(
            role="assistant",
            content="Calling tool for SECRET-ID",
            tool_calls=[ToolCall(id="tc_1", name="lookup_employee", input={"emp": "SECRET-ID"})],
        ),
        Message(role="tool", tool_call_id="tc_1", content="Result for SECRET-ID"),
    ]

    client, chat, embed = _make_client(tmp_path, profile="local", redactor=redact)
    client.chat(
        "triage",
        history=history,
        prompt_version="triage@v1",
        tools=[tool],
    )
    client.embed(["Ticket for SECRET-ID"])

    sent_payload = json.dumps(
        {
            "messages": [m.model_dump() for m in chat.calls[0]["messages"]],
            "tools": [t.model_dump() for t in chat.calls[0]["tools"]],
        }
    )
    assert "SECRET-ID" not in sent_payload
    assert "[REDACTED]" in sent_payload
    assert embed.calls[0][1] == ["Ticket for [REDACTED]"]

    for path in (tmp_path / "cache").rglob("*.json"):
        assert "SECRET-ID" not in path.read_text(encoding="utf-8")


# --- Production adapters: mocked SDK & HTTP --------------------------------


def test_anthropic_adapter_two_turn_tool_loop_and_strict_tools(tmp_path: Path) -> None:
    recorded_requests: list[dict] = []
    responses = [
        SimpleNamespace(
            content=[
                SimpleNamespace(type="text", text="Checking run and logs."),
                SimpleNamespace(
                    type="tool_use",
                    id="tu_1",
                    name="lookup_run",
                    input={"period": "2027-03"},
                ),
                SimpleNamespace(
                    type="tool_use",
                    id="tu_2",
                    name="lookup_logs",
                    input={"period": "2027-03"},
                ),
            ],
            stop_reason="tool_use",
            usage=SimpleNamespace(input_tokens=120, output_tokens=40),
        ),
        SimpleNamespace(
            content=[SimpleNamespace(type="text", text="Root cause is PAY-001.")],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=200, output_tokens=30),
        ),
    ]

    class MockSDK:
        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs
            self.messages = self

        def create(self, **req):
            recorded_requests.append(req)
            return responses[len(recorded_requests) - 1]

    provider = AnthropicChatProvider(
        env={"ANTHROPIC_API_KEY": "sk-mock"},
        client_factory=MockSDK,
    )
    cfg = load_models_config()
    client = LLMClient(
        cfg,
        profile="hosted",
        chat_provider=provider,
        cache=DiskCache(tmp_path / "cache"),
        ledger=BudgetLedger(tmp_path / "budget.jsonl", cap_usd=27.0, per_run_cap_usd=5.0),
    )
    tools = [
        ToolDef(
            name="lookup_run",
            description="Look up run",
            input_schema={"type": "object", "properties": {"period": {"type": "string"}}},
        ),
        ToolDef(
            name="lookup_logs",
            description="Look up logs",
            input_schema={"type": "object", "properties": {"period": {"type": "string"}}},
        ),
    ]

    # Turn 1: initial prompt -> assistant emits two parallel tool calls
    turn1 = client.chat("triage", load_prompt("smoke", 1).render(word="start"), tools=tools)
    assert turn1.stop_reason == "tool_use"
    assert len(turn1.tool_calls) == 2
    assert recorded_requests[0]["tools"][0]["strict"] is True
    assert recorded_requests[0]["tool_choice"] == {"type": "auto"}
    assert recorded_requests[0]["output_config"] == {"effort": "medium"}

    # Turn 2: continuation with assistant tool_use + grouped parallel tool_results, no new prompt
    history = [
        Message(role="user", content=load_prompt("smoke", 1).render(word="start").text),
        Message(role="assistant", content=turn1.text, tool_calls=turn1.tool_calls),
        Message(role="tool", tool_call_id="tu_1", content='{"status":"APPROVED"}'),
        Message(role="tool", tool_call_id="tu_2", content='["SV-PAY-2104"]'),
    ]
    turn2 = client.chat("triage", history=history, prompt_version="smoke@v1", tools=tools)
    assert turn2.text == "Root cause is PAY-001."
    assert turn2.stop_reason == "end_turn"

    # Verify wire format of turn 2: assistant has text + 2 tool_use; user groups both tool_results
    sent_msgs = recorded_requests[1]["messages"]
    assert len(sent_msgs) == 3
    assert sent_msgs[1]["role"] == "assistant"
    assert [b["type"] for b in sent_msgs[1]["content"]] == ["text", "tool_use", "tool_use"]
    assert sent_msgs[2]["role"] == "user"
    assert [b["type"] for b in sent_msgs[2]["content"]] == ["tool_result", "tool_result"]


def test_refusal_clears_tool_calls_and_forced_tool_choice_rejected(tmp_path: Path) -> None:
    tool = ToolDef(
        name="lookup_run",
        description="Look up a pay run",
        input_schema={"type": "object", "properties": {}},
    )
    refusal_provider = FakeChatProvider(
        text="Cannot comply",
        tool_calls=[ToolCall(id="call_1", name="lookup_run", input={})],
        stop_reason="refusal",
    )
    client, _, _ = _make_client(tmp_path, profile="hosted", chat_provider=refusal_provider)
    resp = client.chat("triage", load_prompt("smoke", 1).render(word="no"), tools=[tool])
    assert resp.refused is True
    assert resp.tool_calls == []

    with pytest.raises(UnsupportedOptionError):
        client.chat(
            "triage",
            load_prompt("smoke", 1).render(word="go"),
            tools=[tool],
            tool_choice="any",
        )


def test_provider_errors_and_invalid_embeddings_are_wrapped(tmp_path: Path) -> None:
    class FailingSDK:
        def __init__(self, **kwargs) -> None:
            self.messages = self

        def create(self, **req):
            raise RuntimeError("boom")

    chat_provider = AnthropicChatProvider(
        env={"ANTHROPIC_API_KEY": "sk-mock"},
        client_factory=FailingSDK,
    )
    client = LLMClient(
        load_models_config(),
        profile="hosted",
        chat_provider=chat_provider,
        cache=DiskCache(tmp_path / "cache"),
        ledger=BudgetLedger(tmp_path / "budget.jsonl", cap_usd=27.0),
    )
    with pytest.raises(ProviderError, match="boom"):
        client.chat("triage", load_prompt("smoke", 1).render(word="fail"))
    # Failed call must release its reservation and record $0 spent.
    assert client.ledger.spent_usd() == 0.0

    # Ollama embed HTTP error wrapped in ProviderError
    def fail_urlopen(req, timeout=60.0):
        raise urllib.error.URLError("connection refused")

    embed_provider = OllamaEmbedProvider(urlopen=fail_urlopen)
    with pytest.raises(ProviderError, match="ollama embed request failed"):
        embed_provider.embed(target=load_models_config().embeddings, texts=["hi"])

    # Non-finite or mismatched embedding vectors rejected before caching
    def nan_urlopen(req, timeout=60.0):
        return io.BytesIO(b'{"embeddings": [[1.0, NaN]]}')

    with pytest.raises(ProviderError, match="non-finite"):
        OllamaEmbedProvider(urlopen=nan_urlopen).embed(
            target=load_models_config().embeddings, texts=["hi"]
        )

    def mismatch_urlopen(req, timeout=60.0):
        return io.BytesIO(b'{"embeddings": [[1.0, 2.0], [3.0]]}')

    with pytest.raises(ProviderError, match="inconsistent embedding dimension"):
        OllamaEmbedProvider(urlopen=mismatch_urlopen).embed(
            target=load_models_config().embeddings, texts=["a", "b"]
        )

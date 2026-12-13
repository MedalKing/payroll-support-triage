from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from payroll_triage.llm import (
    BudgetExceededError,
    BudgetLedger,
    ChatTarget,
    ConfigError,
    DiskCache,
    EmbedTarget,
    LLMClient,
    Message,
    MissingApiKeyError,
    ProviderChatResult,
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
    def __init__(self) -> None:
        self.calls: list[tuple[EmbedTarget, list[str]]] = []

    def embed(self, *, target: EmbedTarget, texts: Sequence[str]) -> list[list[float]]:
        items = list(texts)
        self.calls.append((target, items))
        return [[float(len(t)), 1.0] for t in items]


def _make_client(
    tmp_path: Path,
    *,
    profile: str = "hosted",
    cap_usd: float = 27.0,
    chat_provider: FakeChatProvider | None = None,
    embed_provider: FakeEmbedProvider | None = None,
    redactor=None,
) -> tuple[LLMClient, FakeChatProvider, FakeEmbedProvider]:
    cfg = load_models_config()
    chat = chat_provider or FakeChatProvider()
    embed = embed_provider or FakeEmbedProvider()
    kwargs = {}
    if redactor is not None:
        kwargs["redactor"] = redactor
    client = LLMClient(
        cfg,
        profile=profile,
        chat_provider=chat,
        embed_provider=embed,
        cache=DiskCache(tmp_path / "cache"),
        ledger=BudgetLedger(tmp_path / "budget.jsonl", cap_usd=cap_usd),
        **kwargs,
    )
    return client, chat, embed


# --- Config & provider switching -------------------------------------------


def test_default_config_loads_and_matches_decisions() -> None:
    cfg = load_models_config()
    assert cfg.default_profile == "local"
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
    assert local_chat.calls[0]["target"].billed is False

    hosted_client, hosted_chat, _ = _make_client(tmp_path / "b", profile="hosted")
    r_hosted = hosted_client.chat("triage", prompt)
    assert r_hosted.provider == "anthropic"
    assert r_hosted.model == "claude-haiku-5-5"
    assert r_hosted.cost_usd > 0.0
    assert hosted_chat.calls[0]["target"].billed is True


def test_config_rejects_inline_api_key(tmp_path: Path) -> None:
    bad = tmp_path / "models.yaml"
    bad.write_text(
        load_models_config().model_dump_json().replace('"api_key_env"', '"api_key"'),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="invalid config"):
        load_models_config(bad)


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


# --- Versioned prompts -----------------------------------------------------


def test_smoke_prompt_loads_and_renders() -> None:
    tpl = load_prompt("smoke", 1)
    assert tpl.version_id == "smoke@v1"
    rendered = tpl.render(word="ready")
    assert rendered.text == "Reply with the single word: ready"
    assert rendered.version_id == "smoke@v1"


def test_prompt_render_rejects_missing_or_extra_variables() -> None:
    tpl = load_prompt("smoke", 1)
    with pytest.raises(PromptError, match="missing"):
        tpl.render()
    with pytest.raises(PromptError, match="unexpected"):
        tpl.render(word="ready", extra="nope")


def test_prompt_parser_rejects_mismatched_filename(tmp_path: Path) -> None:
    bad = tmp_path / "wrong.v1.md"
    bad.write_text("---\nname: smoke\nversion: 1\n---\nHello\n", encoding="utf-8")
    with pytest.raises(PromptError, match="file name"):
        parse_prompt(bad)


# --- Disk cache ------------------------------------------------------------


def test_second_identical_chat_call_hits_cache(tmp_path: Path) -> None:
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


def test_second_identical_embed_call_hits_cache(tmp_path: Path) -> None:
    client, _, embed = _make_client(tmp_path, profile="local")

    first = client.embed(["hello", "world"])
    second = client.embed(["hello", "world"])

    assert len(embed.calls) == 1
    assert first.cached is False
    assert second.cached is True
    assert second.vectors == first.vectors


def test_cache_key_separates_prompt_versions(tmp_path: Path) -> None:
    p1 = tmp_path / "demo.v1.md"
    p2 = tmp_path / "demo.v2.md"
    p1.write_text("---\nname: demo\nversion: 1\n---\nSame text\n", encoding="utf-8")
    p2.write_text("---\nname: demo\nversion: 2\n---\nSame text\n", encoding="utf-8")

    client, chat, _ = _make_client(tmp_path, profile="local")
    r1 = client.chat("triage", load_prompt("demo", 1, tmp_path).render())
    r2 = client.chat("triage", load_prompt("demo", 2, tmp_path).render())

    assert len(chat.calls) == 2
    assert r1.prompt_version == "demo@v1"
    assert r2.prompt_version == "demo@v2"


# --- Budget cap ------------------------------------------------------------


def test_exceeding_budget_cap_raises_before_call(tmp_path: Path) -> None:
    # Sonnet max_tokens=1024 at $15/M output estimates ~$0.01536 per call.
    # A $0.005 cap must stop the call before reaching the provider.
    client, chat, _ = _make_client(tmp_path, profile="hosted", cap_usd=0.005)
    prompt = load_prompt("smoke", 1).render(word="ready")

    with pytest.raises(BudgetExceededError):
        client.chat("generate", prompt)
    assert len(chat.calls) == 0


def test_budget_ledger_accumulates_and_blocks_subsequent_calls(tmp_path: Path) -> None:
    # Haiku: $0.10/M input, $0.50/M output. 100k output tokens = $0.05.
    provider = FakeChatProvider(input_tokens=1000, output_tokens=100_000)
    client, chat, _ = _make_client(tmp_path, profile="hosted", cap_usd=0.04, chat_provider=provider)

    # First call's pre-call estimate (max_tokens=1024 -> ~$0.00051) fits under $0.04,
    # then actual usage records $0.0501 > $0.04.
    r1 = client.chat("triage", load_prompt("smoke", 1).render(word="one"))
    assert r1.cost_usd > 0.04
    assert len(chat.calls) == 1

    # Second distinct call must be blocked BEFORE hitting the provider.
    with pytest.raises(BudgetExceededError):
        client.chat("triage", load_prompt("smoke", 1).render(word="two"))
    assert len(chat.calls) == 1

    # Cached repeat of the first call still succeeds without spending more.
    r1_cached = client.chat("triage", load_prompt("smoke", 1).render(word="one"))
    assert r1_cached.cached is True
    assert len(chat.calls) == 1


def test_local_unbilled_calls_do_not_consume_budget(tmp_path: Path) -> None:
    client, chat, _ = _make_client(tmp_path, profile="local", cap_usd=0.0001)
    r = client.chat("generate", load_prompt("smoke", 1).render(word="free"))
    assert r.cost_usd == 0.0
    assert client.ledger.spent_usd() == 0.0
    assert len(chat.calls) == 1


# --- Choke point redaction, tools, refusals --------------------------------


def test_redaction_choke_point_runs_before_provider_and_cache(tmp_path: Path) -> None:
    def redact(text: str) -> str:
        return text.replace("SECRET-ID", "[REDACTED]")

    client, chat, embed = _make_client(tmp_path, profile="local", redactor=redact)
    prompt = load_prompt("smoke", 1).render(word="SECRET-ID")
    client.chat("triage", prompt)
    client.embed(["Ticket for SECRET-ID"])

    assert "SECRET-ID" not in chat.calls[0]["messages"][0].content
    assert "[REDACTED]" in chat.calls[0]["messages"][0].content
    assert embed.calls[0][1] == ["Ticket for [REDACTED]"]

    # Verify raw string was never written to disk cache either.
    for path in (tmp_path / "cache").rglob("*.json"):
        assert "SECRET-ID" not in path.read_text(encoding="utf-8")


def test_tool_calls_and_refusal_handling(tmp_path: Path) -> None:
    tool = ToolDef(
        name="lookup_run",
        description="Look up a pay run",
        input_schema={"type": "object", "properties": {"period": {"type": "string"}}},
    )
    provider = FakeChatProvider(
        text="",
        tool_calls=[ToolCall(id="call_1", name="lookup_run", input={"period": "2027-03"})],
        stop_reason="tool_use",
    )
    client, _, _ = _make_client(tmp_path / "tools", profile="hosted", chat_provider=provider)
    resp = client.chat("triage", load_prompt("smoke", 1).render(word="go"), tools=[tool])
    assert resp.stop_reason == "tool_use"
    assert resp.refused is False
    assert resp.tool_calls[0].name == "lookup_run"

    with pytest.raises(UnsupportedOptionError):
        client.chat(
            "triage",
            load_prompt("smoke", 1).render(word="go"),
            tools=[tool],
            tool_choice="any",
        )

    refusal_provider = FakeChatProvider(text="", stop_reason="refusal")
    r_client, _, _ = _make_client(
        tmp_path / "refusal", profile="hosted", chat_provider=refusal_provider
    )
    r_resp = r_client.chat("triage", load_prompt("smoke", 1).render(word="no"))
    assert r_resp.refused is True
    assert r_resp.stop_reason == "refusal"

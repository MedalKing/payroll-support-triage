"""Thin LLM client: config-driven providers, disk cache, budget cap and redaction choke point.

Design follows ``docs/decisions/0005-claude-as-hosted-model.md`` and
``docs/decisions/0006-model-per-task.md``:
- One chat protocol (the Anthropic Messages API via the ``anthropic`` SDK) covers both hosted
  Claude models and local Ollama models.
- Embeddings use Ollama's ``/api/embed`` endpoint.
- Every outgoing text passes through one redaction choke point before caching and before
  reaching any provider.
- Responses are cached on disk by canonical SHA-256 hash.
- A JSONL budget ledger enforces a hard USD spend cap before every uncached billed call.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, Self

import anthropic
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from payroll_triage.prompts import RenderedPrompt
from payroll_triage.schemas import NonEmptyStr

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "models.yaml"

ProviderName = Literal["anthropic", "ollama"]
TaskName = Literal["generate", "triage", "judge"]
EffortLevel = Literal["low", "medium", "high"]
Redactor = Callable[[str], str]


class LlmError(RuntimeError):
    """Base error for LLM client failures."""


class ConfigError(LlmError):
    """Model configuration file is missing or invalid."""


class MissingApiKeyError(LlmError):
    """Required API key environment variable is unset or empty."""


class BudgetExceededError(LlmError):
    """A billed call would exceed the configured USD budget cap."""


class UnsupportedOptionError(LlmError):
    """An option disallowed by project decisions (e.g. forced tool_choice) was requested."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ModelRates(_Strict):
    """USD price per 1,000,000 tokens."""

    input: float = Field(ge=0.0)
    output: float = Field(ge=0.0)

    def cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input + output_tokens * self.output) / 1_000_000.0


class ChatTarget(_Strict):
    """Provider and model configuration for one task."""

    provider: ProviderName
    model: NonEmptyStr
    base_url: NonEmptyStr | None = None
    base_url_env: NonEmptyStr | None = None
    api_key_env: NonEmptyStr | None = None
    effort: EffortLevel = "medium"
    max_tokens: int = Field(default=1024, ge=1)
    billed: bool = False

    @model_validator(mode="after")
    def _check_provider_fields(self) -> Self:
        if self.provider == "anthropic" and not self.api_key_env:
            raise ValueError("anthropic targets must set api_key_env")
        if self.provider == "ollama" and not (self.base_url or self.base_url_env):
            raise ValueError("ollama targets must set base_url or base_url_env")
        return self

    def resolved_base_url(self, env: Mapping[str, str] | None = None) -> str | None:
        source = os.environ if env is None else env
        if self.base_url_env:
            override = source.get(self.base_url_env, "").strip()
            if override:
                return override
        return self.base_url

    def resolved_api_key(self, env: Mapping[str, str] | None = None) -> str:
        source = os.environ if env is None else env
        if self.provider == "anthropic":
            assert self.api_key_env is not None
            key = source.get(self.api_key_env, "").strip()
            if not key:
                raise MissingApiKeyError(
                    f"environment variable {self.api_key_env} must be set for {self.model}"
                )
            return key
        if self.api_key_env:
            key = source.get(self.api_key_env, "").strip()
            if key:
                return key
        return "ollama"


class EmbedTarget(_Strict):
    """Provider and model configuration for embeddings."""

    provider: Literal["ollama"]
    model: NonEmptyStr
    base_url: NonEmptyStr
    base_url_env: NonEmptyStr | None = None

    def resolved_base_url(self, env: Mapping[str, str] | None = None) -> str:
        source = os.environ if env is None else env
        if self.base_url_env:
            override = source.get(self.base_url_env, "").strip()
            if override:
                return override
        return self.base_url


class BudgetConfig(_Strict):
    cap_usd: float = Field(gt=0.0)
    ledger_path: NonEmptyStr = "out/budget.jsonl"


class ModelsConfig(_Strict):
    default_profile: NonEmptyStr
    budget: BudgetConfig
    cache_dir: NonEmptyStr = "out/llm_cache"
    embeddings: EmbedTarget
    pricing_per_million: dict[str, ModelRates] = Field(default_factory=dict)
    profiles: dict[str, dict[TaskName, ChatTarget]]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.default_profile not in self.profiles:
            raise ValueError(f"default_profile {self.default_profile!r} not in profiles")
        for profile_name, tasks in self.profiles.items():
            for task_name, target in tasks.items():
                if target.billed and target.model not in self.pricing_per_million:
                    raise ValueError(
                        f"billed target {profile_name}.{task_name} ({target.model}) "
                        "has no entry in pricing_per_million"
                    )
        return self

    def target_for(self, task: TaskName, profile: str | None = None) -> ChatTarget:
        name = self.default_profile if profile is None else profile
        if name not in self.profiles:
            raise ConfigError(f"unknown profile {name!r}")
        tasks = self.profiles[name]
        if task not in tasks:
            raise ConfigError(f"profile {name!r} has no target for task {task!r}")
        return tasks[task]


def load_models_config(path: Path = DEFAULT_CONFIG_PATH) -> ModelsConfig:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as err:
        raise ConfigError(f"{path.name}: invalid YAML: {err}") from err
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name}: config must be a mapping")
    try:
        return ModelsConfig.model_validate(raw)
    except ValidationError as err:
        raise ConfigError(f"{path.name}: invalid config: {err}") from err


class Message(_Strict):
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_call_id: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _tool_id_required(self) -> Self:
        if self.role == "tool" and not self.tool_call_id:
            raise ValueError("tool messages require tool_call_id")
        if self.role != "tool" and self.tool_call_id is not None:
            raise ValueError("tool_call_id is only valid for tool messages")
        return self


class ToolDef(_Strict):
    name: NonEmptyStr
    description: NonEmptyStr
    input_schema: dict[str, Any]


class ToolCall(_Strict):
    id: NonEmptyStr
    name: NonEmptyStr
    input: dict[str, Any]


class Usage(_Strict):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class ChatResponse(_Strict):
    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop_reason: str
    refused: bool = False
    usage: Usage
    model: str
    provider: str
    prompt_version: str
    cached: bool = False
    cost_usd: float = Field(default=0.0, ge=0.0)


class EmbedResponse(_Strict):
    vectors: list[list[float]]
    model: str
    provider: str
    cached: bool = False


class ProviderChatResult(_Strict):
    """Raw provider response before caching and budget accounting."""

    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop_reason: str
    usage: Usage


class ChatProvider(Protocol):
    def complete(
        self,
        *,
        target: ChatTarget,
        system: str | None,
        messages: Sequence[Message],
        tools: Sequence[ToolDef],
        max_tokens: int,
    ) -> ProviderChatResult: ...


class EmbedProvider(Protocol):
    def embed(self, *, target: EmbedTarget, texts: Sequence[str]) -> list[list[float]]: ...


class DiskCache:
    """Content-addressed JSON cache on disk with atomic writes."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @staticmethod
    def hash_payload(payload: Mapping[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _path(self, namespace: str, key: str) -> Path:
        return self.root / namespace / f"{key}.json"

    def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        path = self._path(namespace, key)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def set(self, namespace: str, key: str, value: Mapping[str, Any]) -> None:
        path = self._path(namespace, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(data)
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise


class BudgetLedger:
    """Append-only JSONL spend ledger enforcing a hard USD cap before billed calls."""

    def __init__(self, path: Path, cap_usd: float) -> None:
        self.path = path
        self.cap_usd = cap_usd

    def spent_usd(self) -> float:
        if not self.path.is_file():
            return 0.0
        total = 0.0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            total += float(entry["cost_usd"])
        return total

    def check_before_call(self, estimated_cost_usd: float) -> None:
        spent = self.spent_usd()
        if spent >= self.cap_usd or spent + estimated_cost_usd > self.cap_usd:
            raise BudgetExceededError(
                f"budget cap ${self.cap_usd:.4f} would be exceeded "
                f"(spent=${spent:.4f}, estimated=${estimated_cost_usd:.4f})"
            )

    def record(
        self,
        *,
        task: str,
        provider: str,
        model: str,
        prompt_version: str,
        usage: Usage,
        cost_usd: float,
    ) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "task": task,
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost_usd": round(cost_usd, 8),
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")


class AnthropicChatProvider:
    """Chat adapter using the official ``anthropic`` SDK for both Claude and Ollama."""

    def __init__(self, env: Mapping[str, str] | None = None) -> None:
        self._env = env

    def complete(
        self,
        *,
        target: ChatTarget,
        system: str | None,
        messages: Sequence[Message],
        tools: Sequence[ToolDef],
        max_tokens: int,
    ) -> ProviderChatResult:
        api_key = target.resolved_api_key(self._env)
        base_url = target.resolved_base_url(self._env)
        client_kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url
        client = anthropic.Anthropic(**client_kwargs)

        api_messages: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "tool":
                api_messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.tool_call_id,
                                "content": msg.content,
                            }
                        ],
                    }
                )
            else:
                api_messages.append({"role": msg.role, "content": msg.content})

        req: dict[str, Any] = {
            "model": target.model,
            "max_tokens": max_tokens,
            "messages": api_messages,
        }
        if system is not None:
            req["system"] = system
        if target.provider == "anthropic":
            req["output_config"] = {"effort": target.effort}
        if tools:
            req["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.input_schema,
                }
                for t in tools
            ]
            req["tool_choice"] = {"type": "auto"}

        response = client.messages.create(**req)
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in response.content:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                text_parts.append(block.text)
            elif block_type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        input=dict(block.input),
                    )
                )
        return ProviderChatResult(
            text="\n".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=response.stop_reason or "end_turn",
            usage=Usage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            ),
        )


class OllamaEmbedProvider:
    """Embeddings adapter calling Ollama's ``/api/embed`` endpoint."""

    def __init__(self, env: Mapping[str, str] | None = None, timeout_s: float = 60.0) -> None:
        self._env = env
        self._timeout_s = timeout_s

    def embed(self, *, target: EmbedTarget, texts: Sequence[str]) -> list[list[float]]:
        base_url = target.resolved_base_url(self._env).rstrip("/")
        url = f"{base_url}/api/embed"
        body = json.dumps({"model": target.model, "input": list(texts)}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self._timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise LlmError(f"unexpected embed response from {url}")
        return [[float(x) for x in vec] for vec in embeddings]


def _identity_redactor(text: str) -> str:
    return text


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


class LLMClient:
    """Single entry point for chat and embeddings with redaction, caching and budget cap."""

    def __init__(
        self,
        config: ModelsConfig | None = None,
        *,
        profile: str | None = None,
        chat_provider: ChatProvider | None = None,
        embed_provider: EmbedProvider | None = None,
        redactor: Redactor = _identity_redactor,
        cache: DiskCache | None = None,
        ledger: BudgetLedger | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.config = load_models_config() if config is None else config
        self.profile = self.config.default_profile if profile is None else profile
        if self.profile not in self.config.profiles:
            raise ConfigError(f"unknown profile {self.profile!r}")
        self._chat_provider = (
            AnthropicChatProvider(env=env) if chat_provider is None else chat_provider
        )
        self._embed_provider = (
            OllamaEmbedProvider(env=env) if embed_provider is None else embed_provider
        )
        self._redactor = redactor
        self.cache = DiskCache(Path(self.config.cache_dir)) if cache is None else cache
        self.ledger = (
            BudgetLedger(Path(self.config.budget.ledger_path), self.config.budget.cap_usd)
            if ledger is None
            else ledger
        )

    def _redact(self, text: str) -> str:
        """Single choke point for all outgoing prompt text."""
        return self._redactor(text)

    def chat(
        self,
        task: TaskName,
        prompt: RenderedPrompt,
        *,
        system: RenderedPrompt | None = None,
        history: Sequence[Message] = (),
        tools: Sequence[ToolDef] = (),
        tool_choice: Literal["auto", "any", "tool"] = "auto",
        max_tokens: int | None = None,
    ) -> ChatResponse:
        if tool_choice != "auto":
            raise UnsupportedOptionError(
                f"forced tool_choice={tool_choice!r} is disallowed (see decisions 0005/0006)"
            )
        target = self.config.target_for(task, profile=self.profile)
        effective_max_tokens = target.max_tokens if max_tokens is None else max_tokens

        redacted_system = self._redact(system.text) if system is not None else None
        redacted_messages = [
            Message(
                role=m.role,
                content=self._redact(m.content),
                tool_call_id=m.tool_call_id,
            )
            for m in history
        ]
        redacted_messages.append(Message(role="user", content=self._redact(prompt.text)))

        prompt_version = (
            f"{system.version_id}+{prompt.version_id}" if system is not None else prompt.version_id
        )
        cache_key = self.cache.hash_payload(
            {
                "provider": target.provider,
                "model": target.model,
                "effort": target.effort,
                "max_tokens": effective_max_tokens,
                "prompt_version": prompt_version,
                "system": redacted_system,
                "messages": [m.model_dump() for m in redacted_messages],
                "tools": [t.model_dump() for t in tools],
            }
        )

        cached = self.cache.get("chat", cache_key)
        if cached is not None:
            return ChatResponse.model_validate({**cached, "cached": True, "cost_usd": 0.0})

        if target.billed:
            rates = self.config.pricing_per_million[target.model]
            all_input_text = (redacted_system or "") + "\n".join(
                m.content for m in redacted_messages
            )
            est_cost = rates.cost_usd(_estimate_tokens(all_input_text), effective_max_tokens)
            self.ledger.check_before_call(est_cost)

        raw = self._chat_provider.complete(
            target=target,
            system=redacted_system,
            messages=redacted_messages,
            tools=tools,
            max_tokens=effective_max_tokens,
        )

        cost_usd = 0.0
        if target.billed:
            rates = self.config.pricing_per_million[target.model]
            cost_usd = rates.cost_usd(raw.usage.input_tokens, raw.usage.output_tokens)
            self.ledger.record(
                task=task,
                provider=target.provider,
                model=target.model,
                prompt_version=prompt_version,
                usage=raw.usage,
                cost_usd=cost_usd,
            )

        response = ChatResponse(
            text=raw.text,
            tool_calls=raw.tool_calls,
            stop_reason=raw.stop_reason,
            refused=(raw.stop_reason == "refusal"),
            usage=raw.usage,
            model=target.model,
            provider=target.provider,
            prompt_version=prompt_version,
            cached=False,
            cost_usd=cost_usd,
        )
        self.cache.set("chat", cache_key, response.model_dump())
        return response

    def embed(self, texts: Sequence[str]) -> EmbedResponse:
        target = self.config.embeddings
        redacted = [self._redact(t) for t in texts]
        cache_key = self.cache.hash_payload(
            {
                "provider": target.provider,
                "model": target.model,
                "texts": redacted,
            }
        )
        cached = self.cache.get("embed", cache_key)
        if cached is not None:
            return EmbedResponse.model_validate({**cached, "cached": True})

        vectors = self._embed_provider.embed(target=target, texts=redacted)
        response = EmbedResponse(
            vectors=vectors,
            model=target.model,
            provider=target.provider,
            cached=False,
        )
        self.cache.set("embed", cache_key, response.model_dump())
        return response

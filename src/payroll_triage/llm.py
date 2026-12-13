"""Thin LLM client: config-driven providers, disk cache, budget cap and redaction choke point.

Design follows ``docs/decisions/0005-claude-as-hosted-model.md`` and
``docs/decisions/0006-model-per-task.md``:
- One chat protocol (the Anthropic Messages API via the ``anthropic`` SDK) covers both hosted
  Claude models and local Ollama models.
- Embeddings use Ollama's ``/api/embed`` endpoint.
- Every outgoing text (system prompt, messages, tool arguments, tool descriptions/schema text,
  and embedding inputs) passes through one redaction choke point before caching and dispatch.
- Responses are cached on disk by canonical SHA-256 hash (including endpoint fingerprint).
- A lock-protected JSONL budget ledger reserves estimated spend atomically before every
  uncached billed call and reconciles actual usage afterward.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, Self

import anthropic
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from payroll_triage.privacy import redact
from payroll_triage.prompts import RenderedPrompt
from payroll_triage.schemas import NonEmptyStr

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "models.yaml"
CACHE_FORMAT_VERSION = 2

ProviderName = Literal["anthropic", "ollama"]
TaskName = Literal["generate", "triage", "judge"]
EffortLevel = Literal["low", "medium", "high"]
Redactor = Callable[[str], str]

_SCHEMA_TEXT_KEYS = frozenset({"description", "title", "$comment"})
_SCHEMA_EXAMPLE_KEYS = frozenset({"examples"})


class LlmError(RuntimeError):
    """Base error for LLM client failures."""


class ConfigError(LlmError):
    """Model configuration file is missing or invalid."""


class MissingApiKeyError(LlmError):
    """Required API key environment variable is unset or empty."""


class BudgetExceededError(LlmError):
    """A billed call would exceed the project or per-run USD budget cap."""


class LedgerError(LlmError):
    """Budget ledger file is corrupted or contains invalid monetary values."""


class ProviderError(LlmError):
    """Upstream model or embedding provider failed or returned invalid data."""


class UnsupportedOptionError(LlmError):
    """An option disallowed by project decisions (e.g. forced tool_choice) was requested."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ModelRates(_Strict):
    """USD price per 1,000,000 tokens."""

    input: float = Field(ge=0.0)
    output: float = Field(ge=0.0)

    @model_validator(mode="after")
    def _finite(self) -> Self:
        if not (math.isfinite(self.input) and math.isfinite(self.output)):
            raise ValueError("model rates must be finite")
        return self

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
    billed: bool | None = None

    @model_validator(mode="after")
    def _check_provider_fields(self) -> Self:
        if self.provider == "anthropic":
            if not self.api_key_env:
                raise ValueError("anthropic targets must set api_key_env")
            if self.billed is False:
                raise ValueError("anthropic targets must be billed=True")
        if self.provider == "ollama":
            if not (self.base_url or self.base_url_env):
                raise ValueError("ollama targets must set base_url or base_url_env")
            if self.billed is True:
                raise ValueError("ollama targets must be billed=False")
        return self

    @property
    def is_billed(self) -> bool:
        return self.provider == "anthropic"

    def resolved_base_url(self, env: Mapping[str, str] | None = None) -> str | None:
        source = os.environ if env is None else env
        if self.base_url_env:
            override = source.get(self.base_url_env, "").strip()
            if override:
                return override
        if self.provider == "ollama" and not self.base_url:
            raise ConfigError(
                f"ollama target {self.model} has no base_url and {self.base_url_env} is unset"
            )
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
    base_url: NonEmptyStr | None = None
    base_url_env: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _has_endpoint(self) -> Self:
        if not (self.base_url or self.base_url_env):
            raise ValueError("embedding target must set base_url or base_url_env")
        return self

    def resolved_base_url(self, env: Mapping[str, str] | None = None) -> str:
        source = os.environ if env is None else env
        if self.base_url_env:
            override = source.get(self.base_url_env, "").strip()
            if override:
                return override
        if not self.base_url:
            raise ConfigError(
                f"embedding target {self.model} has no base_url and {self.base_url_env} is unset"
            )
        return self.base_url


class BudgetConfig(_Strict):
    cap_usd: float = Field(gt=0.0)
    per_run_cap_usd: float | None = Field(default=None, gt=0.0)
    ledger_path: NonEmptyStr = "out/budget.jsonl"

    @model_validator(mode="after")
    def _finite(self) -> Self:
        if not math.isfinite(self.cap_usd):
            raise ValueError("cap_usd must be finite")
        if self.per_run_cap_usd is not None:
            if not math.isfinite(self.per_run_cap_usd):
                raise ValueError("per_run_cap_usd must be finite")
            if self.per_run_cap_usd > self.cap_usd:
                raise ValueError("per_run_cap_usd cannot exceed cap_usd")
        return self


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
                if target.is_billed and target.model not in self.pricing_per_million:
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


def _resolve_repo_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else REPO_ROOT / path


def _endpoint_fingerprint(provider: str, base_url: str | None) -> str:
    """Credential-free endpoint identifier for cache keys (scheme + host + port)."""
    if not base_url:
        return f"{provider}:default"
    parsed = urllib.parse.urlsplit(base_url)
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port is not None else ""
    scheme = parsed.scheme or "http"
    return f"{provider}:{scheme}://{host}{port}"


class ToolCall(_Strict):
    id: NonEmptyStr
    name: NonEmptyStr
    input: dict[str, Any]


class Message(_Strict):
    role: Literal["user", "assistant", "tool"]
    content: str = ""
    tool_call_id: NonEmptyStr | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_roles(self) -> Self:
        if self.role == "tool":
            if not self.tool_call_id:
                raise ValueError("tool messages require tool_call_id")
            if self.tool_calls:
                raise ValueError("tool messages cannot contain tool_calls")
        else:
            if self.tool_call_id is not None:
                raise ValueError("tool_call_id is only valid for tool messages")
        if self.role == "user" and self.tool_calls:
            raise ValueError("user messages cannot contain tool_calls")
        if self.role == "assistant" and not self.content and not self.tool_calls:
            raise ValueError("assistant messages require content or tool_calls")
        return self


class ToolDef(_Strict):
    name: NonEmptyStr
    description: NonEmptyStr
    input_schema: dict[str, Any]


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
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError, json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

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
    """Lock-protected JSONL spend ledger with atomic pre-call reservations."""

    def __init__(self, path: Path, cap_usd: float, per_run_cap_usd: float | None = None) -> None:
        if not math.isfinite(cap_usd) or cap_usd <= 0.0:
            raise ConfigError(f"cap_usd must be finite and positive, got {cap_usd!r}")
        if per_run_cap_usd is not None and (
            not math.isfinite(per_run_cap_usd) or per_run_cap_usd <= 0.0
        ):
            raise ConfigError(
                f"per_run_cap_usd must be finite and positive, got {per_run_cap_usd!r}"
            )
        self.path = path
        self.cap_usd = cap_usd
        self.per_run_cap_usd = per_run_cap_usd
        self._lock_path = path.with_name(f"{path.name}.lock")
        self._pending_path = path.with_name(f"{path.name}.pending.json")

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    def _read_spent_unlocked(self) -> float:
        if not self.path.is_file():
            return 0.0
        total = 0.0
        for lineno, raw_line in enumerate(
            self.path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as err:
                raise LedgerError(f"{self.path}:{lineno}: malformed JSON: {err}") from err
            if not isinstance(entry, dict) or "cost_usd" not in entry:
                raise LedgerError(f"{self.path}:{lineno}: missing cost_usd")
            raw_cost = entry["cost_usd"]
            if isinstance(raw_cost, bool) or not isinstance(raw_cost, (int, float)):
                raise LedgerError(f"{self.path}:{lineno}: invalid cost_usd {raw_cost!r}")
            cost = float(raw_cost)
            if not math.isfinite(cost) or cost < 0.0:
                raise LedgerError(f"{self.path}:{lineno}: cost_usd must be finite and >= 0")
            total += cost
        return total

    def _read_pending_unlocked(self) -> dict[str, float]:
        if not self._pending_path.is_file():
            return {}
        try:
            data = json.loads(self._pending_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            raise LedgerError(f"{self._pending_path}: malformed JSON: {err}") from err
        if not isinstance(data, dict):
            raise LedgerError(f"{self._pending_path}: expected JSON object")
        result: dict[str, float] = {}
        for key, val in data.items():
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise LedgerError(f"{self._pending_path}: invalid reservation {val!r}")
            amount = float(val)
            if not math.isfinite(amount) or amount < 0.0:
                raise LedgerError(f"{self._pending_path}: reservation must be finite and >= 0")
            result[str(key)] = amount
        return result

    def _write_pending_unlocked(self, pending: Mapping[str, float]) -> None:
        if not pending:
            self._pending_path.unlink(missing_ok=True)
            return
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(pending, sort_keys=True) + "\n")
            os.replace(tmp_name, self._pending_path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    def spent_usd(self) -> float:
        with self._locked():
            return self._read_spent_unlocked()

    def reserve(
        self,
        estimated_cost_usd: float,
        *,
        run_spent_usd: float = 0.0,
    ) -> str:
        """Atomically check caps and reserve ``estimated_cost_usd`` before dispatch."""
        if not math.isfinite(estimated_cost_usd) or estimated_cost_usd < 0.0:
            raise LedgerError(f"estimated_cost_usd must be finite and >= 0: {estimated_cost_usd!r}")
        with self._locked():
            spent = self._read_spent_unlocked()
            pending = self._read_pending_unlocked()
            pending_total = sum(pending.values())
            committed_and_pending = spent + pending_total
            if (
                committed_and_pending >= self.cap_usd
                or committed_and_pending + estimated_cost_usd > self.cap_usd
            ):
                raise BudgetExceededError(
                    f"project budget cap ${self.cap_usd:.4f} would be exceeded "
                    f"(spent=${spent:.4f}, pending=${pending_total:.4f}, "
                    f"estimated=${estimated_cost_usd:.4f})"
                )
            if self.per_run_cap_usd is not None and (
                run_spent_usd >= self.per_run_cap_usd
                or run_spent_usd + estimated_cost_usd > self.per_run_cap_usd
            ):
                raise BudgetExceededError(
                    f"per-run budget cap ${self.per_run_cap_usd:.4f} would be exceeded "
                    f"(run_spent=${run_spent_usd:.4f}, estimated=${estimated_cost_usd:.4f})"
                )
            res_id = uuid.uuid4().hex
            pending[res_id] = estimated_cost_usd
            self._write_pending_unlocked(pending)
            return res_id

    def release(self, reservation_id: str) -> None:
        with self._locked():
            pending = self._read_pending_unlocked()
            if reservation_id in pending:
                del pending[reservation_id]
                self._write_pending_unlocked(pending)

    def commit(
        self,
        reservation_id: str,
        *,
        task: str,
        provider: str,
        model: str,
        prompt_version: str,
        usage: Usage,
        cost_usd: float,
    ) -> None:
        if not math.isfinite(cost_usd) or cost_usd < 0.0:
            raise LedgerError(f"cost_usd must be finite and >= 0: {cost_usd!r}")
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
        with self._locked():
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
                fh.flush()
            pending = self._read_pending_unlocked()
            pending.pop(reservation_id, None)
            self._write_pending_unlocked(pending)


def _serialize_anthropic_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    """Convert internal ``Message`` list into Anthropic Messages API format.

    Preserves ordered assistant ``text`` + ``tool_use`` blocks and groups consecutive
    ``tool`` messages into a single ``user`` turn of ``tool_result`` blocks.
    """
    api_messages: list[dict[str, Any]] = []
    idx = 0
    while idx < len(messages):
        msg = messages[idx]
        if msg.role == "tool":
            blocks: list[dict[str, Any]] = []
            while idx < len(messages) and messages[idx].role == "tool":
                tmsg = messages[idx]
                blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tmsg.tool_call_id,
                        "content": tmsg.content,
                    }
                )
                idx += 1
            api_messages.append({"role": "user", "content": blocks})
            continue
        if msg.role == "assistant" and msg.tool_calls:
            blocks = []
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            for tc in msg.tool_calls:
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.input,
                    }
                )
            api_messages.append({"role": "assistant", "content": blocks})
        else:
            api_messages.append({"role": msg.role, "content": msg.content})
        idx += 1
    return api_messages


class AnthropicChatProvider:
    """Chat adapter using the official ``anthropic`` SDK for both Claude and Ollama."""

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._env = env
        self._client_factory = anthropic.Anthropic if client_factory is None else client_factory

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
        client = self._client_factory(**client_kwargs)

        req: dict[str, Any] = {
            "model": target.model,
            "max_tokens": max_tokens,
            "messages": _serialize_anthropic_messages(messages),
        }
        if system is not None:
            req["system"] = system
        if target.provider == "anthropic":
            req["output_config"] = {"effort": target.effort}
        if tools:
            serialized_tools: list[dict[str, Any]] = []
            for t in tools:
                tool_dict: dict[str, Any] = {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.input_schema,
                }
                if target.provider == "anthropic":
                    tool_dict["strict"] = True
                serialized_tools.append(tool_dict)
            req["tools"] = serialized_tools
            req["tool_choice"] = {"type": "auto"}

        try:
            response = client.messages.create(**req)
        except Exception as err:
            raise ProviderError(
                f"{target.provider} chat request failed for {target.model}: {err}"
            ) from err

        try:
            text_parts: list[str] = []
            tool_calls: list[ToolCall] = []
            for block in response.content:
                block_type = getattr(block, "type", None)
                if block_type == "text":
                    text_parts.append(str(block.text))
                elif block_type == "tool_use":
                    tool_calls.append(
                        ToolCall(
                            id=block.id,
                            name=block.name,
                            input=dict(block.input),
                        )
                    )
            usage = Usage(
                input_tokens=int(response.usage.input_tokens),
                output_tokens=int(response.usage.output_tokens),
            )
            stop_reason = str(response.stop_reason or "end_turn")
        except Exception as err:
            raise ProviderError(
                f"{target.provider} returned malformed chat response for {target.model}: {err}"
            ) from err

        return ProviderChatResult(
            text="\n".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            usage=usage,
        )


def _validate_embeddings(raw: Any, expected_count: int, url: str) -> list[list[float]]:
    if not isinstance(raw, list) or len(raw) != expected_count:
        raise ProviderError(f"unexpected embed response count from {url}")
    vectors: list[list[float]] = []
    expected_dim: int | None = None
    for idx, vec in enumerate(raw):
        if not isinstance(vec, list) or not vec:
            raise ProviderError(f"empty or non-list embedding at index {idx} from {url}")
        if expected_dim is None:
            expected_dim = len(vec)
        elif len(vec) != expected_dim:
            raise ProviderError(
                f"inconsistent embedding dimension at index {idx} from {url}: "
                f"got {len(vec)}, expected {expected_dim}"
            )
        floats: list[float] = []
        for val in vec:
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ProviderError(f"non-numeric embedding value at index {idx} from {url}")
            fval = float(val)
            if not math.isfinite(fval):
                raise ProviderError(f"non-finite embedding value at index {idx} from {url}")
            floats.append(fval)
        vectors.append(floats)
    return vectors


class OllamaEmbedProvider:
    """Embeddings adapter calling Ollama's ``/api/embed`` endpoint."""

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        timeout_s: float = 60.0,
        urlopen: Callable[..., Any] | None = None,
    ) -> None:
        self._env = env
        self._timeout_s = timeout_s
        self._urlopen = urllib.request.urlopen if urlopen is None else urlopen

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
        try:
            with self._urlopen(request, timeout=self._timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as err:
            raise ProviderError(f"ollama embed request failed at {url}: {err}") from err
        if not isinstance(data, dict):
            raise ProviderError(f"unexpected non-object embed response from {url}")
        return _validate_embeddings(data.get("embeddings"), len(texts), url)


def _identity_redactor(text: str) -> str:
    return text


def _redact_nested_strings(value: Any, redact: Redactor) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_nested_strings(v, redact) for v in value]
    if isinstance(value, dict):
        return {k: _redact_nested_strings(v, redact) for k, v in value.items()}
    return value


def _redact_schema(schema: Any, redact: Redactor) -> Any:
    """Recursively redact free-text fields in a JSON Schema while keeping structure intact."""
    if isinstance(schema, list):
        return [_redact_schema(item, redact) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, val in schema.items():
        if key in _SCHEMA_TEXT_KEYS and isinstance(val, str):
            out[key] = redact(val)
        elif key in _SCHEMA_EXAMPLE_KEYS:
            out[key] = _redact_nested_strings(val, redact)
        elif key == "default" and isinstance(val, str):
            out[key] = redact(val)
        else:
            out[key] = _redact_schema(val, redact)
    return out


def _redact_tool_def(tool: ToolDef, redact: Redactor) -> ToolDef:
    return ToolDef(
        name=tool.name,
        description=redact(tool.description),
        input_schema=_redact_schema(tool.input_schema, redact),
    )


def _redact_message(msg: Message, redact: Redactor) -> Message:
    return Message(
        role=msg.role,
        content=redact(msg.content) if msg.content else "",
        tool_call_id=msg.tool_call_id,
        tool_calls=[
            ToolCall(
                id=tc.id,
                name=tc.name,
                input=_redact_nested_strings(tc.input, redact),
            )
            for tc in msg.tool_calls
        ],
    )


def _estimate_request_input_tokens(
    *,
    system: str | None,
    messages: Sequence[Message],
    tools: Sequence[ToolDef],
) -> int:
    """Conservative input token estimate covering system, messages, tools and framing."""
    payload = {
        "system": system,
        "messages": [m.model_dump() for m in messages],
        "tools": [t.model_dump() for t in tools],
    }
    raw_bytes = len(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    # ~2 UTF-8 bytes per token is a conservative upper bound across English, Finnish and JSON,
    # plus 256 tokens for message/tool framing overhead.
    return max(1, (raw_bytes + 1) // 2) + 256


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
        self._env = env
        self._chat_provider = (
            AnthropicChatProvider(env=env) if chat_provider is None else chat_provider
        )
        self._embed_provider = (
            OllamaEmbedProvider(env=env) if embed_provider is None else embed_provider
        )
        self._redactor = redactor
        self.cache = (
            DiskCache(_resolve_repo_path(self.config.cache_dir)) if cache is None else cache
        )
        self.ledger = (
            BudgetLedger(
                _resolve_repo_path(self.config.budget.ledger_path),
                self.config.budget.cap_usd,
                per_run_cap_usd=self.config.budget.per_run_cap_usd,
            )
            if ledger is None
            else ledger
        )
        self._run_spent_usd = 0.0

    def _redact(self, text: str) -> str:
        """Single choke point for all outgoing text."""
        return redact(self._redactor(text))

    def chat(
        self,
        task: TaskName,
        prompt: RenderedPrompt | None = None,
        *,
        system: RenderedPrompt | None = None,
        history: Sequence[Message] = (),
        prompt_version: str | None = None,
        tools: Sequence[ToolDef] = (),
        tool_choice: Literal["auto", "any", "tool"] = "auto",
        max_tokens: int | None = None,
        remaining_usd: float | None = None,
    ) -> ChatResponse:
        if tool_choice != "auto":
            raise UnsupportedOptionError(
                f"forced tool_choice={tool_choice!r} is disallowed (see decisions 0005/0006)"
            )
        if prompt is None and not history:
            raise ValueError("chat requires either prompt or non-empty history")
        if prompt is None and prompt_version is None and system is None:
            raise ValueError("continuing without prompt requires prompt_version or system")

        target = self.config.target_for(task, profile=self.profile)
        effective_max_tokens = target.max_tokens if max_tokens is None else max_tokens
        if isinstance(effective_max_tokens, bool) or effective_max_tokens < 1:
            raise ValueError(f"max_tokens must be a positive integer, got {effective_max_tokens!r}")

        redacted_system = self._redact(system.text) if system is not None else None
        redacted_messages = [_redact_message(m, self._redact) for m in history]
        if prompt is not None:
            redacted_messages.append(Message(role="user", content=self._redact(prompt.text)))
        redacted_tools = [_redact_tool_def(t, self._redact) for t in tools]

        if prompt_version is not None:
            effective_prompt_version = prompt_version
        elif system is not None and prompt is not None:
            effective_prompt_version = f"{system.version_id}+{prompt.version_id}"
        elif prompt is not None:
            effective_prompt_version = prompt.version_id
        else:
            assert system is not None
            effective_prompt_version = system.version_id

        endpoint = _endpoint_fingerprint(target.provider, target.resolved_base_url(self._env))
        cache_key = self.cache.hash_payload(
            {
                "cache_version": CACHE_FORMAT_VERSION,
                "endpoint": endpoint,
                "provider": target.provider,
                "model": target.model,
                "effort": target.effort,
                "max_tokens": effective_max_tokens,
                "prompt_version": effective_prompt_version,
                "system": redacted_system,
                "messages": [m.model_dump() for m in redacted_messages],
                "tools": [t.model_dump() for t in redacted_tools],
            }
        )

        cached = self.cache.get("chat", cache_key)
        if cached is not None:
            try:
                return ChatResponse.model_validate({**cached, "cached": True, "cost_usd": 0.0})
            except ValidationError:
                pass  # treat schema-invalid cache entry as a recoverable miss

        reservation_id: str | None = None
        if target.is_billed:
            rates = self.config.pricing_per_million[target.model]
            est_input = _estimate_request_input_tokens(
                system=redacted_system,
                messages=redacted_messages,
                tools=redacted_tools,
            )
            est_cost = rates.cost_usd(est_input, effective_max_tokens)
            if remaining_usd is not None and est_cost > remaining_usd:
                raise BudgetExceededError("ticket budget exceeded")
            reservation_id = self.ledger.reserve(est_cost, run_spent_usd=self._run_spent_usd)

        try:
            raw = self._chat_provider.complete(
                target=target,
                system=redacted_system,
                messages=redacted_messages,
                tools=redacted_tools,
                max_tokens=effective_max_tokens,
            )
        except BaseException:
            if reservation_id is not None:
                self.ledger.release(reservation_id)
            raise

        cost_usd = 0.0
        if target.is_billed:
            assert reservation_id is not None
            rates = self.config.pricing_per_million[target.model]
            cost_usd = rates.cost_usd(raw.usage.input_tokens, raw.usage.output_tokens)
            self.ledger.commit(
                reservation_id,
                task=task,
                provider=target.provider,
                model=target.model,
                prompt_version=effective_prompt_version,
                usage=raw.usage,
                cost_usd=cost_usd,
            )
            self._run_spent_usd += cost_usd

        refused = raw.stop_reason == "refusal"
        response = ChatResponse(
            text=raw.text,
            tool_calls=[] if refused else raw.tool_calls,
            stop_reason=raw.stop_reason,
            refused=refused,
            usage=raw.usage,
            model=target.model,
            provider=target.provider,
            prompt_version=effective_prompt_version,
            cached=False,
            cost_usd=cost_usd,
        )
        self.cache.set("chat", cache_key, response.model_dump())
        return response

    def embed(self, texts: Sequence[str]) -> EmbedResponse:
        target = self.config.embeddings
        redacted = [self._redact(t) for t in texts]
        endpoint = _endpoint_fingerprint(target.provider, target.resolved_base_url(self._env))
        cache_key = self.cache.hash_payload(
            {
                "cache_version": CACHE_FORMAT_VERSION,
                "endpoint": endpoint,
                "provider": target.provider,
                "model": target.model,
                "texts": redacted,
            }
        )
        cached = self.cache.get("embed", cache_key)
        if cached is not None:
            try:
                return EmbedResponse.model_validate({**cached, "cached": True})
            except ValidationError:
                pass  # treat schema-invalid cache entry as a recoverable miss

        vectors = self._embed_provider.embed(target=target, texts=redacted)
        validated = _validate_embeddings(vectors, len(redacted), endpoint)
        response = EmbedResponse(
            vectors=validated,
            model=target.model,
            provider=target.provider,
            cached=False,
        )
        self.cache.set("embed", cache_key, response.model_dump())
        return response

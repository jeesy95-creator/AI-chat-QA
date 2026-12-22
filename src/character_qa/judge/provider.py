"""Provider-independent judge request interface, a Mock provider and an Anthropic adapter.

* :class:`Provider` is the only thing the runner talks to. Any LLM API can be added
  by implementing ``name`` and ``complete(request) -> JudgeResponse``.
* :class:`MockProvider` never calls a network; it is used by tests and ``--provider mock``.
* :class:`AnthropicProvider` calls Claude through the official ``anthropic`` SDK
  (optional extra ``character-qa[llm]``). Credentials come from the environment
  (``ANTHROPIC_API_KEY`` or an ``ant auth login`` profile); nothing is hard-coded.
* :class:`CostGuard` caps the number of requests and the estimated spend *before* a
  request is sent.

API failures are reported as ``JudgeResponse.error`` and are never turned into a
verdict about the character.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

PRICING_PATH = Path(__file__).resolve().parents[3] / "configs" / "judge" / "pricing.json"


@dataclass(frozen=True)
class JudgeRequest:
    request_id: str
    system: str
    user: str
    output_schema: dict[str, Any]
    model: str
    max_tokens: int = 16000
    effort: str | None = "high"
    prompt_version: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class JudgeResponse:
    text: str | None
    model_requested: str
    model_served: str | None
    usage: TokenUsage
    latency_ms: int
    stop_reason: str | None = None
    error: str | None = None  # e.g. "RATE_LIMIT", "AUTH", "CONNECTION", "REFUSAL", "MAX_TOKENS"; None = ok
    error_detail: str | None = None
    provider_request_id: str | None = None
    cost_usd: float = 0.0


class Provider(Protocol):
    name: str

    def complete(self, request: JudgeRequest) -> JudgeResponse: ...


def load_pricing(path: Path = PRICING_PATH) -> dict[str, dict[str, float | None]]:
    return json.loads(path.read_text("utf-8"))["models"]


def estimate_cost(model: str, usage: TokenUsage, pricing: dict[str, dict[str, float | None]] | None = None) -> float:
    """USD estimate from token usage (unknown model -> NaN so it is never mistaken for free)."""
    pricing = pricing if pricing is not None else load_pricing()
    p = pricing.get(model)
    if p is None:
        return float("nan")
    cache_read = p["cache_read"] if p.get("cache_read") is not None else p["input"]
    cache_write = p["cache_write"] if p.get("cache_write") is not None else p["input"] * 1.25
    return (usage.input_tokens * p["input"] + usage.output_tokens * p["output"]
            + usage.cache_read_input_tokens * cache_read + usage.cache_creation_input_tokens * cache_write) / 1_000_000


def rough_token_estimate(text: str) -> int:
    """Upper-leaning estimate for budgeting before a call (Korean-heavy text: ~1 token per 1.5 chars)."""
    return int(len(text) / 1.5) + 50


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class CostGuard:
    """Request and cost cap. ``requests`` / ``spent_usd`` may start from earlier runs of the same
    experiment (``prior_*``), so an approved cap holds across runs, not per run."""
    max_requests: int
    max_cost_usd: float
    model: str
    pricing: dict[str, dict[str, float | None]] = field(default_factory=load_pricing)
    requests: int = 0
    spent_usd: float = 0.0
    prior_requests: int = 0
    prior_cost_usd: float = 0.0

    def __post_init__(self) -> None:
        self.requests += self.prior_requests
        self.spent_usd += self.prior_cost_usd

    def check(self, request: JudgeRequest) -> None:
        """Raise BudgetExceeded if this request could push the run over its limits (worst case)."""
        if self.requests >= self.max_requests:
            raise BudgetExceeded(f"max_requests {self.max_requests} reached")
        p = self.pricing.get(request.model)
        if p is None:
            raise BudgetExceeded(f"no pricing for model {request.model!r}; refusing to spend without a cost bound")
        worst = (rough_token_estimate(request.system + request.user) * p["input"] + request.max_tokens * p["output"]) / 1_000_000
        if self.spent_usd + worst > self.max_cost_usd:
            raise BudgetExceeded(f"worst-case cost {self.spent_usd + worst:.4f} USD would exceed max_cost_usd {self.max_cost_usd}")

    def record(self, response: JudgeResponse) -> None:
        self.requests += 1
        if response.cost_usd == response.cost_usd:  # not NaN
            self.spent_usd += response.cost_usd


# ---- Mock ---------------------------------------------------------------------


class MockProvider:
    """Deterministic provider for tests and dry pipelines. Never fabricates a judgement:
    the default responder answers UNDETERMINED ("mock run") quoting the target text."""

    name = "mock"

    def __init__(self, responder: Callable[[JudgeRequest], Any] | None = None, model: str = "mock"):
        self.responder = responder or default_mock_responder
        self.model = model
        self.calls: list[JudgeRequest] = []

    def complete(self, request: JudgeRequest) -> JudgeResponse:
        self.calls.append(request)
        start = time.perf_counter()
        out = self.responder(request)
        if isinstance(out, JudgeResponse):
            return out
        if isinstance(out, Exception):
            return JudgeResponse(None, request.model, None, TokenUsage(), 0, error="API_ERROR", error_detail=str(out))
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        usage = TokenUsage(input_tokens=rough_token_estimate(request.system + request.user), output_tokens=len(text) // 2)
        return JudgeResponse(text, request.model, self.model, usage, int((time.perf_counter() - start) * 1000),
                             stop_reason="end_turn", cost_usd=0.0)


def default_mock_responder(request: JudgeRequest) -> dict[str, Any]:
    md = request.metadata
    return {
        "indicator_id": md["metric_id"], "verdict": "UNDETERMINED", "target_range": md["target_range"],
        "evidence": [{"message_id": md["anchor_message_id"], "quote": md["anchor_quote"], "explanation": "mock: 평가 대상 위치 표시"}],
        "rationale": "Mock provider: 실제 판정을 하지 않음.", "uncertainty": {"level": "HIGH", "reasons": ["MOCK_RUN"]},
        "undetermined_reason": "MOCK_RUN", "rule_ids_applied": [], "guideline_refs": [], "severity": "NONE",
    }


# ---- Anthropic ----------------------------------------------------------------


class AnthropicProvider:
    """Claude via the official SDK, JSON-schema structured output (``output_config.format``).

    * thinking: adaptive (the default on current models; not configured here)
    * effort: ``output_config.effort`` (default ``high`` for judging)
    * server-side refusal fallback: on by default (``fallbacks: "default"``, beta). The model
      that actually served the answer is recorded (``model_served``); pass ``fallbacks=False``
      to require the requested model only.
    * the stable system prompt is marked for prompt caching.
    """

    name = "anthropic"

    def __init__(self, *, fallbacks: bool = True, client: Any = None, timeout: float = 600.0, max_retries: int = 2):
        if client is None:
            try:
                import anthropic
            except ImportError as e:  # pragma: no cover - depends on the optional extra
                raise RuntimeError("anthropic SDK is not installed: uv sync --extra llm") from e
            client = anthropic.Anthropic(timeout=timeout, max_retries=max_retries)
        self.client = client
        self.fallbacks = fallbacks
        self.pricing = load_pricing()

    def preflight(self, model: str) -> dict[str, Any]:
        """Check the model is available to these credentials (Models API; sends no evaluation data)."""
        try:
            m = self.client.models.retrieve(model)
        except Exception as e:
            return {"ok": False, "model": model, "error": _error_code(e), "detail": f"{type(e).__name__}: {e}"}
        return {"ok": getattr(m, "id", None) == model, "model": model, "id": getattr(m, "id", None),
                "display_name": getattr(m, "display_name", None)}

    def complete(self, request: JudgeRequest) -> JudgeResponse:
        params: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": [{"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": request.user}],
            "output_config": {"format": {"type": "json_schema", "schema": request.output_schema},
                              **({"effort": request.effort} if request.effort else {})},
        }
        start = time.perf_counter()
        try:
            if self.fallbacks:
                resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
            else:
                resp = self.client.messages.create(**params)
        except Exception as e:  # mapped below; never becomes a character verdict
            return JudgeResponse(None, request.model, None, TokenUsage(), int((time.perf_counter() - start) * 1000),
                                 error=_error_code(e), error_detail=f"{type(e).__name__}: {e}")
        latency = int((time.perf_counter() - start) * 1000)
        u = resp.usage
        usage = TokenUsage(input_tokens=u.input_tokens or 0, output_tokens=u.output_tokens or 0,
                           cache_read_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                           cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0)
        served = getattr(resp, "model", None)
        cost = estimate_cost(served or request.model, usage, self.pricing)
        stop = getattr(resp, "stop_reason", None)
        text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), None)
        error = None
        if stop == "refusal":
            error = "REFUSAL"
        elif stop == "max_tokens":
            error = "MAX_TOKENS"
        elif text is None:
            error = "NO_TEXT"
        return JudgeResponse(text if error is None else None, request.model, served, usage, latency, stop_reason=stop,
                             error=error, provider_request_id=getattr(resp, "_request_id", None) or getattr(resp, "id", None),
                             cost_usd=cost)


def _error_code(e: Exception) -> str:
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return "API_ERROR"
    for cls, code in ((anthropic.RateLimitError, "RATE_LIMIT"), (anthropic.AuthenticationError, "AUTH"),
                      (anthropic.PermissionDeniedError, "PERMISSION"), (anthropic.NotFoundError, "NOT_FOUND"),
                      (anthropic.BadRequestError, "BAD_REQUEST"), (anthropic.APITimeoutError, "TIMEOUT"),
                      (anthropic.APIConnectionError, "CONNECTION"), (anthropic.APIStatusError, "API_STATUS")):
        if isinstance(e, cls):
            return code
    return "API_ERROR"

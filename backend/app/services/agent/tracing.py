"""Observability layer for agent operations — OpenTelemetry-style span tracing."""
import time
import json
import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Callable

logger = logging.getLogger(__name__)

# In-memory ring buffer (last 500 spans). Persisted to DB when AgentTrace model available.
_spans: list["Span"] = []
_MAX_SPANS = 500
_trace_id_counter = 0


@dataclass
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    name: str
    kind: str  # "llm_call" | "tool_call" | "agent_step" | "planner" | "reflector"
    started_at: str
    ended_at: str = ""
    duration_ms: float = 0
    input_summary: str = ""
    output_summary: str = ""
    model: str = ""
    token_count: int = 0
    status: str = "ok"  # "ok" | "error"
    error: str = ""
    metadata: dict = field(default_factory=dict)


def _next_trace_id() -> str:
    global _trace_id_counter
    _trace_id_counter += 1
    return f"trace_{_trace_id_counter:06d}"


def _next_span_id() -> str:
    import uuid
    return uuid.uuid4().hex[:12]


def trace(name: str, kind: str = "agent_step"):
    """Decorator/context-manager factory for tracing agent operations."""

    def decorator(fn: Callable):
        async def wrapper(*args, **kwargs):
            span = Span(
                trace_id=_next_trace_id(),
                span_id=_next_span_id(),
                parent_id=None,
                name=f"{name}({fn.__name__})",
                kind=kind,
                started_at=datetime.now(timezone.utc).isoformat(),
                input_summary=_summarize_input(args, kwargs),
            )
            t0 = time.perf_counter()
            try:
                result = await fn(*args, **kwargs)
                span.output_summary = _summarize_output(result)
                span.status = "ok"
                return result
            except Exception as e:
                span.status = "error"
                span.error = str(e)[:500]
                raise
            finally:
                span.ended_at = datetime.now(timezone.utc).isoformat()
                span.duration_ms = (time.perf_counter() - t0) * 1000
                _record(span)

        return wrapper

    return decorator


class TraceContext:
    """Manually-managed span context for non-decorator usage."""

    def __init__(self, name: str, kind: str = "agent_step", parent: Span | None = None):
        self.span = Span(
            trace_id=_next_trace_id(),
            span_id=_next_span_id(),
            parent_id=parent.span_id if parent else None,
            name=name,
            kind=kind,
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        self._t0: float = 0

    async def __aenter__(self):
        self._t0 = time.perf_counter()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.span.ended_at = datetime.now(timezone.utc).isoformat()
        self.span.duration_ms = (time.perf_counter() - self._t0) * 1000
        if exc_type:
            self.span.status = "error"
            self.span.error = str(exc_val)[:500]
        _record(self.span)
        return False

    def set_model(self, model: str, tokens: int = 0):
        self.span.model = model
        self.span.token_count = tokens

    def set_output(self, summary: str):
        self.span.output_summary = summary[:500]


def trace_llm(name: str, model: str = ""):
    """Shorthand for LLM call tracing."""
    return TraceContext(name, kind="llm_call")

def trace_tool(name: str):
    """Shorthand for tool call tracing."""
    return TraceContext(name, kind="tool_call")


def _record(span: Span):
    _spans.append(span)
    if len(_spans) > _MAX_SPANS:
        _spans.pop(0)
    level = logging.WARNING if span.status == "error" else logging.DEBUG
    logger.log(level, f"[{span.kind}] {span.name} — {span.duration_ms:.0f}ms — {span.status}")


def get_recent_spans(limit: int = 50) -> list[dict]:
    """Return most recent spans as dicts."""
    return [_span_to_dict(s) for s in _spans[-limit:]]


def get_spans_by_trace(trace_id: str) -> list[dict]:
    return [_span_to_dict(s) for s in _spans if s.trace_id == trace_id]


def _span_to_dict(s: Span) -> dict:
    return {
        "trace_id": s.trace_id,
        "span_id": s.span_id,
        "parent_id": s.parent_id,
        "name": s.name,
        "kind": s.kind,
        "started_at": s.started_at,
        "ended_at": s.ended_at,
        "duration_ms": round(s.duration_ms, 2),
        "input_summary": s.input_summary,
        "output_summary": s.output_summary,
        "model": s.model,
        "token_count": s.token_count,
        "status": s.status,
        "error": s.error,
        "metadata": s.metadata,
    }


def _summarize_input(args, kwargs) -> str:
    parts = []
    for a in args:
        s = str(a)
        parts.append(s[:200] + "..." if len(s) > 200 else s)
    for k, v in kwargs.items():
        s = str(v)
        parts.append(f"{k}={s[:200]}{'...' if len(s) > 200 else ''}")
    return "; ".join(parts)[:500]


def _summarize_output(result) -> str:
    if result is None:
        return "None"
    if isinstance(result, dict):
        keys = list(result.keys())
        return f"dict with keys: {keys}"
    if isinstance(result, list):
        return f"list[{len(result)}]"
    if isinstance(result, str):
        return result[:200] + "..." if len(result) > 200 else result
    return str(result)[:300]

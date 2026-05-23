"""Agent Framework — 2026 Agent Harness Pattern

ReAct loop, Plan-then-Execute, Reflexion, tool registry, memory, streaming, tracing.

Usage:
    from app.services.agent import (
        BaseAgent, SimpleAgent, PlanAndExecuteAgent, ReflexionAgent,
        ToolRegistry, Tool, ToolResult,
        AgentMemory, AgentConfig,
        create_default_registry,
        trace, trace_llm, trace_tool, TraceContext, get_recent_spans,
        stream_agent_run, progress_stream, token_stream,
    )
"""

from .base import BaseAgent, SimpleAgent, AgentConfig, AgentError
from .tools import Tool, ToolRegistry, ToolResult, create_default_registry
from .memory import AgentMemory, WorkingMemory, EpisodicMemory, SemanticMemory
from .planner import PlanAndExecuteAgent
from .reflector import ReflexionAgent, ReflectorResult
from .streaming import stream_agent_run, progress_stream, token_stream, sse_event
from .tracing import (
    trace, trace_llm, trace_tool, TraceContext, Span,
    get_recent_spans, get_spans_by_trace,
)

__all__ = [
    "BaseAgent",
    "SimpleAgent",
    "PlanAndExecuteAgent",
    "ReflexionAgent",
    "ReflectorResult",
    "AgentConfig",
    "AgentError",
    "Tool",
    "ToolRegistry",
    "ToolResult",
    "create_default_registry",
    "AgentMemory",
    "WorkingMemory",
    "EpisodicMemory",
    "SemanticMemory",
    "trace",
    "trace_llm",
    "trace_tool",
    "TraceContext",
    "Span",
    "get_recent_spans",
    "get_spans_by_trace",
    "stream_agent_run",
    "progress_stream",
    "token_stream",
    "sse_event",
]

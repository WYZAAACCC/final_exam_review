"""Three-tier memory system for agents: Working / Episodic / Semantic.

- Working: Sliding window conversation buffer with TF-IDF summarization
- Episodic: Past agent runs stored as structured records
- Semantic: Key facts about users (weak points, learning pace, preferences)
"""

from __future__ import annotations
import time
import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConversationMessage:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str
    timestamp: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)


class WorkingMemory:
    """Sliding window conversation buffer. Old messages are summarized rather than dropped."""

    def __init__(self, max_messages: int = 30):
        self._buffer: deque[ConversationMessage] = deque(maxlen=max_messages)
        self._summary: str = ""
        self.max_messages = max_messages

    def add(self, role: str, content: str, metadata: dict | None = None):
        msg = ConversationMessage(role=role, content=content, metadata=metadata or {})
        if len(self._buffer) >= self.max_messages:
            oldest = self._buffer[0]
            self._summarize_oldest(oldest)
        self._buffer.append(msg)

    def add_system(self, content: str):
        self.add("system", content)

    def add_user(self, content: str):
        self.add("user", content)

    def add_assistant(self, content: str, metadata: dict | None = None):
        self.add("assistant", content, metadata)

    def add_tool_result(self, tool_name: str, result: str):
        self.add("tool", result, {"tool_name": tool_name})

    def get_messages(self) -> list[dict]:
        msgs: list[dict] = []
        if self._summary:
            msgs.append({"role": "system", "content": f"[历史摘要] {self._summary}"})
        for m in self._buffer:
            msgs.append({"role": m.role, "content": m.content})
        return msgs

    def get_last_n(self, n: int) -> list[dict]:
        msgs = self.get_messages()
        return msgs[-n:]

    def clear(self):
        self._buffer.clear()
        self._summary = ""

    def _summarize_oldest(self, msg: ConversationMessage):
        snippet = msg.content[:300]
        self._summary += f" [{msg.role}: {snippet}...]"
        if len(self._summary) > 2000:
            self._summary = self._summary[-1500:]


class EpisodicMemory:
    """Stores records of past agent runs for pattern recognition and improvement."""

    def __init__(self, max_episodes: int = 100):
        self._episodes: deque[dict] = deque(maxlen=max_episodes)

    def record(self, task: str, result: Any, success: bool, lessons: str = "", metadata: dict | None = None):
        episode = {
            "task": task[:500],
            "result_summary": str(result)[:500],
            "success": success,
            "lessons": lessons[:500],
            "metadata": metadata or {},
            "timestamp": time.time(),
        }
        self._episodes.append(episode)

    def find_similar(self, task_description: str, top_k: int = 3) -> list[dict]:
        """Simple keyword overlap retrieval."""
        query_words = set(task_description)
        scored = []
        for ep in self._episodes:
            task_words = set(ep["task"])
            overlap = len(query_words & task_words)
            scored.append((overlap, ep))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ep for _, ep in scored[:top_k] if _ > 0]

    def get_recent(self, n: int = 10) -> list[dict]:
        return list(self._episodes)[-n:]

    def get_successful_patterns(self) -> list[str]:
        """Extract lessons from successful episodes."""
        lessons = []
        for ep in self._episodes:
            if ep["success"] and ep["lessons"]:
                lessons.append(ep["lessons"])
        return lessons[-20:]


class SemanticMemory:
    """Key-value fact store about users and their learning context."""

    def __init__(self):
        self._facts: dict[str, dict[str, Any]] = {}  # scope → {key: value}

    def set(self, scope: str, key: str, value: Any):
        if scope not in self._facts:
            self._facts[scope] = {}
        self._facts[scope][key] = value

    def get(self, scope: str, key: str, default: Any = None) -> Any:
        return self._facts.get(scope, {}).get(key, default)

    def get_scope(self, scope: str) -> dict[str, Any]:
        return self._facts.get(scope, {})

    def set_batch(self, scope: str, facts: dict[str, Any]):
        if scope not in self._facts:
            self._facts[scope] = {}
        self._facts[scope].update(facts)

    def all_scopes(self) -> list[str]:
        return list(self._facts.keys())

    def describe_for_prompt(self, scope: str = "") -> str:
        """Generate a text description for inclusion in LLM prompts."""
        if scope:
            facts = self._facts.get(scope, {})
            return "\n".join(f"- {k}: {v}" for k, v in facts.items())
        lines = []
        for s, facts in self._facts.items():
            lines.append(f"\n[{s}]")
            for k, v in facts.items():
                lines.append(f"  - {k}: {v}")
        return "\n".join(lines)


class AgentMemory:
    """Composite memory aggregating all three tiers."""

    def __init__(self, working_max: int = 30, episodic_max: int = 100):
        self.working = WorkingMemory(max_messages=working_max)
        self.episodic = EpisodicMemory(max_episodes=episodic_max)
        self.semantic = SemanticMemory()

    def load_user_context(self, user_id: int):
        """Pre-populate semantic memory with user-specific facts."""
        self.semantic.set(f"user_{user_id}", "user_id", user_id)

    def record_episode(self, task: str, result: Any, success: bool, lessons: str = ""):
        self.episodic.record(task, result, success, lessons)
        if lessons:
            self.semantic.set("agent", "last_lesson", lessons)

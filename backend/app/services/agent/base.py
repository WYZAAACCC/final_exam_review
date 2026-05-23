"""BaseAgent — ReAct loop agent with tool access, memory, and tracing.

The ReAct pattern: Observe → Reason → Act → Observe (repeat until done)

Each iteration:
1. Build prompt with context (system + tools + memory + observation)
2. LLM decides: use a tool, or give final answer
3. If tool: execute, feed result back as observation
4. If final answer: return to caller
"""

from __future__ import annotations
import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncIterator

from .memory import AgentMemory
from .tools import ToolRegistry, ToolResult
from .tracing import trace, TraceContext

logger = logging.getLogger(__name__)


class AgentError(Exception):
    pass


@dataclass
class AgentConfig:
    max_iterations: int = 10
    temperature: float = 0.3
    max_tokens: int = 2000
    model: str = "deepseek-chat"
    stop_on_tool_error: bool = False
    verbose: bool = False


class BaseAgent(ABC):
    """Abstract ReAct agent. Subclasses override system_prompt() to specialize."""

    def __init__(
        self,
        name: str,
        llm_client,
        tools: ToolRegistry | None = None,
        memory: AgentMemory | None = None,
        config: AgentConfig | None = None,
    ):
        self.name = name
        self.llm = llm_client
        self.tools = tools or ToolRegistry()
        self.memory = memory or AgentMemory()
        self.config = config or AgentConfig()

    @abstractmethod
    def system_prompt(self) -> str:
        """Return the system prompt defining the agent's role and behavior."""

    def _build_reasoning_prompt(self, observation: str | None = None) -> list[dict]:
        """Build the full message list for the LLM."""
        messages: list[dict] = []

        # System prompt with tools
        sys = self.system_prompt()
        if self.tools.list_names():
            sys += "\n\n" + self.tools.describe_for_prompt()
            sys += "\n\n格式：如果你想使用工具，请输出JSON：{\"tool\": \"工具名\", \"params\": {...}}"
            sys += "\n如果你已有最终答案，请输出JSON：{\"final_answer\": \"你的完整回答\"}"

        messages.append({"role": "system", "content": sys})

        # Add semantic memory context
        semantic_ctx = self.memory.semantic.describe_for_prompt()
        if semantic_ctx:
            messages.append({"role": "system", "content": f"[用户背景]\n{semantic_ctx}"})

        # Add relevant past episodes
        if observation:
            similar = self.memory.episodic.find_similar(observation, top_k=2)
            if similar:
                ctx = "\n".join(
                    f"- {ep['task']}: {ep['lessons']}" for ep in similar if ep["lessons"]
                )
                if ctx:
                    messages.append({"role": "system", "content": f"[相关历史经验]\n{ctx}"})

        # Add working memory + current observation
        wm = self.memory.working.get_messages()
        messages.extend(wm)

        if observation:
            messages.append({"role": "user", "content": observation})

        return messages

    async def run(self, task: str, stream: bool = False) -> str | AsyncIterator[str]:
        """Execute the ReAct loop on a task. Returns final answer or async stream."""
        if stream:
            return self._run_stream(task)
        return await self._run_sync(task)

    async def _run_sync(self, task: str) -> str:
        """Standard ReAct loop."""
        async with TraceContext(f"agent:{self.name}", kind="agent_step") as ctx:
            self.memory.working.add_user(task)
            observation = task
            final_answer = ""

            for iteration in range(self.config.max_iterations):
                messages = self._build_reasoning_prompt(observation)

                try:
                    response = await self.llm.chat.completions.create(
                        model=self.config.model,
                        messages=messages,
                        temperature=self.config.temperature,
                        max_tokens=self.config.max_tokens,
                    )
                    raw = response.choices[0].message.content
                    ctx.set_model(self.config.model)
                except Exception as e:
                    logger.exception(f"LLM call failed in iteration {iteration}")
                    final_answer = f"Agent error: LLM call failed — {e}"
                    break

                parsed = self._parse_response(raw)

                if "final_answer" in parsed:
                    final_answer = parsed["final_answer"]
                    self.memory.working.add_assistant(final_answer)
                    break

                if "tool" in parsed and parsed["tool"] in self.tools.list_names():
                    tool_name = parsed["tool"]
                    tool_params = parsed.get("params", {})
                    self.memory.working.add_assistant(
                        f"[调用工具: {tool_name}]", {"tool_call": tool_name}
                    )

                    tool = self.tools.get(tool_name)
                    result = await tool.execute(tool_params)
                    observation = result.to_message()
                    self.memory.working.add_tool_result(tool_name, observation)

                    if not result.success and self.config.stop_on_tool_error:
                        final_answer = f"Tool '{tool_name}' failed: {result.error}"
                        break
                else:
                    # LLM didn't follow format — treat raw output as final answer
                    final_answer = raw
                    self.memory.working.add_assistant(final_answer)
                    break

            if not final_answer:
                final_answer = "Agent未能完成任务：达到最大迭代次数。"

            ctx.set_output(final_answer[:200])
            self.memory.episodic.record(
                task=task,
                result=final_answer,
                success="Agent error" not in final_answer,
                lessons="",
            )
            return final_answer

    async def _run_stream(self, task: str) -> AsyncIterator[str]:
        """Streaming ReAct loop — yields progress events and final answer."""
        yield f"data: {json.dumps({'event': 'start', 'agent': self.name, 'task': task[:200]}, ensure_ascii=False)}\n\n"

        self.memory.working.add_user(task)
        observation = task
        final_answer = ""

        for iteration in range(self.config.max_iterations):
            yield f"data: {json.dumps({'event': 'step', 'iteration': iteration + 1}, ensure_ascii=False)}\n\n"

            messages = self._build_reasoning_prompt(observation)

            try:
                response = await self.llm.chat.completions.create(
                    model=self.config.model,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                raw = response.choices[0].message.content
            except Exception as e:
                final_answer = f"Agent error: {e}"
                yield f"data: {json.dumps({'event': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"
                break

            parsed = self._parse_response(raw)

            if "final_answer" in parsed:
                final_answer = parsed["final_answer"]
                self.memory.working.add_assistant(final_answer)
                yield f"data: {json.dumps({'event': 'done', 'answer': final_answer[:2000]}, ensure_ascii=False)}\n\n"
                break

            if "tool" in parsed and parsed["tool"] in self.tools.list_names():
                tool_name = parsed["tool"]
                yield f"data: {json.dumps({'event': 'tool_call', 'tool': tool_name}, ensure_ascii=False)}\n\n"

                tool = self.tools.get(tool_name)
                result = await tool.execute(parsed.get("params", {}))
                observation = result.to_message()
                self.memory.working.add_tool_result(tool_name, observation)

                yield f"data: {json.dumps({'event': 'tool_result', 'success': result.success, 'summary': str(result.data)[:200] if result.data else result.error}, ensure_ascii=False)}\n\n"
            else:
                final_answer = raw
                self.memory.working.add_assistant(final_answer)
                yield f"data: {json.dumps({'event': 'done', 'answer': final_answer[:2000]}, ensure_ascii=False)}\n\n"
                break

        if not final_answer:
            final_answer = "Agent未能完成任务：达到最大迭代次数。"
            yield f"data: {json.dumps({'event': 'done', 'answer': final_answer}, ensure_ascii=False)}\n\n"

        self.memory.episodic.record(task=task, result=final_answer, success="Agent error" not in final_answer)

    def _parse_response(self, raw: str) -> dict:
        """Parse the LLM's response — try JSON, fall back to regex extraction."""
        if not raw:
            return {}

        # Try direct JSON parse
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and ("final_answer" in parsed or "tool" in parsed):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

        # Try to find JSON block
        json_match = re.search(r'\{[\s\S]*\}', raw)
        if json_match:
            try:
                parsed = json.loads(json_match.group())
                if isinstance(parsed, dict) and ("final_answer" in parsed or "tool" in parsed):
                    return parsed
            except (json.JSONDecodeError, TypeError):
                pass

        # Fallback: treat as final answer
        return {"final_answer": raw}


class SimpleAgent(BaseAgent):
    """An agent with a fixed system prompt. For quick single-purpose tasks."""

    def __init__(
        self,
        name: str,
        llm_client,
        role_description: str,
        tools: ToolRegistry | None = None,
        memory: AgentMemory | None = None,
        config: AgentConfig | None = None,
    ):
        super().__init__(name, llm_client, tools, memory, config)
        self._system_prompt = role_description

    def system_prompt(self) -> str:
        return self._system_prompt

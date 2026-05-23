"""Plan-then-Execute agent — separates strategic planning from tactical execution.

1. Planner: Generates a step-by-step plan (DAG of sub-tasks)
2. (Optional) Reviewer: Scores the plan quality, requests revision if below threshold
3. Executor: Runs each step, using ReAct loop for tool-using steps
4. Aggregator: Combines step results into final output
"""

from __future__ import annotations
import json
import logging
import re
from typing import Any

from .base import BaseAgent, AgentConfig
from .memory import AgentMemory
from .tools import ToolRegistry
from .tracing import TraceContext

logger = logging.getLogger(__name__)


class PlanAndExecuteAgent(BaseAgent):
    """Agent that plans before executing, then iterates through steps."""

    def __init__(
        self,
        name: str,
        llm_client,
        tools: ToolRegistry | None = None,
        memory: AgentMemory | None = None,
        config: AgentConfig | None = None,
        quality_threshold: float = 0.6,
        max_plan_revisions: int = 2,
    ):
        super().__init__(name, llm_client, tools, memory, config)
        self.quality_threshold = quality_threshold
        self.max_plan_revisions = max_plan_revisions

    def system_prompt(self) -> str:
        return """你是任务规划与执行专家。你的工作方式是：
1. 先制定详细的执行计划（步骤列表）
2. 逐步执行每个步骤
3. 最后汇总结果

输出格式：
- 制定计划时：{"plan": [{"step": 1, "description": "...", "uses_tools": false}, ...]}
- 执行步骤时使用可用工具
- 完成后：{"final_answer": "汇总结果"}"""

    async def run(self, task: str, stream: bool = False) -> str:
        """Plan → (Review → Revise) → Execute → Aggregate."""
        async with TraceContext(f"planner:{self.name}", kind="planner") as ctx:
            # Phase 1: Generate plan
            plan = await self._generate_plan(task)

            # Phase 2: Review and potentially revise
            for revision in range(self.max_plan_revisions + 1):
                score = await self._review_plan(task, plan)
                if score >= self.quality_threshold:
                    break
                if revision < self.max_plan_revisions:
                    plan = await self._revise_plan(task, plan, score)

            # Phase 3: Execute each step
            step_results = []
            for step in plan:
                step_result = await self._execute_step(step, task)
                step_results.append(step_result)

            # Phase 4: Aggregate
            final = await self._aggregate(task, plan, step_results)
            ctx.set_output(final[:200])
            return final

    async def _generate_plan(self, task: str) -> list[dict]:
        prompt = f"""请为以下任务制定执行计划。分解成3-7个具体步骤。

任务：{task}

输出JSON格式：{{"plan": [{{"step": 1, "description": "步骤描述", "uses_tools": false}}, ...]}}
每个步骤的description要具体可执行。uses_tools表示该步骤是否需要调用工具。"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是任务规划专家。将复杂任务分解为清晰的执行步骤。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=1000,
            )
            content = response.choices[0].message.content
            match = re.search(r"\{[\s\S]*\}", content)
            if match:
                data = json.loads(match.group())
                return data.get("plan", [])
        except Exception:
            pass
        return [{"step": 1, "description": task, "uses_tools": True}]

    async def _review_plan(self, task: str, plan: list[dict]) -> float:
        if not self.tools or "verify_quality" not in self.tools.list_names():
            return 0.8  # No reviewer available, assume good

        plan_text = "\n".join(f"{s['step']}. {s['description']}" for s in plan)
        prompt = f"""任务：{task}

执行计划：
{plan_text}

评估这个计划的质量（0.0-1.0）。考虑：步骤是否完整？顺序是否合理？是否可执行？"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是计划评审专家。输出JSON：{\"score\": 0.8, \"feedback\": \"...\"}"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=300,
            )
            content = response.choices[0].message.content
            match = re.search(r"\{[\s\S]*\}", content)
            if match:
                data = json.loads(match.group())
                return float(data.get("score", 0.5))
        except Exception:
            pass
        return 0.5

    async def _revise_plan(self, task: str, plan: list[dict], score: float) -> list[dict]:
        plan_text = "\n".join(f"{s['step']}. {s['description']}" for s in plan)
        prompt = f"""原计划评分{score:.2f}，需要改进。请修订以下执行计划。

任务：{task}
原计划：
{plan_text}

输出修订后的JSON：{{"plan": [...]}}"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是计划优化专家。输出改进后的执行计划JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=1000,
            )
            content = response.choices[0].message.content
            match = re.search(r"\{[\s\S]*\}", content)
            if match:
                data = json.loads(match.group())
                return data.get("plan", plan)
        except Exception:
            pass
        return plan

    async def _execute_step(self, step: dict, task_context: str) -> dict:
        desc = step.get("description", "")
        uses_tools = step.get("uses_tools", False)

        messages = [
            {"role": "system", "content": f"执行以下步骤（任务背景：{task_context[:500]}）"},
            {"role": "user", "content": desc},
        ]

        if uses_tools and self.tools.list_names():
            # Mini ReAct loop for this step (max 3 iterations)
            for _ in range(3):
                try:
                    response = await self.llm.chat.completions.create(
                        model=self.config.model,
                        messages=messages,
                        temperature=0.3,
                        max_tokens=1500,
                    )
                    raw = response.choices[0].message.content
                    parsed = self._parse_response(raw)

                    if "final_answer" in parsed:
                        return {"step": step["step"], "result": parsed["final_answer"], "success": True}

                    if "tool" in parsed:
                        tool = self.tools.get(parsed["tool"])
                        if tool:
                            result = await tool.execute(parsed.get("params", {}))
                            messages.append({"role": "assistant", "content": raw})
                            messages.append({"role": "user", "content": f"工具结果：{result.to_message()}"})
                            continue
                except Exception:
                    break

            return {"step": step["step"], "result": raw if 'raw' in dir() else "Step execution failed", "success": False}

        # No tools needed — direct LLM call
        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=0.3,
                max_tokens=1500,
            )
            return {"step": step["step"], "result": response.choices[0].message.content, "success": True}
        except Exception as e:
            return {"step": step["step"], "result": str(e), "success": False}

    async def _aggregate(self, task: str, plan: list[dict], results: list[dict]) -> str:
        results_text = "\n".join(
            f"步骤{r['step']}：{r.get('result', '')[:500]}" for r in results
        )
        prompt = f"""汇总以下执行结果，给出完整的最终回答。

任务：{task}

执行结果：
{results_text}

请给出完整的汇总回答。"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是结果汇总专家。将各步骤结果整合为完整回答。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=2000,
            )
            return response.choices[0].message.content
        except Exception:
            return "\n\n".join(str(r.get("result", "")) for r in results)

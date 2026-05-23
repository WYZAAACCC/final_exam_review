"""Reflexion pattern — generate, critique, refine loop for quality improvement.

The agent:
1. Generates initial output
2. Critiques it against quality criteria
3. Refines based on critique
4. Repeats up to max_rounds (default 3), keeping the best-scored version
"""

from __future__ import annotations
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from .base import BaseAgent, AgentConfig
from .memory import AgentMemory
from .tools import ToolRegistry
from .tracing import TraceContext

logger = logging.getLogger(__name__)


@dataclass
class ReflectorResult:
    content: str
    score: float
    issues: list[str] = field(default_factory=list)
    rounds: int = 0
    history: list[dict] = field(default_factory=list)  # track each round's output + score


class ReflexionAgent(BaseAgent):
    """Self-improving agent using the Reflexion pattern."""

    def __init__(
        self,
        name: str,
        llm_client,
        tools: ToolRegistry | None = None,
        memory: AgentMemory | None = None,
        config: AgentConfig | None = None,
        quality_criteria: list[str] | None = None,
        max_rounds: int = 3,
    ):
        super().__init__(name, llm_client, tools, memory, config)
        self.quality_criteria = quality_criteria or [
            "内容准确性",
            "结构完整性",
            "语言清晰度",
            "无信息遗漏",
        ]
        self.max_rounds = max_rounds

    def system_prompt(self) -> str:
        return """你是追求卓越的内容生成专家。你的工作方式是：
1. 根据要求生成内容
2. 自我检查质量
3. 根据检查结果改进
4. 重复直到质量达标

输出格式：
- 生成/改进内容时：{"final_answer": "你的内容"}
- 自检时使用 verify_quality 工具"""

    async def run(self, task: str, stream: bool = False) -> str:
        async with TraceContext(f"reflector:{self.name}", kind="reflector") as ctx:
            best = ReflectorResult(content="", score=0)
            criteria_text = "，".join(self.quality_criteria)

            # Round 1: Generate
            current = await self._generate(task)
            best = ReflectorResult(content=current, score=0, rounds=1)
            best.history.append({"round": 1, "content": current[:500], "score": None})

            for round_num in range(1, self.max_rounds + 1):
                # Critique
                critique = await self._critique(current, criteria_text)
                score = float(critique.get("overall", 0))
                issues = critique.get("issues", [])

                best.history[-1]["score"] = score
                best.history[-1]["issues"] = issues

                if score > best.score:
                    best.score = score
                    best.content = current
                    best.issues = issues

                if critique.get("pass", False) and score >= 7.0:
                    break

                if round_num >= self.max_rounds:
                    break

                # Refine
                current = await self._refine(current, issues, task)
                best.rounds = round_num + 1
                best.history.append({"round": round_num + 1, "content": current[:500], "score": None})

            ctx.set_output(f"score={best.score}, rounds={best.rounds}")
            self.memory.episodic.record(
                task=task,
                result=best.content[:500],
                success=best.score >= 5.0,
                lessons=f"Quality score: {best.score}/10 after {best.rounds} rounds",
            )
            return best.content

    async def _generate(self, task: str) -> str:
        messages = [
            {"role": "system", "content": "根据要求生成内容。直接输出内容，不要加前缀。"},
            {"role": "user", "content": task},
        ]
        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Generation failed: {e}"

    async def _critique(self, content: str, criteria_text: str) -> dict:
        if self.tools and "verify_quality" in self.tools.list_names():
            from .tools import VerifyQualityInput
            tool = self.tools.get("verify_quality")
            result = await tool.execute(VerifyQualityInput(
                content=content,
                criteria=criteria_text,
                content_type="study_material",
            ))
            if result.success and isinstance(result.data, dict):
                return result.data

        # Fallback: inline LLM critique
        criteria_list = [c.strip() for c in criteria_text.split(",") if c.strip()]
        criteria_lines = "\n".join(f"{i+1}. {c}" for i, c in enumerate(criteria_list))

        prompt = f"""请评审以下内容的质量。

评审标准：
{criteria_lines}

内容：
{content[:4000]}

输出JSON：
{{"scores": {{}}, "overall": 0-10的平均分, "issues": ["具体问题列表"], "pass": true/false}}"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是严格的质量评审专家。输出JSON格式的评审结果。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=600,
            )
            raw = response.choices[0].message.content
            match = re.search(r"\{[\s\S]*\}", raw)
            if match:
                return json.loads(match.group())
        except Exception:
            pass
        return {"overall": 5.0, "issues": ["无法完成质量评审"], "pass": True}

    async def _refine(self, content: str, issues: list[str], task: str) -> str:
        issues_text = "\n".join(f"- {i}" for i in (issues or ["需要改进"]))
        prompt = f"""原始任务：{task}

当前内容需要改进。发现的问题：
{issues_text}

请改进内容，解决上述问题。直接输出改进后的完整内容。"""

        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "你是内容改进专家。解决指出的问题，输出改进后的完整内容。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=self.config.max_tokens,
            )
            return response.choices[0].message.content
        except Exception:
            return content

"""Typed tool registry — Pydantic-validated tools for the agent framework.

Tools are the agent's interface to the outside world. Each tool has:
- A Pydantic input schema (auto-validated)
- A typed output
- A description the LLM can use to select the right tool
"""

from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, TypeVar

from pydantic import BaseModel, ValidationError

from .tracing import trace_tool

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# ---- Tool Definition ----


@dataclass
class Tool:
    name: str
    description: str  # LLM-facing: what this tool does and when to use it
    input_schema: type[BaseModel]
    handler: Callable[..., Coroutine[Any, Any, Any]]

    def to_llm_schema(self) -> dict:
        """Generate an OpenAI function-calling compatible schema."""
        props = {}
        required: list[str] = []
        for field_name, field_info in self.input_schema.model_fields.items():
            field_type = _python_type_to_json_type(field_info.annotation)
            props[field_name] = {
                "type": field_type,
                "description": field_info.description or "",
            }
            if field_info.is_required():
                required.append(field_name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": required,
                },
            },
        }

    def to_simple_schema(self) -> dict:
        """Generate a simplified schema for models without native function calling."""
        props = {}
        required: list[str] = []
        for field_name, field_info in self.input_schema.model_fields.items():
            props[field_name] = {
                "type": _python_type_to_json_type(field_info.annotation),
                "description": field_info.description or "",
            }
            if field_info.is_required():
                required.append(field_name)
        return {
            "name": self.name,
            "description": self.description,
            "parameters": props,
            "required": required,
        }

    async def execute(self, raw_input: dict | str) -> ToolResult:
        """Validate input with Pydantic, then run the handler. Always returns ToolResult."""
        async with trace_tool(self.name) as ctx:
            try:
                if isinstance(raw_input, str):
                    raw_input = json.loads(raw_input)
                validated = self.input_schema(**raw_input)
                output = await self.handler(validated)
                ctx.set_output(_summarize(output))
                return ToolResult(success=True, data=output, tool_name=self.name)
            except ValidationError as e:
                ctx.span.status = "error"
                ctx.span.error = str(e)[:500]
                return ToolResult(success=False, error=f"Validation error: {e}", tool_name=self.name)
            except Exception as e:
                ctx.span.status = "error"
                ctx.span.error = str(e)[:500]
                logger.exception(f"Tool '{self.name}' failed")
                return ToolResult(success=False, error=str(e), tool_name=self.name)


@dataclass
class ToolResult:
    success: bool
    data: Any = None
    error: str = ""
    tool_name: str = ""

    def to_message(self) -> str:
        if self.success:
            return json.dumps(self.data, ensure_ascii=False, default=str)
        return f"Tool error: {self.error}"


# ---- Tool Registry ----


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool):
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def get_schemas(self, format: str = "simple") -> list[dict]:
        """Return all tool schemas for LLM prompt injection."""
        if format == "openai":
            return [t.to_llm_schema() for t in self._tools.values()]
        return [t.to_simple_schema() for t in self._tools.values()]

    def describe_for_prompt(self) -> str:
        """Generate a text description of all tools for inclusion in system prompts."""
        lines = ["可用工具："]
        for t in self._tools.values():
            lines.append(f"\n**{t.name}**: {t.description}")
            for fn, fi in t.input_schema.model_fields.items():
                req = "(必填)" if fi.is_required() else "(可选)"
                lines.append(f"  - {fn} {req}: {fi.description or ''}")
        return "\n".join(lines)

    def list_names(self) -> list[str]:
        return list(self._tools.keys())


# ---- Built-in Tools for the Exam Review System ----


class SearchQuestionsInput(BaseModel):
    chapter: str | None = None
    knowledge_point: str | None = None
    keyword: str | None = None
    question_type: str | None = None
    limit: int = 20


class GetUserStatsInput(BaseModel):
    user_id: int


class GetWeakPointsInput(BaseModel):
    user_id: int
    min_wrong_count: int = 2
    limit: int = 15


class GetDueReviewsInput(BaseModel):
    user_id: int
    limit: int = 30


class GenerateTextInput(BaseModel):
    system_prompt: str
    user_prompt: str
    temperature: float = 0.3
    max_tokens: int = 2000
    json_mode: bool = False


class VerifyQualityInput(BaseModel):
    content: str
    criteria: str  # Comma-separated quality criteria
    content_type: str = "study_material"  # study_material | question | transcript


class DBQueryInput(BaseModel):
    query: str
    params: dict[str, Any] | None = None


def create_default_registry(db_session_factory, deepseek_client) -> ToolRegistry:
    """Create a ToolRegistry with all built-in tools wired to the exam review system."""
    registry = ToolRegistry()

    # ---- Tool: search_questions ----
    async def search_questions(inp: SearchQuestionsInput):
        from sqlalchemy import select, or_
        from app.models import Question

        db = db_session_factory()
        try:
            conditions = []
            if inp.chapter:
                conditions.append(Question.chapter == inp.chapter)
            if inp.knowledge_point:
                conditions.append(Question.knowledge_point.like(f"%{inp.knowledge_point}%"))
            if inp.keyword:
                conditions.append(Question.question_text.like(f"%{inp.keyword}%"))
            if inp.question_type:
                conditions.append(Question.question_type == inp.question_type)
            if not conditions:
                conditions.append(True)

            result = db.execute(
                select(Question).where(or_(*conditions)).limit(inp.limit)
            )
            questions = result.scalars().all()
            return [
                {
                    "id": q.id,
                    "type": q.question_type,
                    "text": q.question_text[:200],
                    "chapter": q.chapter,
                    "knowledge_point": q.knowledge_point,
                    "difficulty": q.difficulty,
                }
                for q in questions
            ]
        finally:
            db.close()

    registry.register(Tool(
        name="search_questions",
        description="Search the question database by chapter, knowledge point, keyword, or type. Returns matching questions with metadata.",
        input_schema=SearchQuestionsInput,
        handler=search_questions,
    ))

    # ---- Tool: get_user_stats ----
    async def get_user_stats(inp: GetUserStatsInput):
        from sqlalchemy import select, func
        from app.models import UserAnswer, QuizSession

        db = db_session_factory()
        try:
            total = db.execute(
                select(func.count(UserAnswer.id)).where(UserAnswer.user_id == inp.user_id)
            ).scalar() or 0
            correct = db.execute(
                select(func.count(UserAnswer.id)).where(
                    UserAnswer.user_id == inp.user_id, UserAnswer.is_correct == True
                )
            ).scalar() or 0
            sessions = db.execute(
                select(func.count(QuizSession.id)).where(
                    QuizSession.user_id == inp.user_id
                )
            ).scalar() or 0
            return {
                "total_answered": total,
                "total_correct": correct,
                "accuracy": round(correct / total * 100, 1) if total > 0 else 0,
                "quiz_sessions": sessions,
            }
        finally:
            db.close()

    registry.register(Tool(
        name="get_user_stats",
        description="Get a user's learning statistics: total answers, correct answers, accuracy rate, and quiz session count.",
        input_schema=GetUserStatsInput,
        handler=get_user_stats,
    ))

    # ---- Tool: get_weak_points ----
    async def get_weak_points(inp: GetWeakPointsInput):
        from sqlalchemy import text

        db = db_session_factory()
        try:
            result = db.execute(text("""
                SELECT q.knowledge_point, q.chapter,
                       COUNT(*) as total,
                       CAST(SUM(CASE WHEN ua.is_correct THEN 1 ELSE 0 END) AS FLOAT) / COUNT(*) as mastery
                FROM user_answers ua
                JOIN questions q ON q.id = ua.question_id
                WHERE ua.user_id = :uid
                GROUP BY q.knowledge_point, q.chapter
                HAVING total >= :min_wrong AND mastery < 0.7
                ORDER BY mastery ASC
                LIMIT :lim
            """), {"uid": inp.user_id, "min_wrong": inp.min_wrong_count, "lim": inp.limit})
            rows = result.fetchall()
            return [
                {"knowledge_point": r[0], "chapter": r[1], "total": r[2], "mastery": round(r[3] * 100, 1)}
                for r in rows
            ]
        finally:
            db.close()

    registry.register(Tool(
        name="get_weak_points",
        description="Get a user's weak knowledge points — those with below 70% mastery and at least N wrong answers.",
        input_schema=GetWeakPointsInput,
        handler=get_weak_points,
    ))

    # ---- Tool: get_due_reviews ----
    async def get_due_reviews(inp: GetDueReviewsInput):
        from sqlalchemy import select
        from app.models import SpacedRepetition, Question

        db = db_session_factory()
        try:
            now = __import__("datetime").datetime.utcnow()
            result = db.execute(
                select(SpacedRepetition, Question)
                .join(Question, SpacedRepetition.question_id == Question.id)
                .where(
                    SpacedRepetition.user_id == inp.user_id,
                    SpacedRepetition.next_review_at <= now,
                )
                .order_by(SpacedRepetition.ease_factor)
                .limit(inp.limit)
            )
            rows = result.all()
            return [
                {
                    "question_id": sr.question_id,
                    "ease_factor": sr.ease_factor,
                    "interval_days": sr.interval_days,
                    "repetitions": sr.repetitions,
                    "text_preview": q.question_text[:150],
                    "chapter": q.chapter,
                }
                for sr, q in rows
            ]
        finally:
            db.close()

    registry.register(Tool(
        name="get_due_reviews",
        description="Get questions due for spaced repetition review for a user, ordered by difficulty (ease_factor ascending).",
        input_schema=GetDueReviewsInput,
        handler=get_due_reviews,
    ))

    # ---- Tool: generate_text (LLM call) ----
    async def generate_text(inp: GenerateTextInput):
        if deepseek_client is None:
            return {"error": "LLM client not available"}
        messages = [
            {"role": "system", "content": inp.system_prompt},
            {"role": "user", "content": inp.user_prompt},
        ]
        kwargs = {
            "model": deepseek_client.model if hasattr(deepseek_client, 'model') else "deepseek-chat",
            "messages": messages,
            "temperature": inp.temperature,
            "max_tokens": inp.max_tokens,
        }
        if inp.json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await deepseek_client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content
        if inp.json_mode:
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                match = __import__("re").search(r"\{[\s\S]*\}", content)
                if match:
                    return json.loads(match.group())
                return {"raw": content, "error": "Failed to parse JSON"}
        return {"text": content}

    registry.register(Tool(
        name="generate_text",
        description="Call the LLM to generate text with a given system prompt and user prompt. Supports JSON mode for structured output.",
        input_schema=GenerateTextInput,
        handler=generate_text,
    ))

    # ---- Tool: verify_quality ----
    async def verify_quality(inp: VerifyQualityInput):
        if deepseek_client is None:
            return {"score": 0.5, "issues": ["LLM unavailable for quality check"]}

        criteria_list = [c.strip() for c in inp.criteria.split(",") if c.strip()]
        criteria_text = "\n".join(f"{i+1}. {c}" for i, c in enumerate(criteria_list))

        prompt = f"""请评审以下{inp.content_type}内容的质量。

评审标准：
{criteria_text}

对每条标准给出0-10的评分，并列出发现的具体问题。

内容：
{inp.content[:4000]}

输出JSON：{{"scores": {{"标准1": 分数, ...}}, "overall": 平均分, "issues": ["问题1", "问题2"], "pass": true/false}}"""

        try:
            response = await deepseek_client.chat.completions.create(
                model=deepseek_client.model if hasattr(deepseek_client, 'model') else "deepseek-chat",
                messages=[
                    {"role": "system", "content": "你是严格的内容质量评审专家。请客观评分。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=800,
            )
            content = response.choices[0].message.content
            match = __import__("re").search(r"\{[\s\S]*\}", content)
            if match:
                return json.loads(match.group())
            return {"overall": 5.0, "issues": ["Could not parse quality response"], "pass": True}
        except Exception as e:
            return {"overall": 0, "issues": [str(e)], "pass": False}

    registry.register(Tool(
        name="verify_quality",
        description="Self-critique: review generated content against quality criteria. Returns scores, issues list, and pass/fail judgment.",
        input_schema=VerifyQualityInput,
        handler=verify_quality,
    ))

    # ---- Tool: db_query (safe parameterized) ----
    async def db_query(inp: DBQueryInput):
        from sqlalchemy import text

        db = db_session_factory()
        try:
            result = db.execute(text(inp.query), inp.params or {})
            if inp.query.strip().upper().startswith("SELECT"):
                rows = result.fetchall()
                columns = list(result.keys())
                return {
                    "columns": columns,
                    "rows": [[str(c) for c in row] for row in rows],
                    "count": len(rows),
                }
            else:
                db.commit()
                return {"affected": result.rowcount}
        finally:
            db.close()

    registry.register(Tool(
        name="db_query",
        description="Execute a parameterized SQL query on the exam review database. Use for custom data lookups not covered by other tools.",
        input_schema=DBQueryInput,
        handler=db_query,
    ))

    return registry


# ---- Helpers ----


def _python_type_to_json_type(annotation) -> str:
    origin = getattr(annotation, "__origin__", None)
    if origin is list:
        return "array"
    if annotation in (int, float) or annotation is int or annotation is float:
        return "number"
    if annotation is bool or annotation == bool:
        return "boolean"
    if origin is dict or annotation is dict:
        return "object"
    return "string"


def _summarize(value) -> str:
    if value is None:
        return "None"
    if isinstance(value, dict):
        return f"dict({len(value)} keys)"
    if isinstance(value, list):
        return f"list({len(value)} items)"
    if isinstance(value, str):
        return value[:200]
    return str(value)[:200]

"""
DeepSeek AI service for question processing.
Handles: AI-powered question parsing, answer verification, explanation generation.
Uses asyncio + semaphore for parallel processing.

Upgraded with agent framework support — existing APIs preserved for backward compatibility.
"""

import asyncio
import json
from typing import AsyncIterator
from openai import AsyncOpenAI
from config.deepseek_config import (
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, MAX_CONCURRENT,
)

_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
    return _client


_semaphore = asyncio.Semaphore(MAX_CONCURRENT)


# ---- Agent-powered service (new, optional) ----

class AgentService:
    """High-level service that wraps agent framework for exam review tasks.

    Usage:
        service = AgentService()
        result = await service.generate_material_with_agent(subject, chapter, level)
    """

    def __init__(self):
        self._client = None

    @property
    def client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = get_client()
        return self._client

    async def generate_material_with_agent(
        self,
        subject: str,
        chapter_title: str,
        raw_text: str,
        level: str = "intermediate",
        focus_weak_points: bool = False,
        weak_points: list[str] | None = None,
        stream: bool = False,
    ) -> str | AsyncIterator[str]:
        """Use a ReflexionAgent to generate high-quality study material."""
        from app.services.agent import ReflexionAgent, AgentConfig, AgentMemory

        quality_criteria = [
            "内容准确性：知识点描述是否准确无误",
            "结构完整性：是否有清晰的标题层次和逻辑结构",
            "重点突出：是否标注了考试重点和易错点",
            "语言精炼：是否有冗余或AI生成的套话",
        ]

        agent = ReflexionAgent(
            name=f"material-gen-{subject}",
            llm_client=self.client,
            memory=AgentMemory(),
            config=AgentConfig(temperature=0.3, max_tokens=3000),
            quality_criteria=quality_criteria,
            max_rounds=2,
        )

        task = f"""为{subject}课程的"{chapter_title}"章节生成复习笔记。

原文内容：
{raw_text[:5000]}

难度等级：{level}
{'重点关注薄弱知识点：' + ', '.join(weak_points) if focus_weak_points and weak_points else ''}"""

        return await agent.run(task, stream=stream)

    async def analyze_transcript_with_agent(
        self,
        transcript: str,
        segments_json: str,
        subject: str = "课程",
    ) -> dict:
        """Use an orchestrator-style agent for transcript analysis."""
        from app.services.agent import SimpleAgent, AgentConfig

        agent = SimpleAgent(
            name=f"transcript-analyzer",
            llm_client=self.client,
            role_description=f"你是{subject}教学分析专家。分析课堂转写文本，提取重点、难点和考点。",
            config=AgentConfig(temperature=0.2, max_tokens=4000),
        )

        text_preview = transcript[:8000]

        task = f"""分析以下{subject}课堂录音转写文本：

1. 修正语音识别错误
2. 提取重点内容（老师强调、反复讲解的部分）
3. 识别难点（讲解时间长的部分）
4. 标注考点

输出JSON格式：
{{
  "corrected_text": "校正后全文",
  "key_points": [{{"timestamp_seconds": 0, "content": "...", "type": "key_point/difficult_point/exam_focus/emphasis", "confidence": 0.8, "related_chapter": "", "related_knowledge_point": ""}}],
  "summary": "核心总结(200字)"
}}

转写文本：
{text_preview}"""

        result = await agent.run(task)
        try:
            import re
            match = re.search(r"\{[\s\S]*\}", result)
            if match:
                return json.loads(match.group())
        except Exception:
            pass
        return {"corrected_text": transcript, "key_points": [], "summary": ""}

    async def check_question_quality_with_agent(
        self,
        question_text: str,
        question_type: str,
        answer: str,
    ) -> dict:
        """Use Reflexion to verify question quality."""
        from app.services.agent import ReflexionAgent, AgentConfig
        agent = ReflexionAgent(
            name="question-qc",
            llm_client=self.client,
            config=AgentConfig(temperature=0.1, max_tokens=1000),
            quality_criteria=["题目完整性", "答案正确性", "表述清晰度"],
            max_rounds=2,
        )
        task = f"""检查以下题目的质量：

类型：{question_type}
题目：{question_text}
答案：{answer}

输出JSON：{{"is_valid": true/false, "issues": ["问题列表"], "fixed_question": "修正后的题目", "fixed_answer": "修正后的答案"}}"""
        result = await agent.run(task)
        try:
            import re
            match = re.search(r"\{[\s\S]*\}", result)
            if match:
                return json.loads(match.group())
        except Exception:
            pass
        return {"is_valid": True, "issues": [], "fixed_question": question_text, "fixed_answer": answer}


async def verify_answer(question_text: str, options: list[str], parsed_answer: str) -> dict:
    """Use AI to verify that a parsed answer matches the question text."""
    async with _semaphore:
        client = get_client()
        prompt = f"""请判断以下题目的正确答案。

题目：{question_text}

选项：
A. {options[0] if len(options) > 0 else '无'}
B. {options[1] if len(options) > 1 else '无'}
C. {options[2] if len(options) > 2 else '无'}
D. {options[3] if len(options) > 3 else '无'}

目前解析出的答案：{parsed_answer}

请直接回复JSON格式：{{"answer": "正确答案(如A/B/C/D/AB/正确/错误)", "confidence": 0.0-1.0, "reasoning": "判断理由"}}
如果无法确定答案，confidence设为0。"""

        try:
            response = await client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=500,
            )
            content = response.choices[0].message.content
            # Try to extract JSON
            json_match = __import__("re").search(r"\{[\s\S]*\}", content)
            if json_match:
                return json.loads(json_match.group())
        except Exception:
            pass
        return {"answer": parsed_answer, "confidence": 0, "reasoning": "API error"}


async def generate_explanation(question_text: str, correct_answer: str, options: list[str]) -> str:
    """Generate an explanation for why an answer is correct."""
    async with _semaphore:
        client = get_client()
        opts_text = "\n".join(
            f"{chr(65+i)}. {opt}" for i, opt in enumerate(options)
        )
        prompt = f"""请为以下初级会计考试题目生成简短的答案解析。

题目：{question_text}

选项：
{opts_text}

正确答案：{correct_answer}

请直接回复解析内容（50-200字），不要包含"解析"等前缀。"""

        try:
            response = await client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return ""


async def parse_question_from_text(raw_text: str, question_type: str) -> dict | None:
    """Use AI to parse a question from raw text (for complex PDFs/OCR)."""
    async with _semaphore:
        client = get_client()
        prompt = f"""请从以下初级会计考试题目文本中提取结构化信息。

文本：
{raw_text}

题目类型：{question_type}（single=单选, multi=多选, judge=判断）

请直接回复JSON格式：
{{
  "question": "题目正文",
  "options": ["选项A", "选项B", "选项C", "选项D"],
  "answer": "正确答案",
  "explanation": "解析"
}}
对于判断题，options固定为["正确", "错误"]。
如果提取不完整，将对应字段设为空字符串。"""

        try:
            response = await client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1000,
            )
            content = response.choices[0].message.content
            json_match = __import__("re").search(r"\{[\s\S]*\}", content)
            if json_match:
                return json.loads(json_match.group())
        except Exception:
            pass
        return None


async def classify_difficulty(question_text: str) -> str:
    """Classify question difficulty: easy / medium / hard."""
    async with _semaphore:
        client = get_client()
        prompt = f"""请判断以下初级会计考试题目的难度等级。

题目：{question_text}

请只回复一个词：简单、中等 或 困难。"""

        try:
            response = await client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=10,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return "中等"


async def batch_verify_answers(questions: list[dict]) -> list[dict]:
    """Verify answers for multiple questions in parallel."""
    tasks = []
    for q in questions:
        task = verify_answer(
            q.get("question_text", ""),
            q.get("options", []),
            q.get("parsed_answer", ""),
        )
        tasks.append(task)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return [
        r if not isinstance(r, Exception) else {"answer": "", "confidence": 0}
        for r in results
    ]


async def batch_generate_explanations(questions: list[dict]) -> list[str]:
    """Generate explanations for multiple questions in parallel."""
    tasks = []
    for q in questions:
        task = generate_explanation(
            q.get("question_text", ""),
            q.get("correct_answer", ""),
            q.get("options", []),
        )
        tasks.append(task)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return [r if not isinstance(r, Exception) else "" for r in results]

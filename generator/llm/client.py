import os
import json
import time
import re
import threading
from openai import OpenAI
from ..config import (DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL,
                      DEEPSEEK_FLASH_MODEL, DEEPSEEK_PRO_MODEL,
                      MAX_LLM_TOKENS, MAX_LLM_TOKENS_FLASH, MAX_LLM_TOKENS_PRO,
                      LLM_TEMPERATURE, LLM_TIMEOUT)

try:
    import emoji as _emoji_lib
except ImportError:
    _emoji_lib = None

class DeepSeekClient:
    _global_lock = threading.Lock()
    _consecutive_failures = 0
    _circuit_open_until = 0

    def __init__(self, api_key=None, base_url=None, model=None):
        self.api_key = api_key or DEEPSEEK_API_KEY
        self.base_url = base_url or DEEPSEEK_BASE_URL
        self.model = model or DEEPSEEK_FLASH_MODEL
        self._local_lock = threading.Lock()
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=60.0
        )

    @classmethod
    def create_flash(cls):
        return cls(model=DEEPSEEK_FLASH_MODEL)

    @classmethod
    def create_pro(cls):
        return cls(model=DEEPSEEK_PRO_MODEL)

    def is_pro(self):
        return self.model == DEEPSEEK_PRO_MODEL

    def chat(self, messages, temperature=None, max_tokens=None, json_mode=False):
        with DeepSeekClient._global_lock:
            if time.time() < DeepSeekClient._circuit_open_until:
                remaining = int(DeepSeekClient._circuit_open_until - time.time())
                print(f"[LLM] 熔断器开启，剩余{remaining}秒，跳过请求")
                return None

        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature or LLM_TEMPERATURE,
            "max_tokens": max_tokens or MAX_LLM_TOKENS,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        for attempt in range(3):
            try:
                with self._local_lock:
                    response = self.client.chat.completions.create(**kwargs)
                with DeepSeekClient._global_lock:
                    DeepSeekClient._consecutive_failures = 0
                return response.choices[0].message.content
            except Exception as e:
                with DeepSeekClient._global_lock:
                    DeepSeekClient._consecutive_failures += 1
                    if DeepSeekClient._consecutive_failures >= 5:
                        DeepSeekClient._circuit_open_until = time.time() + 30
                        DeepSeekClient._consecutive_failures = 0
                        print(f"[LLM] 连续失败5次，熔断30秒")
                print(f"[LLM] 请求失败 (尝试 {attempt+1}/3): {e}")
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
        return None

    def organize_chapter(self, chapter_title, raw_text, subject_name=""):
        prompt = f"""将以下{subject_name}课件内容浓缩为精炼的考前速记手册。

## 绝对禁止
- 禁止输出任何开场白、问候语、元评论（如"好的"、"收到"、"作为XX专家"等）
- 禁止解释你将要做什么，直接输出内容
- 禁止说"由于内容无法解析"之类的话
- 禁止使用任何emoji表情符号（如⭐📖📊🔴💡⚠️🎯📝等）
- 第一行必须是 `## 本章核心考点`，不允许有任何前置文字

## 输出格式（严格遵守，不使用任何emoji）

## 本章核心考点（3-5个一句话总结）

## 知识精讲

### 知识点1：XXX
- **定义**：一句话说清是什么
- **原理**：为什么是这样（1-2句）
- **考试怎么考**：常考角度和出题方式

## 核心对比表（必须用表格）

| 概念A | 概念B | 区别 |
|-------|-------|------|
| ... | ... | ... |

## 易错点速记
1. **易错点标题**：具体说明
2. **易错点标题**：具体说明

## 记忆口诀
（用简短口诀帮助记忆关键内容）

## 篇幅与风格
- 总篇幅1500-2500字，宁精勿滥
- 每个知识点2-5句话讲透，不啰嗦
- 高频考点用**加粗**标注
- 易错点统一用 **加粗标题** + 正文说明 格式，不要用>引用块
- 公式必须写成可读形式，如：σ_b = F/S，σ_s = F_s/S_0，δ = (L_1-L_0)/L_0 × 100%
- 不要写LaTeX原始代码如\\sigma，要写成人类可读的 σ
- 工艺流程用→箭头串联，概念对比用表格
- 所有下标用_表示，如 σ_s、a_k、HRC
- 注意修正原文中的错别字（如"晶只界"→"晶界"，"回炎"→"回火"，"奥氏休"→"奥氏体"，"固溶休"→"固溶体"，"基休"→"基体"，"人布"→"分布"，"石黑"→"石墨"等）

## 课件原始内容

{raw_text}"""

        messages = [
            {"role": "system", "content": f"""你是{subject_name}考前速记手册编写器。
规则：
1. 直接输出Markdown内容，第一行就是## 本章核心考点
2. 绝不输出任何开场白、问候、元评论
3. 绝不使用任何emoji表情符号
4. 公式写成人类可读形式（如σ_b、a_k），不写LaTeX原始代码
5. 内容精炼高效，每句话都有信息量
6. 自动修正原文中的错别字和OCR错误
7. 易错点统一用 **加粗标题** + 正文格式，不要用>引用块"""},
            {"role": "user", "content": prompt}
        ]

        max_tok = MAX_LLM_TOKENS_PRO if self.is_pro() else MAX_LLM_TOKENS
        result = self.chat(messages, temperature=0.3, max_tokens=max_tok)
        if result:
            result = self._clean_llm_output(result)
        return result

    def extract_questions(self, text, subject_name=""):
        prompt = f"""请从以下{subject_name}课程材料中提取所有题目。

要求：
1. 将题目分为：选择题、填空题、判断题、简答题、计算题、大题
2. 判断题特征：题目中有（  ）或括号要求判断对错，类型标记为"判断题"而非"填空题"
3. 如果有答案请一并提取
4. JSON格式输出：
{{
  "questions": [
    {{
      "type": "选择题/填空题/判断题/简答题/计算题/大题",
      "content": "题目内容",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "答案",
      "has_image": false,
      "image_description": ""
    }}
  ]
}}

材料内容：
{text}"""

        messages = [
            {"role": "system", "content": "你是专业的题目提取助手，从课程材料中准确提取题目。注意区分判断题和填空题：括号内判断对错的是判断题。"},
            {"role": "user", "content": prompt}
        ]

        max_tok = MAX_LLM_TOKENS_FLASH if not self.is_pro() else MAX_LLM_TOKENS
        response = self.chat(messages, temperature=0.1, max_tokens=max_tok, json_mode=True)
        if response:
            try:
                return json.loads(response)
            except json.JSONDecodeError:
                return self._fix_json_response(response)
        return {"questions": []}

    def select_best_questions(self, chapter_title, chapter_content, questions, count=5):
        if not questions:
            return []

        questions_text = "\n".join([
            f"{i+1}. [{q.get('type','')}] {q.get('content','')[:80]}"
            for i, q in enumerate(questions)
        ])

        prompt = f"""从以下题目中选出{count}道最能代表"{chapter_title}"章节核心考点的标志性习题。

选择标准：
1. 覆盖本章不同核心知识点
2. 优先选择期末真题/典型例题
3. 题型多样化（选择题+填空题+判断题+简答题搭配）
4. 不要选择与其他章节重复的题目

章节概要：{chapter_content[:800]}

候选题目：
{questions_text}

输出选中的题目编号，JSON格式：
{{"selected": [1, 3, 5]}}"""

        messages = [
            {"role": "system", "content": "你是考试辅导专家，擅长挑选最具代表性的习题。"},
            {"role": "user", "content": prompt}
        ]

        response = self.chat(messages, temperature=0.1, max_tokens=500, json_mode=True)
        if response:
            try:
                result = json.loads(response)
                indices = result.get("selected", [])
                return [questions[i-1] for i in indices if 0 < i <= len(questions)]
            except (json.JSONDecodeError, IndexError):
                pass
        return questions[:count]

    def generate_example_questions(self, chapter_title, chapter_content, subject_name="", count=3):
        prompt = f"""为"{chapter_title}"章节生成{count}道最核心的考试例题。

要求：
1. 每题覆盖不同核心考点
2. 包含1道选择题+1道判断题+1道简答题
3. 必须有详细解答
4. JSON格式：
{{
  "questions": [
    {{
      "type": "选择题/判断题/简答题",
      "content": "题目",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "答案",
      "explanation": "解答过程"
    }}
  ]
}}

章节概要：{chapter_content[:2000]}"""

        messages = [
            {"role": "system", "content": f"你是{subject_name}考试辅导专家，出的题直击考点。"},
            {"role": "user", "content": prompt}
        ]

        max_tok = MAX_LLM_TOKENS_FLASH if not self.is_pro() else MAX_LLM_TOKENS
        response = self.chat(messages, temperature=0.5, max_tokens=max_tok, json_mode=True)
        if response:
            try:
                return json.loads(response)
            except json.JSONDecodeError:
                return self._fix_json_response(response)
        return {"questions": []}

    def _fix_json_response(self, text):
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        return {"questions": []}

    def _clean_llm_output(self, text):
        filler_patterns = [
            r'^好的[，,.].*?\n',
            r'^收到[，,.].*?\n',
            r'^作为你的.{0,30}专家[，,.].*?\n',
            r'^我将为你.{0,30}\n',
            r'^以下是为您.{0,30}\n',
            r'^由于.{0,20}无法解析.{0,30}\n',
            r'^请注意[，,.].*?\n',
        ]
        for pattern in filler_patterns:
            text = re.sub(pattern, '', text, flags=re.MULTILINE)

        if _emoji_lib:
            try:
                text = _emoji_lib.replace_emoji(text, replace='')
            except Exception:
                pass

        emoji_chars = '⭐📖📊🔴💡⚠️🎯📝🔘✏️🔢📋📑✅🔑📄'
        for ec in emoji_chars:
            text = text.replace(ec, '')

        marker = '## 本章核心考点'
        idx = text.find(marker)
        if idx < 0:
            marker_old = '## ⭐ 本章核心考点'
            idx = text.find(marker_old)
            if idx >= 0:
                text = text[:idx] + text[idx:].replace(marker_old, marker, 1)

        if idx > 0:
            before = text[:idx].strip()
            if len(before) < 80 and not before.startswith('#'):
                text = text[idx:]

        typo_fixes = {
            '晶只界': '晶界', '回炎': '回火', '奥氏休': '奥氏体',
            '固溶休': '固溶体', '基休': '基体', '人布': '分布',
            '石黑': '石墨', '休心': '体心', '面心立方晶格中原子排列最为紧密': '面心立方晶格中原子排列较为紧密',
            '淬火：：': '淬火：', '表面淬火：：': '表面淬火：',
        }
        for wrong, right in typo_fixes.items():
            text = text.replace(wrong, right)

        text = re.sub(r'\\sigma', 'σ', text)
        text = re.sub(r'\\delta', 'δ', text)
        text = re.sub(r'\\epsilon', 'ε', text)
        text = re.sub(r'\\alpha', 'α', text)
        text = re.sub(r'\\beta', 'β', text)
        text = re.sub(r'\\gamma', 'γ', text)
        text = re.sub(r'\\rho', 'ρ', text)
        text = re.sub(r'\\tau', 'τ', text)
        text = re.sub(r'\\omega', 'ω', text)
        text = re.sub(r'\\mu', 'μ', text)
        text = re.sub(r'\\lambda', 'λ', text)
        text = re.sub(r'\\theta', 'θ', text)
        text = re.sub(r'\\eta', 'η', text)
        text = re.sub(r'\\times', '×', text)
        text = re.sub(r'\\div', '÷', text)
        text = re.sub(r'\\leq', '≤', text)
        text = re.sub(r'\\geq', '≥', text)
        text = re.sub(r'\\neq', '≠', text)
        text = re.sub(r'\\approx', '≈', text)
        text = re.sub(r'\\rightarrow', '→', text)
        text = re.sub(r'\\leftarrow', '←', text)
        text = re.sub(r'\\circ', '°', text)
        text = re.sub(r'\\infty', '∞', text)
        text = re.sub(r'\\sum', 'Σ', text)
        text = re.sub(r'\\prod', 'Π', text)
        text = re.sub(r'\\Delta', 'Δ', text)
        text = re.sub(r'\$+', '', text)

        text = re.sub(r'^>\s*\*\*(.+?)\*\*\s*', r'**\1** ', text, flags=re.MULTILINE)
        text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)

        text = text.strip()
        return text

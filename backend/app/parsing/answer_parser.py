"""
Parse answer files to extract correct answers and explanations.

Answer files follow this format:
    一、 单选题
    1. 正确答案： C
    答案解析： ...explanation text...

    二、 多选题
    1. 正确答案： ABD
    答案解析： ...

    三、 判断题
    1. 正确答案： 错误
    答案解析： ...
"""

import re
from dataclasses import dataclass


@dataclass
class AnswerInfo:
    answer: str
    explanation: str


# Match section headers: 一、 单选题, 二、 多选题, etc.
_SECTION_PATTERN = re.compile(
    r"[一二三四五六七八九十]、\s*(单选题|多选题|判断题|不定项选择题|不定项|单选|多选|判断)"
)


def parse_answers(text: str) -> dict[str, AnswerInfo]:
    """
    Parse answer text and return a dict keyed by "type_num".
    First splits by section headers, then parses answers within each section.
    """
    answer_map: dict[str, AnswerInfo] = {}

    # Split text by section headers
    sections = _SECTION_PATTERN.split(text)
    # sections alternates: [prefix, type1, content1, type2, content2, ...]
    # prefix (sections[0]) is text before first section header

    current_type = "single"  # default for prefix content
    for i in range(0, len(sections)):
        part = sections[i]
        if i > 0 and i % 2 == 1:
            # This is a type keyword from the split
            keyword = sections[i]
            if "单选" in keyword:
                current_type = "single"
            elif "多选" in keyword or "不定项" in keyword:
                current_type = "multi"
            elif "判断" in keyword:
                current_type = "judge"
            continue

        # Parse answers in this section
        # Split by "N.正确答案" or "N. 正确答案"
        blocks = re.split(r"(?=\d+\s*[.．、]?\s*正确答案)", part)
        for block in blocks:
            num_match = re.match(r"(\d+)", block)
            if not num_match:
                continue
            num = int(num_match.group(1))

            # Extract answer
            answer_match = re.search(r"正确答案[\s:：]*([A-Da-d,，正确错误\s]+?)(?:\s|$|\n)", block)
            if not answer_match:
                continue

            answer = answer_match.group(1).strip()
            answer = re.sub(r"[,\s，]", "", answer).upper()

            # Normalize 正确/错误
            if "正确" in answer:
                answer = "正确"
            elif "错误" in answer:
                answer = "错误"

            if not answer:
                continue

            # Extract explanation
            explanation = ""
            expl_match = re.search(r"答案解析[\s:：]*([\s\S]*?)(?=【夺分锦囊】|\d+\s*[.．、]?\s*正确答案|$)", block)
            if expl_match:
                explanation = expl_match.group(1).strip()
                explanation = re.sub(r"\n{3,}", "\n\n", explanation)

            key = f"{current_type}_{num}"
            answer_map[key] = AnswerInfo(answer=answer, explanation=explanation)

    return answer_map

"""
Split raw text into question type sections, then split each section into individual questions.

The Chinese exam papers follow a consistent layout:
    第一部分（ 单选题 ）
    1. Question text...
    A. Option  B. Option  C. Option  D. Option
    2. ...

    第二部分（ 多选题 ）
    1. ...
"""

import re
from dataclasses import dataclass, field


@dataclass
class QuestionSection:
    type: str  # 'single' | 'multi' | 'judge'
    content: str


# Pattern: 第X部分（ 单选题 ）etc.
_TYPE_HEADER_PATTERN = re.compile(
    r"(?:第[一二三四五六七八九十]+部分)[\s:：]*[（(]\s*"
    r"(不定项选择题|单选题|多选题|判断题|不定项|选择题)"
    r"\s*[）)]"
)

# Pattern: numbered items — "1. " or "1、" or "1．"
_QUESTION_NUMBER_PATTERN = re.compile(
    r"(?:^|\n)\s*(\d+)\s*[.．、]\s*"
)


def split_by_question_type(text: str) -> list[QuestionSection]:
    """Split text into sections by question type headers."""
    sections: list[QuestionSection] = []
    positions: list[tuple[str, int, int]] = []  # (type, start, end_of_header)

    for m in _TYPE_HEADER_PATTERN.finditer(text):
        keyword = m.group(1)
        if "单选" in keyword or keyword == "选择题":
            qtype = "single"
        elif "多选" in keyword or "不定项" in keyword:
            qtype = "multi"
        elif "判断" in keyword:
            qtype = "judge"
        else:
            continue
        positions.append((qtype, m.start(), m.end()))

    for i, (qtype, start, header_end) in enumerate(positions):
        end = positions[i + 1][1] if i + 1 < len(positions) else len(text)
        content = text[header_end:end].strip()
        sections.append(QuestionSection(type=qtype, content=content))

    return sections


def split_into_questions(section_content: str) -> list[tuple[int, str]]:
    """
    Split a section's content into individual question blocks.
    Returns list of (question_number, raw_question_text).
    """
    questions: list[tuple[int, str]] = []
    matches = list(_QUESTION_NUMBER_PATTERN.finditer(section_content))

    for i, m in enumerate(matches):
        num = int(m.group(1))
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(section_content)
        raw_text = section_content[start:end].strip()

        # Remove the number prefix itself from the text
        raw_text = _QUESTION_NUMBER_PATTERN.sub("", raw_text, count=1).strip()

        if len(raw_text) >= 5:
            questions.append((num, raw_text))

    return questions

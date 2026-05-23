"""
Parse judge (true/false) questions.
"""

import re
from dataclasses import dataclass


@dataclass
class ParsedJudgeQuestion:
    question_text: str
    options: list[str]  # Always ['正确', '错误']


def parse(raw_text: str) -> ParsedJudgeQuestion | None:
    """Parse a single judge question from raw text."""

    question_text = raw_text
    # Remove leading number
    question_text = re.sub(r"^\d+\s*[.．、]\s*", "", question_text)
    # Remove A/B option indicators that sometimes appear in judge questions
    question_text = re.sub(r"\s*\n\s*A\s*[.．]?\s*[正确√对]+\s*", "", question_text, flags=re.IGNORECASE)
    question_text = re.sub(r"\s*\n\s*B\s*[.．]?\s*[错误×错]+", "", question_text, flags=re.IGNORECASE)
    # Remove trailing junk
    question_text = re.sub(r"[\s　]+$", "", question_text)
    question_text = question_text.strip()

    if len(question_text) < 5:
        return None

    return ParsedJudgeQuestion(
        question_text=question_text,
        options=["正确", "错误"],
    )

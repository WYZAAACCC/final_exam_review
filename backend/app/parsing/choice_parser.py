"""
Parse individual choice questions (single / multi).
Extracts question text and options A-D from raw text.
"""

import re
from dataclasses import dataclass, field


@dataclass
class ParsedChoiceQuestion:
    question_text: str
    options: list[str]  # [optionA, optionB, optionC, optionD]
    question_type: str  # 'single' | 'multi'


# Match option labels: A. B． Ｃ、 etc. (fullwidth + halfwidth, Latin + Chinese)
_OPTION_PATTERN = re.compile(
    r"[Ａ-ＺA-Z]\s*[.．、]\s*([^\nＡ-ＺA-Z]+?)(?=\s*[Ａ-ＺA-Z]\s*[.．、]|\s*$)"
)


def parse(raw_text: str, question_type: str) -> ParsedChoiceQuestion | None:
    """Parse a single choice question from raw text."""
    options: list[str] = []

    for m in _OPTION_PATTERN.finditer(raw_text):
        opt_text = m.group(1).strip()
        if 0 < len(opt_text) < 500:
            options.append(opt_text)

    if len(options) < 2:
        return None

    # Find the first option to split question text from options
    first_opt_match = re.search(r"[Ａ-ＺA-Z]\s*[.．、]", raw_text)
    if first_opt_match:
        question_text = raw_text[:first_opt_match.start()].strip()
    else:
        question_text = raw_text

    # Clean up question text
    question_text = re.sub(r"^\d+\s*[.．、]\s*", "", question_text)
    question_text = re.sub(r"[\s　]+$", "", question_text)
    question_text = re.sub(r"[·•]\s*", "", question_text)
    question_text = question_text.strip()

    if len(question_text) < 5:
        return None

    return ParsedChoiceQuestion(
        question_text=question_text,
        options=options[:4],  # Max 4 options
        question_type=question_type,
    )

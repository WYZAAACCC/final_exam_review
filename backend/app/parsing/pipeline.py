"""
Orchestration pipeline: discover files → parse → merge answers → AI verify → validate.

Handles both DOCX and PDF file formats.
Supports optional AI-powered answer verification and explanation generation via DeepSeek.
"""

import asyncio
import os
from pathlib import Path
from dataclasses import dataclass, field
from app.parsing.docx_parser import extract_text as extract_docx
from app.parsing.pdf_parser import extract_text as extract_pdf
from app.parsing.question_splitter import split_by_question_type, split_into_questions
from app.parsing.choice_parser import parse as parse_choice
from app.parsing.judge_parser import parse as parse_judge
from app.parsing.answer_parser import parse_answers
from app.parsing.metadata import extract_metadata


@dataclass
class ParsedQuestion:
    subject: str
    chapter: str
    knowledge_point: str
    question_type: str  # 'single' | 'multi' | 'judge'
    question_text: str
    option_a: str = ""
    option_b: str = ""
    option_c: str = ""
    option_d: str = ""
    correct_answer: str = ""
    explanation: str = ""
    exam_year: str = ""
    source_file: str = ""
    error_rate: float | None = None


def _extract_text(file_path: str) -> str:
    """Extract text from DOCX, PDF, TXT, or MD based on file extension."""
    ext = Path(file_path).suffix.lower()
    if ext == ".docx":
        return extract_docx(file_path)
    elif ext == ".pdf":
        return extract_pdf(file_path)
    elif ext in (".txt", ".md"):
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    else:
        raise ValueError(f"Unsupported file format: {ext}")


def _find_answer_file(question_path: str) -> str | None:
    """Find the matching answer file for a question file."""
    dir_path = os.path.dirname(question_path)
    base = Path(question_path).stem
    # Try both PDF and DOCX answer files
    for ext in [".pdf", ".docx"]:
        for suffix in ["-答案", "-答案"]:
            candidate = os.path.join(dir_path, base + suffix + ext)
            if os.path.exists(candidate):
                return candidate
    return None


def parse_file(
    question_path: str,
    answer_path: str | None = None,
    *,
    subject: str | None = None,
    chapter: str | None = None,
    knowledge_point: str | None = None,
) -> list[ParsedQuestion]:
    """
    Parse a single question file (DOCX or PDF) and return structured questions.

    Args:
        question_path: Path to the question file
        answer_path: Optional explicit answer file path. If None, auto-detected.
        subject: Override auto-detected subject
        chapter: Override chapter
        knowledge_point: Override knowledge point
    """
    # Extract metadata
    meta = extract_metadata(question_path)
    final_subject = subject or meta["subject"]
    if not final_subject:
        raise ValueError(f"Cannot determine subject from path: {question_path}")
    final_chapter = chapter or meta["chapter"]
    final_kp = knowledge_point or meta["knowledge_point"]

    # Extract text
    text = _extract_text(question_path)

    # Split by type
    sections = split_by_question_type(text)
    if not sections:
        return []

    # Parse each section
    all_questions: list[ParsedQuestion] = []
    for section in sections:
        raw_questions = split_into_questions(section.content)

        for qnum, raw_text in raw_questions:
            if section.type == "judge":
                parsed = parse_judge(raw_text)
                if parsed:
                    all_questions.append(ParsedQuestion(
                        subject=final_subject,
                        chapter=final_chapter,
                        knowledge_point=final_kp,
                        question_type="judge",
                        question_text=parsed.question_text,
                        option_a="正确",
                        option_b="错误",
                        source_file=question_path,
                    ))
            else:
                parsed = parse_choice(raw_text, section.type)
                if parsed:
                    opts = parsed.options
                    all_questions.append(ParsedQuestion(
                        subject=final_subject,
                        chapter=final_chapter,
                        knowledge_point=final_kp,
                        question_type=parsed.question_type,
                        question_text=parsed.question_text,
                        option_a=opts[0] if len(opts) > 0 else "",
                        option_b=opts[1] if len(opts) > 1 else "",
                        option_c=opts[2] if len(opts) > 2 else "",
                        option_d=opts[3] if len(opts) > 3 else "",
                        source_file=question_path,
                    ))

    # Auto-detect answer file if not provided
    if answer_path is None:
        answer_path = _find_answer_file(question_path)

    # Merge answers
    if answer_path and os.path.exists(answer_path):
        answer_text = _extract_text(answer_path)
        answer_map = parse_answers(answer_text)

        # Answers are matched by type + sequential number within each type
        counters = {"single": 0, "multi": 0, "judge": 0}
        for q in all_questions:
            counters[q.question_type] += 1
            key = f"{q.question_type}_{counters[q.question_type]}"
            if key in answer_map:
                q.correct_answer = answer_map[key].answer
                q.explanation = answer_map[key].explanation

    return all_questions


def find_docx_files(root_dir: str) -> list[str]:
    """Recursively find all .docx question files (not answer files) in a directory."""
    files = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Skip merged/combined directories
        dirnames[:] = [d for d in dirnames if "逐章合并版" not in d and "合并打印版" not in d]
        for fname in filenames:
            if fname.endswith(".docx") and "-答案" not in fname and not fname.startswith("~$"):
                files.append(os.path.join(dirpath, fname))
    return files


def find_pdf_files(root_dir: str) -> list[str]:
    """Recursively find all .pdf question files (not answer files) in a directory."""
    files = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if "逐章合并版" not in d and "合并打印版" not in d]
        for fname in filenames:
            if fname.endswith(".pdf") and "-答案" not in fname.lower():
                files.append(os.path.join(dirpath, fname))
    return files


async def verify_answers_with_ai(questions: list[ParsedQuestion]) -> int:
    """Batch-verify answers via DeepSeek API. Returns number of corrections made."""
    from app.services.deepseek_service import batch_verify_answers

    payloads = [
        {
            "question_text": q.question_text,
            "options": [q.option_a, q.option_b, q.option_c, q.option_d],
            "parsed_answer": q.correct_answer,
        }
        for q in questions
        if q.correct_answer  # Only verify questions that have answers
    ]

    if not payloads:
        return 0

    results = await batch_verify_answers(payloads)
    corrections = 0
    verified_indices = [i for i, q in enumerate(questions) if q.correct_answer]

    for payload_idx, verified_q_idx in enumerate(verified_indices):
        ai_result = results[payload_idx]
        if ai_result.get("confidence", 0) > 0.7:
            ai_answer = ai_result["answer"]
            current = questions[verified_q_idx].correct_answer
            # Normalize judge answers
            if questions[verified_q_idx].question_type == "judge":
                if ai_answer == "A":
                    ai_answer = "正确"
                elif ai_answer == "B":
                    ai_answer = "错误"
            if ai_answer and ai_answer != current:
                questions[verified_q_idx].correct_answer = ai_answer
                corrections += 1

    return corrections


async def generate_explanations_with_ai(questions: list[ParsedQuestion]) -> int:
    """Batch-generate explanations for questions missing them. Returns number generated."""
    from app.services.deepseek_service import batch_generate_explanations

    missing = [
        {
            "question_text": q.question_text,
            "correct_answer": q.correct_answer,
            "options": [q.option_a, q.option_b, q.option_c, q.option_d],
        }
        for q in questions
        if not q.explanation and q.correct_answer
    ]

    if not missing:
        return 0

    explanations = await batch_generate_explanations(missing)
    generated = 0
    missing_indices = [i for i, q in enumerate(questions) if not q.explanation and q.correct_answer]

    for payload_idx, q_idx in enumerate(missing_indices):
        if explanations[payload_idx]:
            questions[q_idx].explanation = explanations[payload_idx]
            generated += 1

    return generated


async def parse_file_with_ai(
    question_path: str,
    answer_path: str | None = None,
    *,
    subject: str | None = None,
    chapter: str | None = None,
    knowledge_point: str | None = None,
    ai_verify: bool = True,
    ai_explain: bool = True,
) -> list[ParsedQuestion]:
    """
    Parse a question file with AI-powered answer verification and explanation generation.

    Uses the standard parser pipeline first, then enhances results with DeepSeek API calls.
    """
    questions = parse_file(
        question_path, answer_path,
        subject=subject, chapter=chapter, knowledge_point=knowledge_point,
    )

    if not questions:
        return questions

    if ai_verify:
        corrections = await verify_answers_with_ai(questions)
        if corrections > 0:
            print(f"  AI corrected {corrections} answers in {os.path.basename(question_path)}")

    if ai_explain:
        generated = await generate_explanations_with_ai(questions)
        if generated > 0:
            print(f"  AI generated {generated} explanations in {os.path.basename(question_path)}")

    return questions


async def batch_parse_with_ai(
    file_paths: list[str],
    *,
    ai_verify: bool = True,
    ai_explain: bool = True,
    max_concurrent: int = 5,
) -> list[ParsedQuestion]:
    """
    Parse multiple question files in parallel with AI enhancement.

    Args:
        file_paths: List of paths to question files.
        ai_verify: Whether to verify answers via DeepSeek API.
        ai_explain: Whether to generate missing explanations via DeepSeek API.
        max_concurrent: Maximum number of files to process concurrently.
    """
    semaphore = asyncio.Semaphore(max_concurrent)
    all_questions: list[ParsedQuestion] = []

    async def process_one(path: str) -> list[ParsedQuestion]:
        async with semaphore:
            return await parse_file_with_ai(path, ai_verify=ai_verify, ai_explain=ai_explain)

    tasks = [process_one(path) for path in file_paths]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    for i, result in enumerate(results):
        if isinstance(result, Exception):
            print(f"Error processing {file_paths[i]}: {result}")
        else:
            all_questions.extend(result)

    return all_questions

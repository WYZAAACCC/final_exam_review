"""
Extract metadata (subject, chapter, knowledge point) from file paths.

The VIP题库 directory structure follows this pattern:
    26年VIP题库【完整版】/
        01 实务/    → subject = "shiwu"
        02 经济法/  → subject = "jingji"

File naming convention:
    第X章第Y节 <知识点名>.docx
    第X节 <知识点名>.docx
"""

import re
from pathlib import Path
from config.chapter_map import CHAPTER_MAP


def detect_subject(file_path: str) -> str | None:
    """Detect subject from path: '01 实务' → 'shiwu', '02 经济法' → 'jingji'."""
    path = file_path.replace("\\", "/")
    lower = path.lower()
    if "01 实务" in path:
        return "shiwu"
    if "02 经济法" in path:
        return "jingji"
    if "gongcheng" in lower or "工程材料" in path or "工程材料学" in path:
        return "gongcheng"
    return None


def infer_knowledge(file_path: str) -> str:
    """
    Extract knowledge point name from filename.
    Removes chapter/section prefixes and answer suffixes.
    """
    base = Path(file_path).stem

    # Remove "第X章第Y节 " or "第X节 " prefix
    knowledge = re.sub(r"^第\d+章[\s]*第?\d*节[\s]*", "", base)
    knowledge = re.sub(r"^第\d+节[\s]*", "", knowledge)

    # Remove "-答案" suffix
    knowledge = re.sub(r"[-_]\s*答案$", "", knowledge)

    # Remove parenthetical suffixes: （xxx） or (xxx)
    knowledge = re.sub(r"[\s（(][^）)]*[）)]\s*$", "", knowledge)

    return knowledge.strip()


def resolve_chapter(knowledge: str) -> str | None:
    """Map a knowledge point name to its parent chapter via CHAPTER_MAP."""
    return CHAPTER_MAP.get(knowledge)


def extract_metadata(file_path: str) -> dict:
    """
    Extract all metadata from a file path.
    Returns {subject, chapter, knowledge_point} or None values if unresolvable.
    """
    knowledge = infer_knowledge(file_path)
    subject = detect_subject(file_path)
    chapter = resolve_chapter(knowledge)
    return {
        "subject": subject,
        "chapter": chapter or knowledge,
        "knowledge_point": knowledge,
        "source_file": file_path,
    }

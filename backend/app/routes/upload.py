"""Unified upload endpoint — accepts all file types, auto-detects and processes."""
import os
import json
import re
import asyncio
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query, BackgroundTasks, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Question, StudyMaterial

router = APIRouter(prefix="/api/v1", tags=["upload"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

VIDEO_DIR = UPLOAD_DIR / "videos"
VIDEO_DIR.mkdir(exist_ok=True)

MATERIAL_DIR = UPLOAD_DIR / "materials"
MATERIAL_DIR.mkdir(exist_ok=True)

IMAGES_DIR = Path(__file__).resolve().parent.parent.parent.parent / "_local" / "工程材料_复习资料" / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

DOC_EXTENSIONS = {'.pdf', '.docx', '.doc', '.ppt', '.pptx', '.txt', '.md'}
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'}
VIDEO_EXTENSIONS = {'.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.webm'}


def detect_file_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in DOC_EXTENSIONS:
        return "document"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return "unknown"


async def _llm_extract_questions(filepath: str, subject: str, source_file: str, db: AsyncSession) -> int:
    """Use LLM to extract questions from document text and import into DB."""
    from app.services.deepseek_service import get_client, DEEPSEEK_MODEL

    ext = Path(filepath).suffix.lower()
    try:
        if ext in ('.txt', '.md'):
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        elif ext == '.docx':
            from app.parsing.docx_parser import extract_text
            text = extract_text(filepath)
        elif ext == '.pdf':
            from app.parsing.pdf_parser import extract_text
            text = extract_text(filepath)
        else:
            return 0
    except Exception:
        return 0

    if len(text) < 20:
        return 0

    # Truncate very long texts
    if len(text) > 8000:
        text = text[:8000]

    client = get_client()
    prompt = f"""请从以下文档内容中提取所有题目，返回JSON数组格式。

文档内容：
{text}

对于每道题，返回一个JSON对象：
{{
    "question_type": "single"或"multi"或"judge"或"填空"或"简答"或"名词解释",
    "question_text": "题目正文",
    "option_a": "选项A（如有）",
    "option_b": "选项B（如有）",
    "option_c": "选项C（如有）",
    "option_d": "选项D（如有）",
    "correct_answer": "正确答案",
    "explanation": "解析"
}}

对于判断题，option_a="正确"，option_b="错误"。
没有选项的题（填空/简答），选项字段留空字符串。
请直接回复JSON数组，不要包含其他文本。"""

    try:
        response = await client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=4000,
        )
        content = response.choices[0].message.content
        json_match = re.search(r'\[[\s\S]*\]', content)
        if not json_match:
            return 0
        items = json.loads(json_match.group())

        imported = 0
        for item in items:
            if not isinstance(item, dict) or not item.get("question_text"):
                continue
            qtype = item.get("question_type", "single")
            # Normalize types
            type_map = {
                "single": "single", "multi": "multi", "judge": "judge",
                "选择题": "选择题", "判断题": "判断题", "填空": "填空题",
                "填空题": "填空题", "简答": "简答题", "简答题": "简答题",
                "名词解释": "名词解释",
            }
            normalized_type = type_map.get(qtype, qtype)

            q = Question(
                subject=subject or "",
                chapter="",
                knowledge_point="",
                question_type=normalized_type,
                question_text=str(item.get("question_text", ""))[:1000],
                option_a=str(item.get("option_a", "") or "")[:500],
                option_b=str(item.get("option_b", "") or "")[:500],
                option_c=str(item.get("option_c", "") or "")[:500],
                option_d=str(item.get("option_d", "") or "")[:500],
                correct_answer=str(item.get("correct_answer", "") or "")[:200],
                explanation=str(item.get("explanation", "") or "")[:2000],
                source_file=source_file,
            )
            db.add(q)
            imported += 1
        return imported
    except Exception:
        return 0


@router.post("/upload")
async def unified_upload(
    file: UploadFile = File(...),
    subject: str = Query(""),
    process: str = Query("auto"),  # auto, questions, materials, video, images
    db: AsyncSession = Depends(get_db),
):
    """Upload any file type. Auto-detects and routes to appropriate processor."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    file_type = detect_file_type(file.filename)
    ext = Path(file.filename).suffix.lower()

    actions: list[str] = []
    results = {
        "filename": file.filename,
        "file_type": file_type,
        "actions": actions,
        "questions_created": 0,
        "material_created": 0,
        "video_analysis_id": None,
        "images_saved": 0,
        "error": "",
    }

    # ---- DOCUMENTS (PDF, DOCX, PPT, TXT) ----
    if file_type == "document":
        dest = UPLOAD_DIR / file.filename
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
        results["actions"].append("file_saved")

        if process in ("auto", "questions"):
            try:
                from app.parsing.pipeline import parse_file
                parsed = parse_file(str(dest), subject=subject or None)
                imported = 0
                for pq in parsed:
                    q = Question(
                        subject=pq.subject or subject or "",
                        chapter=pq.chapter or "",
                        knowledge_point=pq.knowledge_point or "",
                        question_type=pq.question_type,
                        question_text=pq.question_text,
                        option_a=pq.option_a or "",
                        option_b=pq.option_b or "",
                        option_c=pq.option_c or "",
                        option_d=pq.option_d or "",
                        correct_answer=pq.correct_answer or "",
                        explanation=pq.explanation or "",
                        source_file=file.filename,
                    )
                    db.add(q)
                    imported += 1
                if imported > 0:
                    await db.commit()
                    results["questions_created"] = imported
                    results["actions"].append(f"questions_imported:{imported}")
                else:
                    # Fallback: use LLM to extract questions from text
                    imported = await _llm_extract_questions(
                        str(dest), subject or "", file.filename, db
                    )
                    if imported > 0:
                        await db.commit()
                        results["questions_created"] = imported
                        results["actions"].append(f"llm_questions_imported:{imported}")
            except Exception as e:
                # Try LLM fallback on parse failure
                try:
                    imported = await _llm_extract_questions(
                        str(dest), subject or "", file.filename, db
                    )
                    if imported > 0:
                        await db.commit()
                        results["questions_created"] = imported
                        results["actions"].append(f"llm_questions_imported:{imported}")
                except Exception:
                    pass
                if not results["questions_created"]:
                    results["error"] = f"Question extraction failed: {e}"

        if process in ("auto", "materials"):
            try:
                _generate_material_from_file(str(dest), subject, db)
                await db.commit()
                results["material_created"] = 1
                results["actions"].append("material_generated")
            except Exception as e:
                if not results["error"]:
                    results["error"] = f"Material generation failed: {e}"

    # ---- IMAGES ----
    elif file_type == "image":
        dest = IMAGES_DIR / file.filename
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
        results["images_saved"] = 1
        results["actions"].append("image_saved")
        try:
            matched = _match_image_to_questions(file.filename, db)
            results["actions"].append(f"matched_to_{matched}_questions")
        except Exception:
            pass

    # ---- VIDEO ----
    elif file_type == "video":
        dest = VIDEO_DIR / file.filename
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
        results["actions"].append("video_saved")
        try:
            from app.routes.video import _create_video_analysis
            analysis = await _create_video_analysis(
                title=file.filename,
                filepath=str(dest),
                subject=subject or "",
                db=db,
            )
            results["video_analysis_id"] = analysis.id
            results["actions"].append("video_analysis_created")
        except Exception as e:
            if not results["error"]:
                results["error"] = f"Video analysis creation failed: {e}"

    else:
        dest = UPLOAD_DIR / file.filename
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
        results["actions"].append("file_saved")
        results["error"] = f"Unknown file type: {ext}"

    return results


@router.post("/upload/multiple")
async def unified_upload_multiple(
    files: list[UploadFile] = File(...),
    subject: str = Query(""),
    process: str = Query("auto"),
    db: AsyncSession = Depends(get_db),
):
    """Upload multiple files at once."""
    all_results = []
    for file in files:
        result = await unified_upload(file, subject, process, db)
        all_results.append(result)
    return {
        "total": len(files),
        "results": all_results,
        "questions_total": sum(r["questions_created"] for r in all_results),
        "materials_total": sum(r["material_created"] for r in all_results),
        "images_total": sum(r["images_saved"] for r in all_results),
    }


@router.get("/upload/supported-types")
async def supported_types():
    """Return supported file types."""
    return {
        "documents": sorted(DOC_EXTENSIONS),
        "images": sorted(IMAGE_EXTENSIONS),
        "videos": sorted(VIDEO_EXTENSIONS),
    }


def _match_image_to_questions(filename: str, db) -> int:
    """Try to match an image filename to questions with '图片' markers."""
    import sqlite3
    db_path = Path(__file__).resolve().parent.parent.parent / "quiz.db"
    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, image_paths FROM questions WHERE question_text LIKE ?",
            (f"%{filename}%",)
        )
        matches = cursor.fetchall()
        for qid, existing_paths in matches:
            paths = []
            if existing_paths:
                try:
                    paths = json.loads(existing_paths)
                except Exception:
                    paths = []
            if filename not in paths:
                paths.append(filename)
            cursor.execute(
                "UPDATE questions SET image_paths = ?, has_images = 1 WHERE id = ?",
                (json.dumps(paths, ensure_ascii=False), qid)
            )
        conn.commit()
        return len(matches)
    finally:
        conn.close()


def _generate_material_from_file(filepath: str, subject: str, db) -> None:
    """Generate a study material entry from an uploaded file."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception:
        return

    if len(content) < 50:
        return

    material = StudyMaterial(
        user_id=1,
        subject=subject or "",
        material_type="review",
        title=f"复习资料 - {Path(filepath).stem}",
        content_md=content[:5000],
    )
    db.add(material)

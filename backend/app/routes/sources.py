"""Sources and import endpoints."""
import os
import shutil
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, distinct, case
from app.database import get_db
from app.models import Question
from app.parsing.pipeline import parse_file
from pathlib import Path

router = APIRouter(prefix="/api/v1", tags=["sources"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


@router.get("/sources")
async def list_sources(
    subject: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List unique source files with question counts."""
    query = select(
        Question.source_file,
        Question.subject,
        func.count(Question.id).label("count"),
    ).where(Question.source_file != "")

    if subject:
        query = query.where(Question.subject == subject)

    query = query.group_by(Question.source_file).order_by(Question.source_file)

    result = await db.execute(query)
    rows = result.all()

    return [
        {
            "source_file": row[0],
            "subject": row[1],
            "question_count": row[2],
            "answered_count": 0,
        }
        for row in rows
    ]


@router.get("/chapters-from-data")
async def chapters_from_data(
    subject: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List chapters and knowledge points from actual question data."""
    conditions = []
    if subject:
        conditions.append(Question.subject == subject)

    # Get distinct chapters and their knowledge points
    query = select(
        Question.subject,
        Question.chapter,
        func.count(distinct(Question.knowledge_point)).label("kp_count"),
        func.count(Question.id).label("q_count"),
    )
    if conditions:
        from sqlalchemy import and_
        query = query.where(and_(*conditions))
    query = query.where(Question.chapter != "").group_by(Question.subject, Question.chapter).order_by(Question.chapter)

    result = await db.execute(query)
    rows = result.all()

    chapters = []
    for row in rows:
        # Get knowledge points for this chapter
        kp_query = select(
            Question.knowledge_point,
            func.count(Question.id).label("count"),
        ).where(
            Question.subject == row[0],
            Question.chapter == row[1],
            Question.knowledge_point != "",
        ).group_by(Question.knowledge_point)

        kp_result = await db.execute(kp_query)
        kps = [{"name": k[0], "count": k[1]} for k in kp_result.all() if k[0]]

        chapters.append({
            "subject": row[0],
            "chapter": row[1],
            "knowledge_point_count": row[2],
            "question_count": row[3],
            "knowledge_points": kps,
        })

    return chapters


@router.post("/import/upload")
async def upload_and_import(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a DOCX/PDF file and import questions from it."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in (".docx", ".pdf"):
        raise HTTPException(status_code=400, detail="Only .docx and .pdf files are supported")

    # Save uploaded file
    dest = UPLOAD_DIR / file.filename
    with open(dest, "wb") as f:
        content = await file.read()
        f.write(content)

    # Check for matching answer file
    answer_path = None
    stem = dest.stem
    for ans_suffix in ["-答案", "-答案"]:
        for ans_ext in [".pdf", ".docx"]:
            candidate = UPLOAD_DIR / f"{stem}{ans_suffix}{ans_ext}"
            if candidate.exists():
                answer_path = str(candidate)
                break

    # Parse
    try:
        questions = parse_file(str(dest), answer_path)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {e}")

    if not questions:
        raise HTTPException(status_code=422, detail="No questions found in the file")

    # Import into DB
    imported = 0
    for pq in questions:
        q = Question(
            subject=pq.subject,
            chapter=pq.chapter or "",
            knowledge_point=pq.knowledge_point or "",
            question_type=pq.question_type,
            question_text=pq.question_text,
            option_a=pq.option_a,
            option_b=pq.option_b,
            option_c=pq.option_c,
            option_d=pq.option_d,
            correct_answer=pq.correct_answer,
            explanation=pq.explanation or "",
            source_file=file.filename,
        )
        db.add(q)
        imported += 1

    await db.commit()

    answered = sum(1 for q in questions if q.correct_answer)
    return {
        "status": "ok",
        "filename": file.filename,
        "questions_found": len(questions),
        "questions_with_answers": answered,
        "imported": imported,
    }

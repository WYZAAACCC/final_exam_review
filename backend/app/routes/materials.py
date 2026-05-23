"""Materials generation routes - generate review materials from course documents."""
import os
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, Field
from app.database import get_db
from app.models import StudyMaterial, Question
from app.services.material_service import MaterialGenerator
from config.settings import settings

router = APIRouter(prefix="/api/v1/materials", tags=["materials"])


class GenerateRequest(BaseModel):
    input_dir: str = Field(..., description="Directory containing course documents")
    subject: str = Field(default="", description="Subject name")
    use_llm: bool = Field(default=True)
    level: str = Field(default="intermediate", description="Difficulty level: beginner, intermediate, advanced")
    focus_weak_points: bool = Field(default=False, description="Focus on user's weak knowledge points")


class GenerateFromVideoRequest(BaseModel):
    video_analysis_id: int
    subject: str = Field(default="")
    level: str = Field(default="intermediate", description="Difficulty level: beginner, intermediate, advanced")


@router.post("/generate")
async def generate_materials(body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """Generate review materials from a directory of course documents."""
    if not os.path.isdir(body.input_dir):
        raise HTTPException(status_code=400, detail=f"Directory not found: {body.input_dir}")

    # Fetch weak knowledge points if requested
    weak_points = []
    if body.focus_weak_points:
        from sqlalchemy import text
        wp_result = await db.execute(text("""
            SELECT q.knowledge_point, q.chapter,
                   CAST(SUM(CASE WHEN ua.is_correct THEN 1 ELSE 0 END) AS FLOAT) / COUNT(*) as mastery
            FROM user_answers ua
            JOIN questions q ON q.id = ua.question_id
            GROUP BY q.knowledge_point, q.chapter
            HAVING mastery < 0.6 AND COUNT(*) >= 3
            ORDER BY mastery ASC
            LIMIT 15
        """))
        weak_points = [f"{row[1]} - {row[0]} (掌握率: {row[2]:.0%})" for row in wp_result.fetchall()]

    output_dir = os.path.join(settings.output_dir, "materials")
    os.makedirs(output_dir, exist_ok=True)

    generator = MaterialGenerator()
    result = await generator.generate_from_directory(
        input_dir=body.input_dir,
        output_dir=output_dir,
        subject_name=body.subject,
        use_llm=body.use_llm,
        level=body.level,
        focus_weak_points=body.focus_weak_points,
        weak_points=weak_points,
    )

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    material = StudyMaterial(
        subject=result.get("subject", body.subject),
        material_type="review",
        title=f"{result['subject']} 复习笔记",
        content_md=open(result["output_md"], "r", encoding="utf-8").read() if os.path.exists(result["output_md"]) else "",
        file_path_md=result.get("output_md", ""),
        chapters_covered=",".join(
            f"第{ch['chapter_number']}章" for ch in result.get("chapters_data", [])
        ),
        difficulty_level=body.level,
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)

    return {
        "id": material.id,
        "subject": result["subject"],
        "chapters": len(result.get("chapters_data", [])),
        "files_parsed": result["files_parsed"],
        "output_md": result.get("output_md", ""),
    }


@router.post("/generate-from-video")
async def generate_from_video(body: GenerateFromVideoRequest, db: AsyncSession = Depends(get_db)):
    """Generate study notes from video analysis results."""
    from app.models import VideoAnalysis, LectureKeyPoint

    va_result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == body.video_analysis_id)
    )
    va = va_result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video analysis not found")
    if va.status != "completed":
        raise HTTPException(status_code=400, detail="Video analysis not yet completed")

    kp_result = await db.execute(
        select(LectureKeyPoint)
        .where(LectureKeyPoint.video_analysis_id == body.video_analysis_id)
        .order_by(LectureKeyPoint.timestamp_seconds)
    )
    key_points = kp_result.scalars().all()

    subject = body.subject or va.subject or "课程"
    md_lines = [
        f"# {subject} 课堂重点笔记",
        f"来源视频：{va.filename}",
        "",
        "## 核心考点",
        "",
    ]

    for kp in key_points:
        type_label = {
            "key_point": "重点",
            "difficult_point": "难点",
            "exam_focus": "易考点",
            "emphasis": "老师强调",
        }.get(kp.key_point_type, "要点")

        md_lines.append(f"- [{kp.timestamp_str}] **{type_label}**: {kp.content}")
        if kp.related_chapter:
            md_lines.append(f"  - 关联章节：{kp.related_chapter}")

    md_content = "\n".join(md_lines)

    output_dir = os.path.join(settings.output_dir, "materials")
    os.makedirs(output_dir, exist_ok=True)
    md_path = os.path.join(output_dir, f"{subject}_课堂笔记_{va.id}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    material = StudyMaterial(
        subject=subject,
        material_type="lecture_notes",
        title=f"{subject} 课堂笔记 - {va.filename}",
        content_md=md_content,
        file_path_md=md_path,
        source_video_id=va.id,
        chapters_covered="",
        question_count=len(key_points),
        difficulty_level=body.level,
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)

    return {
        "id": material.id,
        "subject": subject,
        "key_points_count": len(key_points),
        "output_md": md_path,
    }


@router.get("")
async def list_materials(
    subject: str = Query(None),
    material_type: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List generated study materials."""
    query = select(StudyMaterial)
    if subject:
        query = query.where(StudyMaterial.subject == subject)
    if material_type:
        query = query.where(StudyMaterial.material_type == material_type)
    query = query.order_by(StudyMaterial.created_at.desc())

    result = await db.execute(query)
    materials = result.scalars().all()

    return [
        {
            "id": m.id,
            "subject": m.subject,
            "material_type": m.material_type,
            "title": m.title,
            "file_path_md": m.file_path_md,
            "file_path_docx": m.file_path_docx,
            "file_path_pdf": m.file_path_pdf,
            "source_video_id": m.source_video_id,
            "chapters_covered": m.chapters_covered,
            "question_count": m.question_count,
            "difficulty_level": m.difficulty_level,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in materials
    ]


@router.get("/{material_id}")
async def get_material(material_id: int, db: AsyncSession = Depends(get_db)):
    """Get a study material's content with related practice questions."""
    result = await db.execute(
        select(StudyMaterial).where(StudyMaterial.id == material_id)
    )
    m = result.scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Material not found")

    # Fetch related questions based on subject + chapters
    related_questions = []
    if m.subject:
        q_conditions = [Question.subject == m.subject]
        if m.chapters_covered:
            chapters = [c.strip() for c in m.chapters_covered.split(",") if c.strip()]
            if chapters:
                from sqlalchemy import or_
                q_conditions.append(or_(Question.chapter.in_(chapters)))
        q_result = await db.execute(
            select(Question).where(*q_conditions).limit(10)
        )
        qs = q_result.scalars().all()
        related_questions = [
            {
                "id": q.id,
                "question_type": q.question_type,
                "question_text": q.question_text[:150],
                "chapter": q.chapter,
                "knowledge_point": q.knowledge_point,
            }
            for q in qs
        ]

    return {
        "id": m.id,
        "subject": m.subject,
        "material_type": m.material_type,
        "title": m.title,
        "content_md": m.content_md,
        "file_path_md": m.file_path_md,
        "file_path_docx": m.file_path_docx,
        "file_path_pdf": m.file_path_pdf,
        "source_video_id": m.source_video_id,
        "chapters_covered": m.chapters_covered,
        "question_count": m.question_count,
        "difficulty_level": m.difficulty_level,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "related_questions": related_questions,
    }


@router.get("/{material_id}/download")
async def download_material(material_id: int, format: str = Query("md"), db: AsyncSession = Depends(get_db)):
    """Download a study material file."""
    from fastapi.responses import FileResponse

    result = await db.execute(
        select(StudyMaterial).where(StudyMaterial.id == material_id)
    )
    m = result.scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Material not found")

    file_path = None
    if format == "md":
        file_path = m.file_path_md
    elif format == "docx":
        file_path = m.file_path_docx
    elif format == "pdf":
        file_path = m.file_path_pdf

    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(file_path, filename=os.path.basename(file_path))

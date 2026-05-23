from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Subject, Chapter, KnowledgePoint, Question
from app.schemas.subject import SubjectInfo, SubjectDetail, ChapterInfo, KnowledgePointInfo

router = APIRouter(prefix="/api/v1/subjects", tags=["subjects"])


@router.get("", response_model=list[SubjectInfo])
async def list_subjects(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Subject).order_by(Subject.id))
    subjects = result.scalars().all()
    out = []
    for s in subjects:
        count_q = select(func.count(Question.id)).where(Question.subject == s.code)
        count = (await db.execute(count_q)).scalar() or 0
        out.append(SubjectInfo(id=s.id, code=s.code, name=s.name, question_count=count))
    return out


@router.get("/{code}", response_model=SubjectDetail)
async def get_subject(code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Subject).where(Subject.code == code))
    subject = result.scalar_one_or_none()
    if not subject:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Subject not found")

    total_q = (await db.execute(
        select(func.count(Question.id)).where(Question.subject == code)
    )).scalar() or 0

    ch_result = await db.execute(
        select(Chapter).where(Chapter.subject_id == subject.id).order_by(Chapter.sort_order)
    )
    chapters = ch_result.scalars().all()

    chapter_infos = []
    for ch in chapters:
        ch_count = (await db.execute(
            select(func.count(Question.id)).where(
                Question.subject == code, Question.chapter == ch.name
            )
        )).scalar() or 0

        kp_result = await db.execute(
            select(KnowledgePoint).where(KnowledgePoint.chapter_id == ch.id).order_by(KnowledgePoint.sort_order)
        )
        kps = kp_result.scalars().all()

        kp_infos = []
        for kp in kps:
            kp_count = (await db.execute(
                select(func.count(Question.id)).where(
                    Question.subject == code,
                    Question.chapter == ch.name,
                    Question.knowledge_point == kp.name,
                )
            )).scalar() or 0
            kp_infos.append(KnowledgePointInfo(id=kp.id, name=kp.name, question_count=kp_count))

        chapter_infos.append(ChapterInfo(
            id=ch.id, name=ch.name, sort_order=ch.sort_order,
            question_count=ch_count, knowledge_points=kp_infos,
        ))

    return SubjectDetail(
        id=subject.id, code=subject.code, name=subject.name,
        question_count=total_q, chapters=chapter_infos,
    )

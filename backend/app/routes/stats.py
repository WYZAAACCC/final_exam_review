from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Question, UserAnswer, WrongAnswer, QuizSession
from app.schemas.stats import StatsOverview, SubjectStats, WeakPoint

router = APIRouter(prefix="/api/v1/stats", tags=["stats"])


@router.get("/overview", response_model=StatsOverview)
async def stats_overview(db: AsyncSession = Depends(get_db)):
    total_q = (await db.execute(select(func.count(Question.id)))).scalar() or 0
    total_answered = (await db.execute(select(func.count(UserAnswer.id)))).scalar() or 0
    total_correct = (await db.execute(
        select(func.count(UserAnswer.id)).where(UserAnswer.is_correct == 1)
    )).scalar() or 0
    wrong_count = (await db.execute(select(func.count(WrongAnswer.id)))).scalar() or 0
    quiz_count = (await db.execute(
        select(func.count(QuizSession.id)).where(QuizSession.completed_at.isnot(None))
    )).scalar() or 0
    accuracy = (total_correct / total_answered * 100) if total_answered > 0 else 0.0

    return StatsOverview(
        total_answered=total_answered,
        total_correct=total_correct,
        accuracy=round(accuracy, 1),
        wrong_count=wrong_count,
        total_questions=total_q,
        quiz_count=quiz_count,
    )


@router.get("/by-subject", response_model=list[SubjectStats])
async def stats_by_subject(db: AsyncSession = Depends(get_db)):
    from app.models import Subject

    subject_result = await db.execute(select(Subject).order_by(Subject.id))
    subjects = subject_result.scalars().all()

    out = []
    for s in subjects:
        q_ids_subq = select(Question.id).where(Question.subject == s.code)
        total_answered = (await db.execute(
            select(func.count(UserAnswer.id)).where(UserAnswer.question_id.in_(q_ids_subq))
        )).scalar() or 0
        total_correct = (await db.execute(
            select(func.count(UserAnswer.id)).where(
                UserAnswer.is_correct == 1,
                UserAnswer.question_id.in_(q_ids_subq),
            )
        )).scalar() or 0
        accuracy = (total_correct / total_answered * 100) if total_answered > 0 else 0.0
        out.append(SubjectStats(
            code=s.code, name=s.name,
            total_answered=total_answered,
            total_correct=total_correct,
            accuracy=round(accuracy, 1),
        ))
    return out


@router.get("/weak-points", response_model=list[WeakPoint])
async def weak_points(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(
            Question.knowledge_point,
            Question.chapter,
            Question.subject,
            func.sum(WrongAnswer.incorrect_count).label("total_wrong"),
        )
        .join(WrongAnswer, WrongAnswer.question_id == Question.id)
        .group_by(Question.knowledge_point, Question.chapter, Question.subject)
        .order_by(func.sum(WrongAnswer.incorrect_count).desc())
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()
    return [
        WeakPoint(
            knowledge_point=row[0],
            chapter=row[1],
            subject=row[2],
            wrong_count=row[3],
        )
        for row in rows
    ]


@router.get("/mastery")
async def stats_mastery(subject: str = Query(""), db: AsyncSession = Depends(get_db)):
    """Get per-knowledge-point mastery percentages."""
    from app.models import UserAnswer, KnowledgePoint, Chapter
    from sqlalchemy import and_

    # Get all questions with their answers
    q = select(
        Question.knowledge_point,
        Question.chapter,
        Question.subject,
        func.count(UserAnswer.id).label("total"),
        func.sum(UserAnswer.is_correct).label("correct"),
    ).outerjoin(
        UserAnswer, and_(
            UserAnswer.question_id == Question.id,
            UserAnswer.user_id == 1,
        )
    ).group_by(Question.knowledge_point, Question.chapter, Question.subject)

    if subject:
        q = q.where(Question.subject == subject)

    result = await db.execute(q)
    rows = result.all()

    mastery = {}
    for kp_name, chapter, subj, total, correct in rows:
        if not kp_name:
            continue
        key = f"{subj}|{chapter}|{kp_name}"
        total_ans = total or 0
        correct_ans = correct or 0
        mastery[key] = {
            "subject": subj,
            "chapter": chapter,
            "knowledge_point": kp_name,
            "total_answered": total_ans,
            "correct": correct_ans,
            "mastery_pct": round(correct_ans / total_ans * 100, 1) if total_ans > 0 else 0,
        }

    return list(mastery.values())


@router.get("/history", response_model=list[dict])
async def stats_history(limit: int = Query(5, ge=1, le=20), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(QuizSession)
        .where(QuizSession.completed_at.isnot(None))
        .order_by(QuizSession.completed_at.desc())
        .limit(limit)
    )
    sessions = result.scalars().all()
    return [
        {
            "id": s.id,
            "mode": s.mode,
            "subject": s.subject_filter,
            "total": s.total_questions,
            "correct": s.correct_count,
            "accuracy": round(s.correct_count / s.total_questions * 100, 1) if s.total_questions else 0,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        }
        for s in sessions
    ]

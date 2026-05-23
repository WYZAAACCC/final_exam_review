from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from app.database import get_db
from app.models import Question, UserAnswer, WrongAnswer, QuizSession
from app.schemas.quiz import (
    QuizStartRequest, QuizStartResponse,
    QuizSubmitRequest, QuizSubmitResponse, QuizCompleteResponse,
)

router = APIRouter(prefix="/api/v1/quiz", tags=["quiz"])


@router.post("/start", response_model=QuizStartResponse)
async def start_quiz(body: QuizStartRequest, db: AsyncSession = Depends(get_db)):
    conditions = []
    if body.subject:
        conditions.append(Question.subject == body.subject)
    if body.chapter:
        conditions.append(Question.chapter == body.chapter)
    if body.knowledge_point:
        conditions.append(Question.knowledge_point == body.knowledge_point)
    if body.question_type:
        if body.question_type == "选择题":
            conditions.append(Question.question_type.in_(["single", "multi", "选择题"]))
        elif body.question_type == "判断题":
            conditions.append(Question.question_type.in_(["judge", "判断题"]))
        elif body.question_type == "大题":
            conditions.append(Question.question_type.in_(["简答题", "计算题", "名词解释"]))
        else:
            conditions.append(Question.question_type == body.question_type)

    query = select(Question)
    if conditions:
        query = query.where(and_(*conditions))

    if body.mode == "wrong":
        wrong_subq = select(WrongAnswer.question_id)
        wr_result = await db.execute(wrong_subq)
        wrong_ids = [r[0] for r in wr_result.all()]
        if not wrong_ids:
            raise HTTPException(status_code=400, detail="No wrong answers to review")
        if conditions:
            query = query.where(Question.id.in_(wrong_ids))
        else:
            query = select(Question).where(Question.id.in_(wrong_ids))
    elif body.mode in ("sprint", "random"):
        query = query.order_by(func.random())
        if body.mode == "sprint":
            query = query.limit(body.count or 10)
        elif body.count:
            query = query.limit(body.count)
    else:
        query = query.order_by(Question.id)
        if body.count:
            query = query.limit(body.count)

    result = await db.execute(query)
    questions = result.scalars().all()

    if not questions:
        raise HTTPException(status_code=400, detail="No questions found for the given filters")

    session = QuizSession(
        mode=body.mode,
        subject_filter=body.subject,
        chapter_filter=body.chapter,
        kp_filter=body.knowledge_point,
        total_questions=len(questions),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    return QuizStartResponse(
        quiz_id=session.id,
        mode=body.mode,
        total_questions=len(questions),
        questions=[q.id for q in questions],
    )


@router.post("/{quiz_id}/submit", response_model=QuizSubmitResponse)
async def submit_quiz_answer(
    quiz_id: int,
    body: QuizSubmitRequest,
    db: AsyncSession = Depends(get_db),
):
    session_result = await db.execute(select(QuizSession).where(QuizSession.id == quiz_id))
    session = session_result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Quiz session not found")
    if session.completed_at:
        raise HTTPException(status_code=400, detail="Quiz already completed")

    q_result = await db.execute(select(Question).where(Question.id == body.question_id))
    q = q_result.scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")

    is_correct = body.user_answer.strip().upper() == q.correct_answer.strip().upper()

    # Update spaced repetition
    from app.services.spaced_repetition_service import SpacedRepetitionService
    srs = SpacedRepetitionService(db)
    await srs.process_answer(user_id=1, question_id=body.question_id, is_correct=is_correct)

    ua = UserAnswer(
        user_id=1,
        question_id=body.question_id,
        user_answer=body.user_answer,
        is_correct=1 if is_correct else 0,
    )
    db.add(ua)

    if is_correct:
        session.correct_count += 1
        wr_result = await db.execute(
            select(WrongAnswer).where(
                WrongAnswer.user_id == 1,
                WrongAnswer.question_id == body.question_id,
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr:
            await db.delete(wr)
    else:
        wr_result = await db.execute(
            select(WrongAnswer).where(
                WrongAnswer.user_id == 1,
                WrongAnswer.question_id == body.question_id,
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr:
            wr.incorrect_count += 1
            wr.last_answer = body.user_answer
        else:
            wr = WrongAnswer(
                user_id=1,
                question_id=body.question_id,
                incorrect_count=1,
                last_answer=body.user_answer,
            )
            db.add(wr)

    # Count answered questions for this session
    count_q = select(func.count(UserAnswer.id)).where(
        UserAnswer.question_id.in_(
            select(Question.id).where(
                Question.subject == session.subject_filter
            ) if session.subject_filter else select(Question.id)
        )
    )

    await db.commit()

    return QuizSubmitResponse(
        question_id=body.question_id,
        user_answer=body.user_answer,
        correct_answer=q.correct_answer,
        is_correct=is_correct,
        explanation=q.explanation or "",
        current_index=body.current_index,
        total_questions=session.total_questions,
    )


@router.post("/{quiz_id}/complete", response_model=QuizCompleteResponse)
async def complete_quiz(quiz_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(QuizSession).where(QuizSession.id == quiz_id))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Quiz session not found")

    from datetime import datetime, timezone
    session.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(session)

    wrong = session.total_questions - session.correct_count
    accuracy = session.correct_count / session.total_questions * 100 if session.total_questions > 0 else 0

    return QuizCompleteResponse(
        quiz_id=session.id,
        mode=session.mode,
        total_questions=session.total_questions,
        correct_count=session.correct_count,
        wrong_count=wrong,
        accuracy=round(accuracy, 1),
        completed_at=session.completed_at,
    )

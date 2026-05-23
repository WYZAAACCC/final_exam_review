from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from app.database import get_db
from app.models import Question, UserAnswer, WrongAnswer
from app.schemas.question import QuestionOut, QuestionListOut, AnswerSubmit, AnswerResult

router = APIRouter(prefix="/api/v1/questions", tags=["questions"])


def question_to_out(q: Question) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        subject=q.subject,
        chapter=q.chapter,
        knowledge_point=q.knowledge_point,
        question_type=q.question_type,
        question_text=q.question_text,
        option_a=q.option_a or "",
        option_b=q.option_b or "",
        option_c=q.option_c or "",
        option_d=q.option_d or "",
        correct_answer=q.correct_answer or "",
        explanation=q.explanation or "",
        exam_year=q.exam_year or "",
        error_rate=q.error_rate,
        source_file=q.source_file or "",
        image_paths=q.image_paths or "",
        has_images=q.has_images or 0,
    )


@router.get("", response_model=QuestionListOut)
async def list_questions(
    subject: str | None = Query(None),
    chapter: str | None = Query(None),
    knowledge_point: str | None = Query(None),
    question_type: str | None = Query(None, alias="type"),
    source_file: str | None = Query(None, alias="source"),
    ids: str | None = Query(None, description="Comma-separated question IDs"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    random: bool = Query(False),
    wrong_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    conditions = []
    if subject:
        conditions.append(Question.subject == subject)
    if chapter:
        conditions.append(Question.chapter == chapter)
    if knowledge_point:
        conditions.append(Question.knowledge_point == knowledge_point)
    if question_type:
        conditions.append(Question.question_type == question_type)
    if source_file:
        conditions.append(Question.source_file == source_file)
    if ids:
        id_list = [int(x.strip()) for x in ids.split(",") if x.strip().isdigit()]
        if id_list:
            conditions.append(Question.id.in_(id_list))

    if wrong_only:
        wrong_subq = select(WrongAnswer.question_id)
        wrong_result = await db.execute(wrong_subq)
        wrong_ids = [r[0] for r in wrong_result.all()]
        if wrong_ids:
            conditions.append(Question.id.in_(wrong_ids))
        else:
            return QuestionListOut(total=0, page=page, page_size=page_size, items=[])

    query = select(Question)
    if conditions:
        query = query.where(and_(*conditions))

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Order
    if random:
        query = query.order_by(func.random())
    else:
        query = query.order_by(Question.id)

    # Paginate
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    questions = result.scalars().all()

    return QuestionListOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[question_to_out(q) for q in questions],
    )


@router.get("/{question_id}", response_model=QuestionOut)
async def get_question(question_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Question).where(Question.id == question_id))
    q = result.scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    return question_to_out(q)


@router.post("/{question_id}/answer", response_model=AnswerResult)
async def submit_answer(
    question_id: int,
    body: AnswerSubmit,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Question).where(Question.id == question_id))
    q = result.scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")

    is_correct = body.user_answer.strip().upper() == q.correct_answer.strip().upper()

    # Record user answer
    ua = UserAnswer(
        user_id=1,
        question_id=question_id,
        user_answer=body.user_answer,
        is_correct=1 if is_correct else 0,
    )
    db.add(ua)

    # Update wrong answers
    if not is_correct:
        wr_result = await db.execute(
            select(WrongAnswer).where(
                WrongAnswer.user_id == 1,
                WrongAnswer.question_id == question_id,
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr:
            wr.incorrect_count += 1
            wr.last_answer = body.user_answer
        else:
            wr = WrongAnswer(
                user_id=1,
                question_id=question_id,
                incorrect_count=1,
                last_answer=body.user_answer,
            )
            db.add(wr)
    else:
        # Remove from wrong answers if previously wrong
        wr_result = await db.execute(
            select(WrongAnswer).where(
                WrongAnswer.user_id == 1,
                WrongAnswer.question_id == question_id,
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr:
            await db.delete(wr)

    await db.commit()

    return AnswerResult(
        question_id=question_id,
        user_answer=body.user_answer,
        correct_answer=q.correct_answer,
        is_correct=is_correct,
        explanation=q.explanation or "",
    )

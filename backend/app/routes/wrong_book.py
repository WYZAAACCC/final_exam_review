from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import Question, WrongAnswer
from app.schemas.question import QuestionOut
from app.routes.questions import question_to_out

router = APIRouter(prefix="/api/v1/wrong-book", tags=["wrong-book"])


@router.get("")
async def list_wrong_questions(
    subject: str | None = Query(None),
    question_type: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(Question, WrongAnswer.incorrect_count, WrongAnswer.last_answer)
        .join(WrongAnswer, WrongAnswer.question_id == Question.id)
        .where(WrongAnswer.user_id == 1)
        .order_by(WrongAnswer.incorrect_count.desc())
    )
    if subject:
        query = query.where(Question.subject == subject)
    if question_type:
        if question_type == "选择题":
            from sqlalchemy import or_
            query = query.where(
                or_(Question.question_type == "single",
                    Question.question_type == "multi",
                    Question.question_type == "选择题")
            )
        elif question_type == "判断题":
            query = query.where(Question.question_type.in_(["judge", "判断题"]))
        elif question_type == "大题":
            query = query.where(Question.question_type.in_(["简答题", "计算题", "名词解释"]))
        else:
            query = query.where(Question.question_type == question_type)

    result = await db.execute(query)
    rows = result.all()
    enriched = []
    for q, inc_count, last_ans in rows:
        enriched.append({
            "id": q.id,
            "question_id": q.id,
            "question_text": q.question_text,
            "question_type": q.question_type,
            "correct_answer": q.correct_answer,
            "explanation": q.explanation or "",
            "subject": q.subject,
            "chapter": q.chapter,
            "last_answer": last_ans or "",
            "incorrect_count": inc_count or 0,
            "image_paths": q.image_paths or "",
            "has_images": q.has_images or 0,
            "option_a": q.option_a or "",
            "option_b": q.option_b or "",
            "option_c": q.option_c or "",
            "option_d": q.option_d or "",
        })

    return {"items": enriched, "total": len(enriched)}


@router.post("/{question_id}/clear", response_model=dict)
async def clear_wrong_question(question_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WrongAnswer).where(
            WrongAnswer.user_id == 1,
            WrongAnswer.question_id == question_id,
        )
    )
    wr = result.scalar_one_or_none()
    if wr:
        await db.delete(wr)
        await db.commit()
        return {"status": "cleared", "question_id": question_id}
    return {"status": "not_found", "question_id": question_id}

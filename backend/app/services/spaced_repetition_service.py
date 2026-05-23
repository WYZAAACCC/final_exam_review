"""SM-2 spaced repetition algorithm implementation."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SpacedRepetition, Question

logger = logging.getLogger(__name__)


class SM2:
    """SM-2 algorithm implementation.

    Quality scale: 0-5 where:
      0 = complete blackout
      1 = incorrect; but upon seeing answer, remembered
      2 = incorrect; answer seemed easy to recall
      3 = correct with serious difficulty
      4 = correct after hesitation
      5 = perfect response
    """

    MIN_EASE_FACTOR = 1.3

    @staticmethod
    def compute(quality: int, ease_factor: float, interval_days: int,
                repetitions: int) -> tuple[float, int, int]:
        if quality >= 3:
            if repetitions == 0:
                interval = 1
            elif repetitions == 1:
                interval = 6
            else:
                interval = round(interval_days * ease_factor)
            repetitions += 1
        else:
            interval = 1
            repetitions = 0

        ease_factor = ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
        if ease_factor < SM2.MIN_EASE_FACTOR:
            ease_factor = SM2.MIN_EASE_FACTOR

        return ease_factor, interval, repetitions

    @staticmethod
    def quality_from_answer(is_correct: bool, response_time_ms: int = 0) -> int:
        """Map is_correct to SM-2 quality (0-5)."""
        if not is_correct:
            return 1  # incorrect
        if response_time_ms < 3000:
            return 5  # perfect fast response
        elif response_time_ms < 8000:
            return 4  # correct with slight hesitation
        else:
            return 3  # correct with difficulty


class SpacedRepetitionService:
    """Manages spaced repetition scheduling for questions."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def process_answer(self, user_id: int, question_id: int,
                             is_correct: bool, response_time_ms: int = 0) -> SpacedRepetition:
        quality = SM2.quality_from_answer(is_correct, response_time_ms)

        # Find existing SR entry
        result = await self.db.execute(
            select(SpacedRepetition).where(
                and_(
                    SpacedRepetition.user_id == user_id,
                    SpacedRepetition.question_id == question_id,
                )
            )
        )
        sr = result.scalar_one_or_none()

        if sr is None:
            sr = SpacedRepetition(
                user_id=user_id,
                question_id=question_id,
                ease_factor=2.5,
                interval_days=0,
                repetitions=0,
            )
            self.db.add(sr)

        ef, interval, reps = SM2.compute(
            quality, sr.ease_factor, sr.interval_days, sr.repetitions
        )

        sr.ease_factor = ef
        sr.interval_days = interval
        sr.repetitions = reps
        sr.last_quality = quality
        sr.last_reviewed_at = datetime.now(timezone.utc)
        sr.next_review_at = datetime.now(timezone.utc) + timedelta(days=interval)

        return sr

    async def get_due_reviews(self, user_id: int, limit: int = 50) -> list[dict]:
        """Get questions due for review, ordered by priority."""
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(SpacedRepetition, Question)
            .join(Question, SpacedRepetition.question_id == Question.id)
            .where(
                and_(
                    SpacedRepetition.user_id == user_id,
                    SpacedRepetition.next_review_at <= now,
                )
            )
            .order_by(SpacedRepetition.next_review_at)
            .limit(limit)
        )
        rows = result.all()
        return [
            {
                "question_id": sr.question_id,
                "ease_factor": sr.ease_factor,
                "interval_days": sr.interval_days,
                "repetitions": sr.repetitions,
                "next_review_at": sr.next_review_at.isoformat() if sr.next_review_at else None,
                "last_quality": sr.last_quality,
                "question_text": q.question_text[:100],
                "question_type": q.question_type,
                "chapter": q.chapter,
                "knowledge_point": q.knowledge_point,
            }
            for sr, q in rows
        ]

    async def get_daily_recommendation(self, user_id: int, subject: str = "",
                                       limit: int = 20) -> dict:
        """Get daily recommended questions: mix of due, weak, and new."""
        due = await self.get_due_reviews(user_id, limit=limit)

        # Get weak points (low ease factor questions)
        result = await self.db.execute(
            select(SpacedRepetition, Question)
            .join(Question, SpacedRepetition.question_id == Question.id)
            .where(
                and_(
                    SpacedRepetition.user_id == user_id,
                    SpacedRepetition.ease_factor < 2.0,
                )
            )
            .order_by(SpacedRepetition.ease_factor)
            .limit(limit // 2)
        )
        weak_rows = result.all()
        weak = [
            {
                "question_id": sr.question_id,
                "ease_factor": sr.ease_factor,
                "question_text": q.question_text[:100],
                "chapter": q.chapter,
            }
            for sr, q in weak_rows
        ]

        # Get new/unexplored questions
        result = await self.db.execute(
            select(SpacedRepetition.question_id).where(
                SpacedRepetition.user_id == user_id
            )
        )
        seen_ids = set(r[0] for r in result.fetchall())

        new_query = select(Question)
        if subject:
            new_query = new_query.where(Question.subject == subject)
        if seen_ids:
            new_query = new_query.where(Question.id.notin_(seen_ids))
        new_query = new_query.limit(limit // 2)
        result = await self.db.execute(new_query)
        new_questions = result.scalars().all()
        new_items = [
            {
                "question_id": q.id,
                "question_text": q.question_text[:100],
                "question_type": q.question_type,
                "chapter": q.chapter,
            }
            for q in new_questions
        ]

        return {
            "due_count": len(due),
            "weak_count": len(weak),
            "new_count": len(new_items),
            "due_reviews": due[:limit // 3],
            "weak_points": weak[:limit // 3],
            "new_questions": new_items[:limit // 3],
        }

    async def get_stats(self, user_id: int) -> dict:
        """Get spaced repetition statistics."""
        result = await self.db.execute(
            select(
                func.count().label("total"),
                func.avg(SpacedRepetition.ease_factor).label("avg_ef"),
                func.sum(
                    func.case((SpacedRepetition.interval_days >= 21, 1), else_=0)
                ).label("mastered"),
            ).where(SpacedRepetition.user_id == user_id)
        )
        row = result.first()
        total = row.total if row else 0
        avg_ef = float(row.avg_ef) if row and row.avg_ef else 0.0
        mastered = row.mastered if row else 0

        result = await self.db.execute(
            select(func.count()).select_from(SpacedRepetition).where(
                and_(
                    SpacedRepetition.user_id == user_id,
                    SpacedRepetition.next_review_at <= datetime.now(timezone.utc),
                )
            )
        )
        due_now = result.scalar() or 0

        return {
            "total_reviewed": total,
            "mastered": mastered,
            "due_now": due_now,
            "average_ease_factor": round(avg_ef, 2),
            "mastery_rate": round(mastered / total * 100, 1) if total > 0 else 0,
        }

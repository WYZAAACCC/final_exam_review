"""Spaced repetition review routes."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.spaced_repetition_service import SpacedRepetitionService

router = APIRouter(prefix="/api/v1/review", tags=["review"])


@router.get("/due")
async def get_due_reviews(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """Get questions due for spaced repetition review."""
    service = SpacedRepetitionService(db)
    items = await service.get_due_reviews(user_id=1, limit=limit)
    return {"total": len(items), "items": items}


@router.get("/recommendations")
async def get_recommendations(
    subject: str = Query(""),
    limit: int = Query(20, ge=5, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get daily study recommendations: due reviews + weak points + new questions."""
    service = SpacedRepetitionService(db)
    return await service.get_daily_recommendation(user_id=1, subject=subject, limit=limit)


@router.get("/stats")
async def get_review_stats(db: AsyncSession = Depends(get_db)):
    """Get spaced repetition statistics."""
    service = SpacedRepetitionService(db)
    return await service.get_stats(user_id=1)

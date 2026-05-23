"""Match lecture key points to question DB entries by chapter/knowledge point."""
import json
import logging
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.models import LectureKeyPoint, Question

logger = logging.getLogger(__name__)


@dataclass
class LinkResult:
    key_point_id: int
    matched_question_ids: list[int]
    match_count: int


class VideoQuestionLinker:
    """Links video LectureKeyPoints to matching Questions in the database."""

    def __init__(self, db: Session):
        self.db = db

    def link_key_point(self, key_point: LectureKeyPoint) -> LinkResult:
        """Match a single key point to related questions. Returns matched IDs."""
        chapter = (key_point.related_chapter or "").strip()
        knowledge_point = (key_point.related_knowledge_point or "").strip()
        content = (key_point.content or "").strip()

        if not chapter and not knowledge_point and not content:
            return LinkResult(key_point_id=key_point.id, matched_question_ids=[], match_count=0)

        matched_ids = []

        # Strategy 1: Exact match on chapter + knowledge point
        if chapter and knowledge_point:
            result = self.db.execute(
                select(Question.id).where(
                    Question.chapter == chapter,
                    Question.knowledge_point == knowledge_point,
                )
            )
            matched_ids = [r[0] for r in result.fetchall()]

        # Strategy 2: If no matches, try chapter only
        if not matched_ids and chapter:
            result = self.db.execute(
                select(Question.id).where(Question.chapter == chapter)
            )
            matched_ids = [r[0] for r in result.fetchall()]

        # Strategy 3: If still no matches, try fuzzy match on knowledge_point
        if not matched_ids and knowledge_point:
            result = self.db.execute(
                select(Question.id).where(
                    Question.knowledge_point.like(f"%{knowledge_point}%")
                )
            )
            matched_ids = [r[0] for r in result.fetchall()]

        # Strategy 4: Try matching keywords from content against question_text
        if not matched_ids and content:
            keywords = self._extract_keywords(content)
            if keywords:
                conditions = [
                    Question.question_text.like(f"%{kw}%") for kw in keywords[:5]
                ]
                result = self.db.execute(
                    select(Question.id).where(or_(*conditions))
                )
                matched_ids = [r[0] for r in result.fetchall()]

        # Cap at 10 results to avoid overload
        matched_ids = matched_ids[:10]

        return LinkResult(
            key_point_id=key_point.id,
            matched_question_ids=matched_ids,
            match_count=len(matched_ids),
        )

    def link_all_for_video(self, video_analysis_id: int) -> list[LinkResult]:
        """Link all key points for a video to questions."""
        result = self.db.execute(
            select(LectureKeyPoint).where(
                LectureKeyPoint.video_analysis_id == video_analysis_id
            )
        )
        key_points = result.scalars().all()

        results = []
        for kp in key_points:
            link_result = self.link_key_point(kp)
            kp.related_question_ids = json.dumps(
                link_result.matched_question_ids, ensure_ascii=False
            )
            results.append(link_result)

        self.db.commit()
        logger.info(
            f"Linked {len(key_points)} key points for video {video_analysis_id}: "
            f"{sum(r.match_count for r in results)} total matches"
        )
        return results

    @staticmethod
    def _extract_keywords(text: str) -> list[str]:
        """Extract likely search keywords from text."""
        import re
        # Remove punctuation and split
        cleaned = re.sub(r"[，。！？、；：""''（）\s]+", " ", text)
        words = cleaned.split()
        # Filter very short words and common stop words
        stop_words = {"的", "了", "是", "在", "和", "也", "就", "都", "而", "及", "与",
                       "着", "或", "一个", "没有", "我们", "你们", "他们", "这个", "那个"}
        keywords = [w for w in words if len(w) >= 2 and w not in stop_words]
        return list(dict.fromkeys(keywords))  # dedup preserving order

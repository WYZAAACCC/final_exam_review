"""Match "图片 N" references in question text to extracted image files."""
import os
import re
import json
import logging
from pathlib import Path
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Question

logger = logging.getLogger(__name__)


class ImageMatcher:
    """Matches question text references like '图片 N' to image files on disk."""

    IMG_REF_PATTERN = re.compile(r"图片\s*(\d+)")

    def __init__(self, images_dir: str):
        self.images_dir = Path(images_dir)
        self._image_files: dict[int, list[str]] = {}
        self._index_images()

    def _index_images(self):
        """Index all image files by their image number."""
        if not self.images_dir.exists():
            logger.warning(f"Images directory not found: {self.images_dir}")
            return

        for f in sorted(self.images_dir.iterdir()):
            if not f.is_file():
                continue
            # Extract image number from filename like "_img177.png", "_img177_1.png"
            match = re.search(r"_img(\d+)", f.name)
            if match:
                num = int(match.group(1))
                rel_path = f.name
                if num not in self._image_files:
                    self._image_files[num] = []
                self._image_files[num].append(rel_path)

        logger.info(f"Indexed {len(self._image_files)} unique image IDs from {self.images_dir}")

    def find_images_for_question(self, question_text: str) -> list[str]:
        """Find image files referenced by this question text."""
        refs = self.IMG_REF_PATTERN.findall(question_text)
        if not refs:
            return []

        image_paths = []
        for ref in refs:
            num = int(ref)
            if num in self._image_files:
                for fname in self._image_files[num]:
                    if fname not in image_paths:
                        image_paths.append(fname)

        return image_paths

    def get_image_url(self, filename: str) -> str:
        """Get serving URL for an image file."""
        return f"/api/v1/images/questions/{filename}"

    async def match_question(self, question: Question) -> tuple[int, list[str]]:
        """Match images to a single question. Returns (has_images, [paths])."""
        text = (question.question_text or "") + " "
        text += " ".join(filter(None, [
            question.option_a, question.option_b,
            question.option_c, question.option_d,
        ]))

        image_paths = self.find_images_for_question(text)
        has_images = 1 if image_paths else 0

        return has_images, image_paths

    async def match_all(self, db: AsyncSession, batch_size: int = 500) -> dict:
        """Match images for all questions in the database."""
        result = await db.execute(select(func.count()).select_from(Question))
        total = result.scalar()
        logger.info(f"Processing {total} questions for image matching...")

        matched_count = 0
        total_matches = 0
        offset = 0

        while offset < total:
            result = await db.execute(
                select(Question).offset(offset).limit(batch_size)
            )
            questions = result.scalars().all()

            for q in questions:
                has_images, paths = await self.match_question(q)
                if has_images:
                    q.image_paths = json.dumps(paths, ensure_ascii=False)
                q.has_images = has_images
                if has_images:
                    matched_count += 1
                    total_matches += len(paths)

            await db.commit()
            offset += batch_size
            logger.info(f"  Processed {min(offset, total)}/{total}")

        logger.info(f"Matched {total_matches} images to {matched_count} questions")
        return {
            "total_questions": total,
            "questions_with_images": matched_count,
            "total_image_refs": total_matches,
        }

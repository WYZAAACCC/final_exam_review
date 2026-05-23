"""Match extracted images to questions using specific keyword matching."""
import asyncio
import sys
import os
import re
import json
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import async_session
from sqlalchemy import select, func
from app.models import Question

IMAGES_DIR = Path(__file__).resolve().parent.parent / "_local" / "工程材料_复习资料" / "images"

# Specific named images with clear topic associations
NAMED_IMAGES: dict[str, list[str]] = {
    "高碳马氏体": ["图1高碳马氏体_img0.png"],
    "低碳马氏体": ["图2低碳马氏体_img0.png"],
}

# Topic keywords for slide images (more specific than chapter names)
CHAPTER_IMAGES: dict[str, list[str]] = {}


def build_image_index():
    """Index images by their source chapter/topic."""
    if not IMAGES_DIR.exists():
        return

    image_files = sorted(IMAGES_DIR.iterdir())
    chapter_pattern = re.compile(r'第(\d+)章')

    for f in image_files:
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext not in ('.png', '.jpg', '.jpeg', '.gif'):
            continue

        name = f.name
        # Extract chapter from filename like "第2章 材料结构与变形_slide4_img0.png"
        ch_match = chapter_pattern.search(name)
        if ch_match:
            ch_num = ch_match.group(1)
            # Also try to extract topic from the filename
            topic_part = re.sub(r'_slide\d+.*|_img\d+.*', '', name)
            topic_part = topic_part.strip()
            if topic_part not in CHAPTER_IMAGES:
                CHAPTER_IMAGES[topic_part] = []
            CHAPTER_IMAGES[topic_part].append(name)

    print(f"Indexed {len(NAMED_IMAGES)} named images + {len(CHAPTER_IMAGES)} chapter-topic groups")


async def main():
    print("Image Matcher (Refined)")
    print("=" * 60)

    build_image_index()

    async with async_session() as db:
        result = await db.execute(select(func.count()).select_from(Question))
        total = result.scalar()
        print(f"Processing {total} questions...")

        matched_count = 0
        offset = 0
        batch_size = 500

        while offset < total:
            result = await db.execute(
                select(Question).offset(offset).limit(batch_size)
            )
            questions = result.scalars().all()

            for q in questions:
                matched = set()

                # 1. Match named images by topic keyword
                text_all = f"{q.question_text or ''} {q.knowledge_point or ''} {q.chapter or ''}"
                for topic, images in NAMED_IMAGES.items():
                    if topic in text_all:
                        matched.update(images)

                # 2. Match chapter slide images to questions in that chapter
                for topic, images in CHAPTER_IMAGES.items():
                    if topic in q.chapter or topic in q.knowledge_point:
                        matched.update(images[:3])  # Cap per-chapter images

                # 3. Match source-file page images
                if q.source_file and "59页" in q.source_file and matched:
                    # Already have matched images from chapters/slides
                    pass

                if matched:
                    q.image_paths = json.dumps(sorted(matched)[:8], ensure_ascii=False)
                    q.has_images = 1
                    matched_count += 1
                else:
                    q.image_paths = ""
                    q.has_images = 0

            await db.commit()
            offset += batch_size
            print(f"  Processed {min(offset, total)}/{total}...")

    print(f"\nResults: {matched_count} questions matched")
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())

"""Import generated materials into the database."""
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from config.settings import settings
from app.models import StudyMaterial
from datetime import datetime

MATERIALS_DIR = r"D:\finalexam\output\materials"

MATERIALS = [
    {
        "file_path": os.path.join(MATERIALS_DIR, "工程材料学_零基础入门_复习笔记.md"),
        "level": "beginner",
        "type": "review",
        "title": "工程材料学 零基础入门 复习笔记",
    },
    {
        "file_path": os.path.join(MATERIALS_DIR, "工程材料学_核心复习_复习笔记.md"),
        "level": "intermediate",
        "type": "review",
        "title": "工程材料学 核心复习 复习笔记",
    },
    {
        "file_path": os.path.join(MATERIALS_DIR, "工程材料学_冲刺提升_复习笔记.md"),
        "level": "advanced",
        "type": "review",
        "title": "工程材料学 冲刺提升 复习笔记",
    },
]

def main():
    engine = create_engine(
        settings.database_url.replace("sqlite+aiosqlite:///", "sqlite:///"),
        connect_args={"check_same_thread": False},
    )
    db = Session(engine)

    for m in MATERIALS:
        if not os.path.exists(m["file_path"]):
            print(f"SKIP: {m['file_path']} not found")
            continue

        with open(m["file_path"], "r", encoding="utf-8") as f:
            content = f.read()

        file_size = len(content)
        print(f"Processing: {m['title']} ({file_size:,} chars)")

        # Check if existing material with same title should be updated
        existing = db.query(StudyMaterial).filter(
            StudyMaterial.title == m["title"]
        ).first()

        if existing:
            print(f"  Updating existing material ID={existing.id}")
            existing.content_md = content
            existing.file_path_md = m["file_path"]
            existing.difficulty_level = m["level"]
            existing.chapters_covered = "第1章,第2章,第3章,第4章,第5章"
        else:
            print(f"  Creating new material")
            material = StudyMaterial(
                subject="工程材料学",
                material_type=m["type"],
                title=m["title"],
                content_md=content,
                file_path_md=m["file_path"],
                chapters_covered="第1章,第2章,第3章,第4章,第5章",
                difficulty_level=m["level"],
                question_count=0,
            )
            db.add(material)

    db.commit()
    db.close()
    print("\nDone! Materials imported successfully.")


if __name__ == "__main__":
    main()

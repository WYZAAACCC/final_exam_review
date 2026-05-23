"""Add difficulty_level column to study_materials table."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "quiz.db"


def migrate():
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(study_materials)")
    columns = [row[1] for row in cursor.fetchall()]

    if "difficulty_level" not in columns:
        print("Adding difficulty_level column...")
        cursor.execute(
            "ALTER TABLE study_materials ADD COLUMN difficulty_level VARCHAR(20) DEFAULT 'intermediate'"
        )
        conn.commit()
        print("Done.")
    else:
        print("Column difficulty_level already exists.")

    conn.close()


if __name__ == "__main__":
    migrate()

"""Add related_question_ids column to lecture_key_points table."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "quiz.db"


def migrate():
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(lecture_key_points)")
    columns = [row[1] for row in cursor.fetchall()]

    if "related_question_ids" not in columns:
        print("Adding related_question_ids column...")
        cursor.execute(
            "ALTER TABLE lecture_key_points ADD COLUMN related_question_ids TEXT DEFAULT ''"
        )
        conn.commit()
        print("Done.")
    else:
        print("Column related_question_ids already exists.")

    conn.close()


if __name__ == "__main__":
    migrate()

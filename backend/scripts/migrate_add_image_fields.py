"""Add image_paths and has_images columns to questions table."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "quiz.db"


def migrate():
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(questions)")
    columns = [row[1] for row in cursor.fetchall()]

    for col, col_type in [("image_paths", "TEXT DEFAULT ''"), ("has_images", "INTEGER DEFAULT 0")]:
        if col not in columns:
            print(f"Adding {col} column...")
            cursor.execute(f"ALTER TABLE questions ADD COLUMN {col} {col_type}")
    conn.commit()
    print("Done.")
    conn.close()


if __name__ == "__main__":
    migrate()

"""Create spaced_repetition table."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "quiz.db"


def migrate():
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='spaced_repetition'")
    if cursor.fetchone():
        print("Table spaced_repetition already exists.")
    else:
        cursor.execute("""
            CREATE TABLE spaced_repetition (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id),
                question_id INTEGER NOT NULL REFERENCES questions(id),
                ease_factor REAL NOT NULL DEFAULT 2.5,
                interval_days INTEGER NOT NULL DEFAULT 0,
                repetitions INTEGER NOT NULL DEFAULT 0,
                next_review_at TIMESTAMP,
                last_quality INTEGER NOT NULL DEFAULT 0,
                last_reviewed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, question_id)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sr_uid ON spaced_repetition(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sr_next ON spaced_repetition(next_review_at)")
        conn.commit()
        print("Created spaced_repetition table.")

    conn.close()


if __name__ == "__main__":
    migrate()

"""Migration: add agent_traces table for agent observability."""
import sqlite3
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config.settings import settings


def migrate():
    db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Check if table exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_traces'")
    if cursor.fetchone():
        print("agent_traces table already exists, skipping.")
        conn.close()
        return

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agent_traces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trace_id VARCHAR(50) NOT NULL,
            span_id VARCHAR(50) NOT NULL,
            parent_id VARCHAR(50) DEFAULT '',
            name VARCHAR(200) NOT NULL,
            kind VARCHAR(20) DEFAULT 'agent_step',
            started_at VARCHAR(50) DEFAULT '',
            ended_at VARCHAR(50) DEFAULT '',
            duration_ms FLOAT DEFAULT 0,
            input_summary TEXT DEFAULT '',
            output_summary TEXT DEFAULT '',
            model VARCHAR(50) DEFAULT '',
            token_count INTEGER DEFAULT 0,
            status VARCHAR(10) DEFAULT 'ok',
            error TEXT DEFAULT '',
            metadata_json TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_at_trace ON agent_traces(trace_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_at_kind ON agent_traces(kind)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_at_created ON agent_traces(created_at)")

    conn.commit()
    conn.close()
    print("agent_traces table created successfully.")


if __name__ == "__main__":
    migrate()

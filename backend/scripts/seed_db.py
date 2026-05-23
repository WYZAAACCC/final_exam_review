"""Seed the new database with default data and migrate from chuhui.db."""
import os
import sys
import hashlib
import asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.database import Base, engine as async_engine, init_db
from app.models import User, Subject, Chapter, KnowledgePoint, Question


def hash_password(password: str) -> str:
    salted = f"exam-review-salt-{password}-final-exam"
    return hashlib.sha256(salted.encode()).hexdigest()


async def init_tables():
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def seed_default_user(session: Session):
    """Create default admin user."""
    if session.query(User).filter(User.username == "admin").first():
        print("[INFO] Default user already exists")
        return

    user = User(
        username="admin",
        password_hash=hash_password("admin123"),
        display_name="管理员",
    )
    session.add(user)
    session.commit()
    print("[OK] Created default user: admin / admin123")


def migrate_from_chuhui(session: Session):
    """Migrate subjects, chapters, knowledge_points, and questions from the old database."""
    old_db_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "..", "chuhui-backend", "chuhui.db"
    )
    old_db_path = os.path.normpath(old_db_path)

    if not os.path.exists(old_db_path):
        print(f"[WARN] Old database not found at {old_db_path}")
        return

    old_engine = create_engine(f"sqlite:///{old_db_path}")

    # Check if data already migrated
    existing = session.query(Subject).count()
    if existing > 0:
        print(f"[INFO] {existing} subjects already exist, skipping migration")
        return

    with old_engine.connect() as conn:
        # Migrate subjects
        result = conn.execute(text("SELECT id, code, name FROM subjects"))
        old_subjects = result.fetchall()
        subject_id_map = {}

        for old_s in old_subjects:
            new_s = Subject(
                code=old_s[1],
                name=old_s[2],
                description="",
                icon="",
            )
            session.add(new_s)
            session.flush()
            subject_id_map[old_s[0]] = new_s.id
            print(f"[OK] Subject: {old_s[2]} ({old_s[1]})")

        # Migrate chapters
        result = conn.execute(text("SELECT id, subject_id, name, sort_order FROM chapters"))
        old_chapters = result.fetchall()
        chapter_id_map = {}

        for old_c in old_chapters:
            new_c = Chapter(
                subject_id=subject_id_map.get(old_c[1], 1),
                name=old_c[2],
                sort_order=old_c[3],
            )
            session.add(new_c)
            session.flush()
            chapter_id_map[old_c[0]] = new_c.id

        print(f"[OK] Migrated {len(old_chapters)} chapters")

        # Migrate knowledge points
        result = conn.execute(text("SELECT id, chapter_id, name, sort_order FROM knowledge_points"))
        old_kps = result.fetchall()
        kp_id_map = {}

        for old_kp in old_kps:
            new_kp = KnowledgePoint(
                chapter_id=chapter_id_map.get(old_kp[1], 1),
                name=old_kp[2],
                sort_order=old_kp[3],
            )
            session.add(new_kp)
            session.flush()
            kp_id_map[old_kp[0]] = new_kp.id

        print(f"[OK] Migrated {len(old_kps)} knowledge points")

        # Migrate questions
        result = conn.execute(text(
            "SELECT subject, chapter, knowledge_point, question_type, "
            "question_text, option_a, option_b, option_c, option_d, "
            "correct_answer, explanation, exam_year, source_file "
            "FROM questions"
        ))
        questions = result.fetchall()
        imported = 0

        for q in questions:
            try:
                new_q = Question(
                    subject=q[0] or "",
                    chapter=q[1] or "",
                    knowledge_point=q[2] or "",
                    question_type=q[3] or "",
                    question_text=q[4] or "",
                    option_a=q[5] or "",
                    option_b=q[6] or "",
                    option_c=q[7] or "",
                    option_d=q[8] or "",
                    correct_answer=q[9] or "",
                    explanation=q[10] or "",
                    exam_year=q[11] or "",
                    source_file=q[12] or "",
                )
                session.add(new_q)
                imported += 1

                if imported % 200 == 0:
                    session.flush()
            except Exception as e:
                print(f"[WARN] Skipped question: {e}")
                continue

        session.commit()
        print(f"[OK] Migrated {imported} questions")

    old_engine.dispose()
    print("[OK] Migration complete!")


def main():
    print("=" * 50)
    print("  Database Seeding Script")
    print("=" * 50)

    # Create tables
    asyncio.run(init_tables())

    # Use sync engine for seeding
    sync_url = async_engine.url.set(drivername="sqlite+pysqlite")
    sync_engine = create_engine(sync_url, connect_args={"check_same_thread": False})

    with Session(sync_engine) as session:
        seed_default_user(session)
        migrate_from_chuhui(session)

    print("[OK] All done!")


if __name__ == "__main__":
    main()

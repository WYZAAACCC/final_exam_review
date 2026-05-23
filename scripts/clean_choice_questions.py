"""Clean multiple-choice questions: extract options from question_text,
remove embedded answer markers, and populate option_a/b/c/d fields."""
import sys
import re
import json
import io
from pathlib import Path

# Fix Windows encoding issues
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from config.settings import settings
from app.models import Question


def parse_options_from_text(question_text: str) -> tuple[str, str, str, str, str, str]:
    """Parse question text to extract cleaned question and options.

    Returns: (cleaned_question, option_a, option_b, option_c, option_d, extracted_answer)
    """
    text = question_text.strip()
    extracted_answer = ""

    # Pattern 1: "...( D )\nA.xxx B.yyy C.zzz D.www"
    # Pattern 2: "...( B )\nA.xxx    B.yyy    C.zzz    D.www"
    # Pattern 3: "....( B )。  P100 \n A.xxx..."
    # Pattern 4: "....（ B ）\nA.xxx..."

    # Step 1: Extract options from the text first
    option_a = option_b = option_c = option_d = ""

    opt_patterns = [
        # Pattern: "A.xxx B.yyy C.zzz D.www" with spaces or newlines as separators
        r'[AＡ]\s*[.．、]\s*(.+?)\s+[BＢ]\s*[.．、]\s*(.+?)\s+[CＣ]\s*[.．、]\s*(.+?)\s+[DＤ]\s*[.．、]\s*(.+?)$',
        # Looser: Options separated by at least 2 spaces
        r'[AＡ]\s*[.．、]\s*(.+?)\s{2,}[BＢ]\s*[.．、]\s*(.+?)\s{2,}[CＣ]\s*[.．、]\s*(.+?)\s{2,}[DＤ]\s*[.．、]\s*(.+?)$',
    ]

    for pattern in opt_patterns:
        m = re.search(pattern, text, re.DOTALL)
        if m:
            option_a = m.group(1).strip()
            option_b = m.group(2).strip()
            option_c = m.group(3).strip()
            option_d = m.group(4).strip()
            # Remove the options portion from question text
            text = text[:m.start()].strip()
            break

    # If no options found, try line-by-line parsing
    if not option_a:
        lines = text.split('\n')
        opt_lines = []
        question_lines = []
        in_options = False

        for line in lines:
            stripped = line.strip()
            if re.match(r'^[A-D]\s*[.．、)]', stripped):
                in_options = True
                opt_lines.append(stripped)
            elif in_options and re.match(r'^[A-D]\s*[.．、)]', stripped):
                opt_lines.append(stripped)
            elif in_options:
                question_lines.append(line)
            else:
                question_lines.append(line)

        if len(opt_lines) >= 4:
            for ol in opt_lines:
                m = re.match(r'([A-D])\s*[.．、)]\s*(.+)', ol)
                if m:
                    letter = m.group(1)
                    content = m.group(2).strip()
                    if letter == 'A': option_a = content
                    elif letter == 'B': option_b = content
                    elif letter == 'C': option_c = content
                    elif letter == 'D': option_d = content

            text = '\n'.join(question_lines).strip()

    # Step 2: Remove answer marker from question text
    # Match patterns like (D), （D）, ( D ), （ D ）, (D）。, etc.
    # The marker could be anywhere in the remaining text
    answer_match = re.search(r'[（(]\s*([A-D])\s*[）)]\s*[。.]?', text)
    if answer_match and not extracted_answer:
        extracted_answer = answer_match.group(1)
    # Remove all answer markers from the text
    text = re.sub(r'[（(]\s*[A-D]\s*[）)]\s*[。.]?', '', text)

    # Step 3: Clean up
    text = re.sub(r'\s*[。.，,]\s*$', '', text)  # trailing punctuation
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'\s{2,}', ' ', text)  # collapse multiple spaces
    text = text.strip()

    return text, option_a, option_b, option_c, option_d, extracted_answer


def main():
    engine = create_engine(
        settings.database_url.replace("sqlite+aiosqlite:///", "sqlite:///"),
        connect_args={"check_same_thread": False},
    )
    db = Session(engine)

    # Find all multiple choice questions where options are empty
    questions = db.query(Question).filter(
        Question.question_type.in_(['选择题', 'single', 'multi', '单选题', '多选题']),
    ).all()

    print(f"Found {len(questions)} choice questions")

    debug_printed = 0
    extracted_answer = 0
    all_to_update = []

    for q in questions:
        # Skip if options are already populated
        if q.option_a and q.option_b and q.option_c and q.option_d:
            continue

        q_text = q.question_text or ""

        # Skip questions that don't have A/B/C/D patterns (likely not real multiple choice)
        if not re.search(r'[A-D]\s*[.．、]\s*\S', q_text):
            continue

        new_text, opt_a, opt_b, opt_c, opt_d, ext_ans = parse_options_from_text(q_text)

        # Only update if we actually extracted options
        if opt_a or opt_b or opt_c or opt_d:
            correct_answer = q.correct_answer
            if ext_ans and not correct_answer:
                correct_answer = ext_ans
                extracted_answer += 1

            all_to_update.append({
                "id": q.id,
                "question_text": new_text,
                "option_a": opt_a or "",
                "option_b": opt_b or "",
                "option_c": opt_c or "",
                "option_d": opt_d or "",
                "correct_answer": correct_answer,
            })

            if debug_printed < 5:
                print(f"\n--- ID={q.id} ---")
                print(f"Cleaned Q: {new_text[:200]}")
                print(f"Opts: A=[{opt_a}] B=[{opt_b}] C=[{opt_c}] D=[{opt_d}]")
                debug_printed += 1
        else:
            # Could not parse
            if debug_printed < 10:
                print(f"\n--- SKIP ID={q.id} (no options parsed) ---")
                print(f"Text: {q_text[:200]}")
                debug_printed += 1

    print(f"\nParsed {len(all_to_update)} questions to update")

    if not all_to_update:
        print("No questions to update. Exiting.")
        db.close()
        return

    # Drop the UNIQUE constraint using raw sqlite3 (bypass SQLAlchemy)
    import sqlite3 as lite
    db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
    raw_conn = lite.connect(db_path)
    try:
        raw_conn.execute("DROP INDEX IF EXISTS uq_question_dedup")
        raw_conn.commit()
        print("Dropped UNIQUE constraint uq_question_dedup")
    except Exception as e:
        print(f"Warning dropping constraint: {e}")
    finally:
        raw_conn.close()

    from sqlalchemy import text as sa_text

    print(f"\nUpdating database ({len(all_to_update)} records)...")
    update_count = 0
    errors = 0

    with engine.connect() as conn:
        for q in all_to_update:
            try:
                conn.execute(
                    sa_text("""UPDATE questions
                            SET question_text = :qt, option_a = :oa, option_b = :ob,
                                option_c = :oc, option_d = :od,
                                correct_answer = CASE WHEN correct_answer IS NULL OR correct_answer = '' THEN :ca ELSE correct_answer END,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE id = :id"""),
                    {
                        "qt": q["question_text"],
                        "oa": q["option_a"],
                        "ob": q["option_b"],
                        "oc": q["option_c"],
                        "od": q["option_d"],
                        "ca": q["correct_answer"],
                        "id": q["id"],
                    }
                )
                update_count += 1
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  Warning ID={q['id']}: {e}")
        conn.commit()

    # Re-create the constraint
    raw_conn = lite.connect(db_path)
    try:
        raw_conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS uq_question_dedup
                           ON questions(subject, chapter, knowledge_point, question_type, question_text)""")
        raw_conn.commit()
        print("Re-created UNIQUE constraint")
    except Exception as e:
        print(f"Warning re-creating constraint: {e}")
    finally:
        raw_conn.close()

    print(f"\n{'='*60}")
    print(f"Results:")
    print(f"  Updated: {update_count} questions")
    print(f"  Extracted missing answers: {extracted_answer}")

    # Verify with a few examples
    print(f"\n{'='*60}")
    print("Verification - sample cleaned questions:")
    samples = db.execute(
        text("SELECT id, question_text, option_a, option_b, option_c, option_d, correct_answer FROM questions WHERE question_type IN ('选择题', 'single', 'multi') AND option_a != '' LIMIT 5")
    ).fetchall()

    for q in samples:
        print(f"ID={q[0]}: {q[1][:100]}")
        print(f"  A=[{q[2][:60] if q[2] else ''}] B=[{q[3][:60] if q[3] else ''}] C=[{q[4][:60] if q[4] else ''}] D=[{q[5][:60] if q[5] else ''}]")
        print(f"  ANS=[{q[6]}]")

    db.close()


if __name__ == "__main__":
    main()

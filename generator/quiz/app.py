import json
import os
import sqlite3
import random
from flask import Flask, render_template, request, jsonify, redirect, url_for

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False
app.jinja_env.filters['basename'] = lambda path: os.path.basename(path) if path else ''

DB_PATH = None
IMAGES_DIR = None

def init_db(db_path):
    global DB_PATH
    DB_PATH = db_path
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL,
        content TEXT NOT NULL,
        options TEXT,
        answer TEXT,
        explanation TEXT,
        has_image INTEGER DEFAULT 0,
        image_path TEXT,
        source_file TEXT,
        chapter TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS practice_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER,
        user_answer TEXT,
        is_correct INTEGER,
        practice_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (question_id) REFERENCES questions(id)
    )''')
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def load_questions_from_json(json_path, db_path):
    init_db(db_path)
    conn = get_db()
    c = conn.cursor()

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for q in data.get("questions", []):
        options_json = json.dumps(q.get("options", []), ensure_ascii=False)
        c.execute(
            "INSERT INTO questions (type, content, options, answer, explanation, has_image, image_path, source_file, chapter) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                q.get("type", ""),
                q.get("content", ""),
                options_json,
                q.get("answer", ""),
                q.get("explanation", ""),
                1 if q.get("has_image") else 0,
                q.get("image_path", ""),
                q.get("source_file", ""),
                q.get("chapter", "")
            )
        )

    conn.commit()
    conn.close()

@app.route('/')
def index():
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT type, COUNT(*) as count FROM questions GROUP BY type")
    type_counts = {row["type"]: row["count"] for row in c.fetchall()}

    c.execute("SELECT COUNT(*) as total FROM questions")
    total = c.fetchone()["total"]

    c.execute("SELECT COUNT(*) as practiced FROM practice_records")
    practiced = c.fetchone()["practiced"]

    c.execute("""
        SELECT COUNT(DISTINCT question_id) as unique_practiced
        FROM practice_records
        WHERE is_correct = 1
    """)
    correct_count = c.fetchone()["unique_practiced"]

    conn.close()

    return render_template('index.html',
        type_counts=type_counts,
        total=total,
        practiced=practiced,
        correct_count=correct_count
    )

@app.route('/quiz')
def quiz():
    q_type = request.args.get('type', 'all')
    count = int(request.args.get('count', 10))
    mode = request.args.get('mode', 'practice')

    conn = get_db()
    c = conn.cursor()

    if q_type == 'all':
        c.execute("SELECT * FROM questions ORDER BY RANDOM() LIMIT ?", (count,))
    else:
        c.execute("SELECT * FROM questions WHERE type = ? ORDER BY RANDOM() LIMIT ?", (q_type, count))

    questions = [dict(row) for row in c.fetchall()]
    conn.close()

    for q in questions:
        try:
            q["options"] = json.loads(q["options"]) if q["options"] else []
        except json.JSONDecodeError:
            q["options"] = []

    return render_template('quiz.html',
        questions=questions,
        q_type=q_type,
        mode=mode
    )

@app.route('/exam')
def exam():
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT * FROM questions WHERE type = '选择题' ORDER BY RANDOM() LIMIT 10")
    choice_qs = [dict(row) for row in c.fetchall()]

    c.execute("SELECT * FROM questions WHERE type = '填空题' ORDER BY RANDOM() LIMIT 5")
    fill_qs = [dict(row) for row in c.fetchall()]

    c.execute("SELECT * FROM questions WHERE type IN ('简答题', '计算题', '大题') ORDER BY RANDOM() LIMIT 3")
    essay_qs = [dict(row) for row in c.fetchall()]

    conn.close()

    for q in choice_qs + fill_qs + essay_qs:
        try:
            q["options"] = json.loads(q["options"]) if q["options"] else []
        except json.JSONDecodeError:
            q["options"] = []

    return render_template('quiz.html',
        questions=choice_qs + fill_qs + essay_qs,
        q_type='exam',
        mode='exam'
    )

@app.route('/submit', methods=['POST'])
def submit():
    data = request.get_json()
    answers = data.get('answers', [])

    conn = get_db()
    c = conn.cursor()

    results = []
    correct_count = 0
    total_count = len(answers)

    for ans in answers:
        q_id = ans.get('question_id')
        user_answer = ans.get('answer', '')

        c.execute("SELECT * FROM questions WHERE id = ?", (q_id,))
        q = dict(c.fetchone())

        is_correct = 0
        if q.get("type") == "选择题":
            correct = q.get("answer", "").strip().upper()
            user = user_answer.strip().upper()
            if correct and user and correct[0] == user[0]:
                is_correct = 1
        elif q.get("type") == "填空题":
            correct = q.get("answer", "").strip()
            user = user_answer.strip()
            if correct and user and correct in user:
                is_correct = 1

        if is_correct:
            correct_count += 1

        c.execute(
            "INSERT INTO practice_records (question_id, user_answer, is_correct) VALUES (?, ?, ?)",
            (q_id, user_answer, is_correct)
        )

        results.append({
            "question_id": q_id,
            "content": q.get("content", ""),
            "type": q.get("type", ""),
            "user_answer": user_answer,
            "correct_answer": q.get("answer", ""),
            "explanation": q.get("explanation", ""),
            "is_correct": is_correct
        })

    conn.commit()
    conn.close()

    return jsonify({
        "results": results,
        "correct_count": correct_count,
        "total_count": total_count,
        "score": round(correct_count / total_count * 100, 1) if total_count > 0 else 0
    })

@app.route('/stats')
def stats():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        SELECT q.type,
               COUNT(pr.id) as practiced,
               SUM(pr.is_correct) as correct
        FROM questions q
        LEFT JOIN practice_records pr ON q.id = pr.question_id
        GROUP BY q.type
    """)
    type_stats = [dict(row) for row in c.fetchall()]

    c.execute("""
        SELECT q.chapter,
               COUNT(pr.id) as practiced,
               SUM(pr.is_correct) as correct
        FROM questions q
        LEFT JOIN practice_records pr ON q.id = pr.question_id
        WHERE q.chapter IS NOT NULL AND q.chapter != ''
        GROUP BY q.chapter
    """)
    chapter_stats = [dict(row) for row in c.fetchall()]

    conn.close()

    return render_template('stats.html',
        type_stats=type_stats,
        chapter_stats=chapter_stats
    )

def run_quiz_server(db_path, host='0.0.0.0', port=5000):
    global IMAGES_DIR
    init_db(db_path)
    output_dir = os.path.dirname(db_path)
    images_dir = os.path.join(output_dir, "images")
    if os.path.exists(images_dir):
        IMAGES_DIR = images_dir
        app.static_folder = images_dir
    app.run(host=host, port=port, debug=False)

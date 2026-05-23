"""Regex-based extraction of engineering materials questions.
Extracts fill-in-the-blank, multiple choice, and short answer questions
from the well-structured question bank text, capturing patterns the LLM missed.
"""
import os, sys, re, json, hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import engine as async_engine
from app.models import Subject, Chapter, KnowledgePoint, Question
from config.settings import settings

TEST_DIR = r"D:\finalexam\测试"
EXTRACTED_DIR = os.path.join(TEST_DIR, "_extracted")

CHAPTER_MAP = {
    "第1章 工程材料力学性能": [
        "硬度与硬度试验", "强度与塑性", "冲击韧性", "疲劳强度",
        "布氏硬度与洛氏硬度", "力学性能指标", "拉伸试验",
    ],
    "第2章 材料结构与变形": [
        "晶体结构基础", "实际金属的晶体缺陷", "合金的相结构",
        "二元相图", "金属的塑性变形", "回复与再结晶",
        "冷加工与热加工", "结晶与过冷度", "固溶体与金属间化合物",
    ],
    "第3章 铁碳相图与热处理": [
        "Fe-Fe3C相图", "铁碳合金基本相与组织", "钢的加热转变",
        "钢的冷却转变", "C曲线与等温转变", "退火与正火",
        "淬火与回火", "马氏体转变", "钢的淬透性",
        "表面淬火", "化学热处理", "热处理工艺应用",
    ],
    "第4章 常用工程材料": [
        "碳钢分类与牌号", "合金钢", "不锈钢", "工具钢",
        "轴承钢与弹簧钢", "铸铁", "有色金属及其合金",
        "铝合金", "铜合金", "钛合金", "高分子材料",
        "塑料与橡胶", "陶瓷材料", "复合材料",
    ],
    "第5章 工程材料选择": [
        "选材原则与方法", "零件的失效分析", "典型零件选材",
        "齿轮选材", "轴类零件选材", "加工工艺路线设计",
    ],
}

# Chapter keyword mapping for auto-classification
CHAPTER_KEYWORDS = {
    "第1章 工程材料力学性能": ["力学性能", "硬度", "强度", "塑性", "韧性", "疲劳", "刚度", "弹性", "拉伸", "布氏", "洛氏", "HBW", "冲击", "抗拉"],
    "第2章 材料结构与变形": ["晶体", "晶格", "位错", "变形", "结晶", "相图", "固溶体", "晶粒", "过冷", "晶界", "亚晶界", "间隙", "空位", "点缺陷", "线缺陷", "面缺陷", "形核", "长大", "致密度"],
    "第3章 铁碳相图与热处理": ["铁碳", "Fe-Fe3C", "Fe3C", "相图", "C曲线", "热处理", "退火", "淬火", "回火", "马氏体", "奥氏体", "铁素体", "渗碳体", "珠光体", "莱氏体", "贝氏体", "索氏体", "屈氏体", "共析", "共晶", "调质", "正火", "淬透", "淬硬", "回火脆性", "残余奥氏体", "过冷奥氏体", "Ac1", "Ac3", "Acm"],
    "第4章 常用工程材料": ["钢牌号", "碳钢", "合金钢", "不锈钢", "工具钢", "轴承钢", "弹簧钢", "铸铁", "有色", "铝合", "铜合", "钛合", "高分子", "塑料", "橡胶", "陶瓷", "复合材", "黄铜", "灰口", "球墨", "可锻", "HT", "QT", "KT", "GCr", "Cr12", "W18", "W6", "T8", "T10", "T12", "20Cr", "40Cr", "60Si", "1Cr", "3Cr", "4Cr"],
    "第5章 工程材料选择": ["选材", "失效", "齿轮", "轴类", "工艺路线", "零件", "加工工艺"],
}

# Additional chapter keywords for manufacturing sections
CHAPTER_KEYWORDS["第4章 常用工程材料"].extend([
    "铸造", "铸件", "砂型", "流动性", "充型", "缩孔", "缩松", "浇注",
    "锻造", "锻件", "自由锻", "模锻", "胎模", "冲压", "拉深", "弯曲",
    "焊接", "焊条", "电弧焊", "埋弧", "氩弧焊", "气焊", "钎焊", "点焊",
    "缝焊", "电渣焊", "热影响区", "碳当量", "熔合",
])
CHAPTER_KEYWORDS["第5章 工程材料选择"].extend([
    "选材", "失效", "齿轮", "轴类", "工艺路线", "零件", "加工工艺",
    "毛坯", "铸造方法", "锻造方法", "焊接方法", "结构工艺",
])


def classify_chapter(text: str) -> str:
    """Classify text into a chapter based on keyword matching."""
    scores = {}
    for ch, keywords in CHAPTER_KEYWORDS.items():
        score = 0
        for kw in keywords:
            if kw in text:
                score += 1
        scores[ch] = score
    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best
    return "第1章 工程材料力学性能"


def classify_knowledge_point(text: str, chapter: str) -> str:
    """Classify text into a knowledge point within a chapter."""
    kp_list = CHAPTER_MAP.get(chapter, [])
    if not kp_list:
        return "基础知识"

    scores = {}
    for kp in kp_list:
        score = 0
        # Simple substring matching
        short_kp = kp.replace("与", "").replace("和", "").replace("及", "")
        for ch in [short_kp[i:i+2] for i in range(len(short_kp)-1)]:
            if ch in text:
                score += 1
        if kp[:2] in text or kp[-2:] in text:
            score += 2
        scores[kp] = score

    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best
    return kp_list[0]


def clean_text(text: str) -> str:
    """Clean extracted text."""
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_fill_in_blank(text: str) -> list[dict]:
    """Extract fill-in-the-blank questions.
    Pattern: number、question text with blanks (underlined answers)
    """
    questions = []

    # Find all fill-in-the-blank sections
    sections = re.split(r'[一二三四五六七八九十]+[、.]\s*填[空空]', text)

    for section in sections[1:]:  # skip preamble
        # Extract numbered items
        # Pattern: number followed by 、or . then question text
        items = re.findall(
            r'(\d+)[、.,]\s*(.+?)(?=\d+[、.,]\s*|$)',
            section, re.DOTALL
        )
        for num, body in items:
            body = clean_text(body)
            if len(body) < 3:
                continue

            # Try to extract answer from blanks
            # Pattern 1: "   answer  " (spaces around answer)
            # Pattern 2: ___answer___ (underscores)
            # Pattern 3: __answer__
            answer_parts = re.findall(r'(?:_{2,}|\s{4,})([^_\s]{1,30}?)(?:_{2,}|\s{4,})', body)
            # Also try: text followed by answer in Chinese context
            answer_parts2 = re.findall(r'(?:是|为|称|称为|叫做|指|即)\s*_{0,3}(\S{1,20}?)_{0,3}\s*[。,，]', body)

            all_answers = answer_parts + answer_parts2
            answer = "、".join(a.strip() for a in all_answers if len(a.strip()) > 1) if all_answers else ""

            # Clean question text: replace blank areas with ___
            qtext = re.sub(r'_{2,}', '___', body)
            qtext = re.sub(r'\s{4,}', '___', qtext)

            # Truncate overly long bodies - probably not proper questions
            if len(qtext) > 300:
                # Try to cut at first sentence
                qtext = qtext[:300] + "..."

            questions.append({
                "question_type": "填空题",
                "question_text": qtext,
                "correct_answer": answer,
                "explanation": "",
            })

    return questions


def extract_multiple_choice(text: str) -> list[dict]:
    """Extract multiple choice questions.
    Pattern: number、question text（ answer ）A. ... B. ... C. ... D. ...
    """
    questions = []

    # Find multiple choice sections
    sections = re.split(
        r'[一二三四五六七八九十]+[、.]\s*选[择择]题[（(]?[^）)]*[）)]?',
        text
    )

    for section in sections[1:]:
        # Split into individual questions by number prefix
        # Each question starts with a number followed by 、or .
        items = re.split(r'\n\s*(?=\d+[、.,])', section)

        for item in items:
            item = item.strip()
            if len(item) < 10:
                continue

            # Try to extract question number, text, answer, and options
            # Pattern: N、question text（ answer ）A. optA B. optB C. optC D. optD
            m = re.match(
                r'\d+[、.,]\s*(.+?)(?:（\s*([A-D])\s*）)',
                item, re.DOTALL
            )
            if not m:
                # Try without answer marker
                m = re.match(r'\d+[、.,]\s*(.+?)(?=A[.、．])', item, re.DOTALL)

            if not m:
                continue

            qtext = clean_text(m.group(1))
            answer = m.group(2).strip() if m.lastindex and m.lastindex >= 2 else ""

            # Extract options A-D
            options = {}
            for opt_letter in ['A', 'B', 'C', 'D']:
                opt_m = re.search(
                    rf'{opt_letter}[.、．]\s*(.+?)(?=\s*[A-D][.、．]|\s*$|$)',
                    item, re.DOTALL
                )
                if opt_m:
                    options[opt_letter] = clean_text(opt_m.group(1))[:200]

            # Build full question text with options
            full_text = qtext
            for ol in ['A', 'B', 'C', 'D']:
                if ol in options:
                    full_text += f"\n{ol}. {options[ol]}"

            if len(qtext) < 2:
                continue

            # Try to find answer from （X）pattern if not already found
            if not answer:
                ans_m = re.search(r'[（(]\s*([A-D])\s*[）)]', item)
                if ans_m:
                    answer = ans_m.group(1).strip()

            questions.append({
                "question_type": "选择题",
                "question_text": full_text.strip(),
                "correct_answer": answer,
                "explanation": "",
            })

    return questions


def extract_short_answer(text: str) -> list[dict]:
    """Extract short answer questions.
    Pattern: number、question text？answer text
    """
    questions = []

    # Find short answer / process analysis sections
    sections = re.split(
        r'[一二三四五六七八九十]+[、.]\s*(?:简答|问答|工艺分析|名词解释)',
        text
    )

    for si, section in enumerate(sections[1:]):
        # Find question-answer pairs
        # Pattern: N、question? (or 。) followed by answer text
        qa_pairs = re.findall(
            r'(\d+)[、.,]\s*(.+?[？?。.])\s*(.+?)(?=\d+[、.,]\s|$)',
            section, re.DOTALL
        )

        for num, qtext, answer in qa_pairs:
            qtext = clean_text(qtext)
            answer = clean_text(answer)

            if len(qtext) < 3:
                continue

            # Skip if text looks binary/garbled
            if sum(1 for c in qtext if '一' <= c <= '鿿') < 2:
                continue

            # Truncate overly long answers
            if len(answer) > 800:
                answer = answer[:800] + "..."

            questions.append({
                "question_type": "简答题",
                "question_text": qtext,
                "correct_answer": answer,
                "explanation": "",
            })

    return questions


def extract_true_false(text: str) -> list[dict]:
    """Extract true/false questions.
    Pattern: number、statement（√/× or 正确/错误）
    """
    questions = []

    sections = re.split(r'[一二三四五六七八九十]+[、.]\s*判断', text)

    for section in sections[1:]:
        items = re.findall(
            r'(\d+)[、.,]\s*(.+?)[（(]\s*([√×✓✔✗✘]|正确|错误)\s*[）)]',
            section, re.DOTALL
        )
        for num, body, answer in items:
            qtext = clean_text(body)
            if len(qtext) < 3:
                continue
            if answer in ('√', '✓', '✔', '正确'):
                answer = "正确"
            else:
                answer = "错误"

            questions.append({
                "question_type": "判断题",
                "question_text": qtext,
                "correct_answer": answer,
                "explanation": "",
            })

    return questions


def extract_all_regex(text: str, source_file: str = "") -> list[dict]:
    """Run all regex extractors on text."""
    all_qs = []

    # Extract by type
    fill_blank = extract_fill_in_blank(text)
    multiple_choice = extract_multiple_choice(text)
    short_answer = extract_short_answer(text)
    true_false = extract_true_false(text)

    all_qs.extend(fill_blank)
    all_qs.extend(multiple_choice)
    all_qs.extend(short_answer)
    all_qs.extend(true_false)

    print(f"    Fill-in-blank: {len(fill_blank)}, MC: {len(multiple_choice)}, "
          f"Short answer: {len(short_answer)}, TF: {len(true_false)}")

    return all_qs


def deduplicate(questions: list[dict]) -> list[dict]:
    """Remove duplicate questions based on text prefix."""
    seen = set()
    unique = []
    for q in questions:
        key = q["question_text"][:60] + q["question_type"]
        h = hashlib.md5(key.encode()).hexdigest()
        if h not in seen:
            seen.add(h)
            unique.append(q)
    return unique


def import_questions(session: Session, questions: list[dict]):
    """Import regex-extracted questions into DB."""
    # Get or create subject
    subj = session.query(Subject).filter(Subject.code == "gongcheng").first()
    if not subj:
        subj = Subject(code="gongcheng", name="工程材料学",
                       description="工程材料学题库（完整版）", icon="🔬")
        session.add(subj)
        session.flush()

    # Build chapter/KP maps
    ch_map = {}
    kp_map = {}
    for ch_name, kp_list in CHAPTER_MAP.items():
        ch = session.query(Chapter).filter(
            Chapter.subject_id == subj.id, Chapter.name == ch_name
        ).first()
        if not ch:
            ch = Chapter(subject_id=subj.id, name=ch_name,
                         sort_order=list(CHAPTER_MAP.keys()).index(ch_name) + 1)
            session.add(ch)
            session.flush()
        ch_map[ch_name] = ch.id
        for j, kp_name in enumerate(kp_list):
            kp = session.query(KnowledgePoint).filter(
                KnowledgePoint.chapter_id == ch.id, KnowledgePoint.name == kp_name
            ).first()
            if not kp:
                kp = KnowledgePoint(chapter_id=ch.id, name=kp_name, sort_order=j + 1)
                session.add(kp)
                session.flush()
            kp_map[kp_name] = kp.id
    session.commit()

    # Get existing question keys for dedup
    existing = set()
    for q in session.query(Question).filter(Question.subject == "gongcheng").all():
        existing.add(hashlib.md5((q.question_text[:60] + q.question_type).encode()).hexdigest())

    imported = 0
    for q in questions:
        qtext = q.get("question_text", "").strip()
        qtype = q.get("question_type", "").strip()
        answer = q.get("correct_answer", "").strip()
        explanation = q.get("explanation", "").strip()

        if not qtext or not answer or len(qtext) < 3:
            continue

        # Dedup against existing
        key = qtext[:60] + qtype
        h = hashlib.md5(key.encode()).hexdigest()
        if h in existing:
            continue
        existing.add(h)

        # Classify chapter
        chapter = classify_chapter(qtext + " " + answer)
        kp = classify_knowledge_point(qtext + " " + answer, chapter)

        ch_id = ch_map.get(chapter, list(ch_map.values())[0])
        kp_id = kp_map.get(kp)
        if not kp_id and kp_map:
            kp_id = list(kp_map.values())[0]

        question = Question(
            subject="gongcheng",
            chapter=chapter,
            knowledge_point=kp,
            question_type=qtype,
            question_text=qtext,
            option_a="",
            option_b="",
            option_c="",
            option_d="",
            correct_answer=answer,
            explanation=explanation,
            exam_year="",
            source_file="工程材料学题库(正则提取)",
        )
        session.add(question)
        imported += 1

        if imported % 100 == 0:
            session.flush()
            print(f"    Imported {imported}...")

    session.commit()
    return imported


def main():
    print("=" * 60)
    print("  REGEX-BASED QUESTION EXTRACTION")
    print("=" * 60)

    # Read all extracted text files
    all_text = ""
    target_files = [
        "00_doc_ole.txt",
        "01_doc_ole.txt",
        "02_doc_ole.txt",
        "_extracted_北航工程材料2013-2014复习题.txt",
        "_extracted_工程材料练习题.txt",
        "_extracted_工程材料练习题及一般题型.txt",
        "_extracted_工程材料自测题.txt",
        "_extracted_工程材料（考试题型）.txt",
        "_extracted_工程材料习题（出处不明）.txt",
    ]

    for fname in target_files:
        fpath = os.path.join(EXTRACTED_DIR, fname)
        if os.path.exists(fpath):
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            # Only include if mostly Chinese
            chinese = sum(1 for c in content if '一' <= c <= '鿿')
            if chinese > 100:
                print(f"  Reading: {fname} ({len(content)} chars, {chinese} Chinese)")
                all_text += f"\n\n===== FILE: {fname} =====\n\n{content}"

    print(f"\n  Total text: {len(all_text)} chars")

    # Extract
    print("\n[Phase 1] Regex extraction...")
    questions = extract_all_regex(all_text)
    questions = deduplicate(questions)
    print(f"  Total unique: {len(questions)}")

    # Show type breakdown
    from collections import Counter
    type_counts = Counter(q["question_type"] for q in questions)
    for qt, cnt in type_counts.most_common():
        print(f"    {qt}: {cnt}")

    # Import
    print("\n[Phase 2] Importing to database...")
    sync_url = async_engine.url.set(drivername="sqlite+pysqlite")
    sync_engine = create_engine(sync_url, connect_args={"check_same_thread": False})

    with Session(sync_engine) as session:
        imported = import_questions(session, questions)
        print(f"  Newly imported: {imported}")

        # Verify
        total = session.query(Question).filter(Question.subject == "gongcheng").count()
        print(f"\n  Total gongcheng questions in DB: {total}")
        for qt in ["选择题", "判断题", "填空题", "简答题", "名词解释"]:
            cnt = session.query(Question).filter(
                Question.subject == "gongcheng", Question.question_type == qt
            ).count()
            print(f"    {qt}: {cnt}")

    sync_engine.dispose()
    print("\n[OK] Regex extraction complete!")


if __name__ == "__main__":
    main()

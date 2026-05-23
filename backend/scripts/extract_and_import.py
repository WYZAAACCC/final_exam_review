"""Complete pipeline: extract text from ALL test files -> LLM parse -> import to DB."""
import os, sys, re, json, time, hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import olefile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from openai import OpenAI
from app.database import engine as async_engine
from app.models import Subject, Chapter, KnowledgePoint, Question
from config.settings import settings

# ── Constants ────────────────────────────────────────────────────
TEST_DIR = r"D:\finalexam\测试"
DEEPSEEK = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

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


# ── Text Extraction ───────────────────────────────────────────────

def extract_doc_via_ole(filepath: str) -> str:
    """Extract text from .doc using OLE + UTF-16LE scan of WordDocument stream."""
    try:
        ole = olefile.OleFileIO(filepath)
        if not ole.exists("WordDocument"):
            ole.close()
            return ""
        wd_data = ole.openstream("WordDocument").read()
        ole.close()

        result_parts = []
        i = 0
        while i < len(wd_data) - 3:
            char_code = wd_data[i] | ((wd_data[i + 1] if i + 1 < len(wd_data) else 0) << 8)
            if (
                (0x4E00 <= char_code <= 0x9FFF)
                or (0x3000 <= char_code <= 0x303F)
                or (0xFF00 <= char_code <= 0xFFEF)
                or (0x2000 <= char_code <= 0x206F)
                or (0x0020 <= char_code <= 0x007E)
                or char_code in (0x000A, 0x000D)
            ):
                result_parts.append(chr(char_code))
            elif char_code == 0:
                result_parts.append(" ")
            elif result_parts and result_parts[-1] != "\n":
                result_parts.append("\n")
            i += 2

        text = "".join(result_parts)
        text = re.sub(r" {3,}", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r" \n", "\n", text)
        text = re.sub(r"\n ", "\n", text)

        # Filter lines with Chinese content
        lines = text.split("\n")
        good = []
        for line in lines:
            ls = line.strip()
            if len(ls) > 1:
                chinese = sum(1 for c in ls if "一" <= c <= "鿿")
                if len(ls) > 0 and (chinese / max(len(ls), 1) > 0.2 or len(ls) < 5):
                    good.append(line)
        return "\n".join(good)
    except Exception as e:
        return f"[ERROR: {e}]"


def extract_ppt_via_ole(filepath: str) -> str:
    """Extract text from .ppt (PowerPoint 97-2003) via OLE."""
    try:
        ole = olefile.OleFileIO(filepath)
        # PPT stores text in PowerPoint Document stream or in slides
        streams = ole.listdir()
        text_parts = []

        for stream_path in streams:
            stream_name = "/".join(stream_path)
            try:
                data = ole.openstream(stream_path).read()
                # Try UTF-16LE decode
                try:
                    decoded = data.decode("utf-16-le", errors="ignore")
                    # Extract Chinese text sequences
                    chars = []
                    for c in decoded:
                        if c.isprintable() or c in "\n\r\t":
                            chars.append(c)
                        elif chars and chars[-1] != "\n":
                            chars.append("\n")
                    text = "".join(chars)
                    if len(text) > 20:
                        text_parts.append(f"[{stream_name}]\n{text}")
                except:
                    pass
            except:
                pass

        ole.close()
        return "\n".join(text_parts)
    except Exception as e:
        return f"[ERROR: {e}]"


def extract_pptx(filepath: str) -> str:
    """Extract text from .pptx files."""
    try:
        from pptx import Presentation

        prs = Presentation(filepath)
        lines = []
        for sn, slide in enumerate(prs.slides, 1):
            st = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if t:
                            st.append(t)
                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            t = cell.text.strip()
                            if t:
                                st.append(t)
            if st:
                lines.append(f"--- Slide {sn} ---")
                lines.extend(st)
        return "\n".join(lines)
    except Exception as e:
        return extract_ppt_via_ole(filepath)


def extract_docx(filepath: str) -> str:
    """Extract text from .docx files."""
    try:
        from docx import Document

        doc = Document(filepath)
        lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    t = cell.text.strip()
                    if t:
                        lines.append(t)
        return "\n".join(lines)
    except Exception as e:
        return f"[ERROR: {e}]"


def extract_pdf(filepath: str) -> str:
    """Extract text from PDF files."""
    try:
        import fitz
        doc = fitz.open(filepath)
        lines = []
        for pn in range(len(doc)):
            text = doc[pn].get_text()
            if text and text.strip():
                lines.append(f"--- Page {pn+1} ---")
                lines.append(text.strip())
        doc.close()
        result = "\n".join(lines)
        if len(result) > 200:
            return result
    except:
        pass
    try:
        import pdfplumber
        with pdfplumber.open(filepath) as pdf:
            lines = []
            for pn, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                if text and text.strip():
                    lines.append(f"--- Page {pn+1} ---")
                    lines.append(text.strip())
            result = "\n".join(lines)
            if len(result) > 200:
                return result
    except:
        pass
    return ""


# ── LLM Question Extraction ──────────────────────────────────────

EXTRACTION_PROMPT = """你是教育数据提取专家。从以下《工程材料学》文本中提取所有题目。

对每道题目，识别：
- question_type: "选择题"/"判断题"/"填空题"/"简答题"/"名词解释"
- question_text: 完整题目文本（选择题需包含所有选项）
- correct_answer: 正确答案
- explanation: 解析（如有）
- chapter: 所属章节
- knowledge_point: 具体知识点

章节判断：
- 力学性能、硬度、强度、塑性、韧性、疲劳 → 第1章 工程材料力学性能
- 晶体、位错、变形、结晶、相图、固溶体 → 第2章 材料结构与变形
- 铁碳相图、C曲线、热处理、退火、淬火、回火、马氏体 → 第3章 铁碳相图与热处理
- 具体钢号、铸铁、合金、有色金属、塑料、陶瓷 → 第4章 常用工程材料
- 选材、失效、齿轮、零件工艺路线 → 第5章 工程材料选择

请以JSON数组返回，格式：
```json
[{"question_type":"选择题","question_text":"完整题目内容包括选项","correct_answer":"A","explanation":"解析","chapter":"第3章 铁碳相图与热处理","knowledge_point":"淬火工艺"}]
```

如果没有题目，返回 [].

文本：
"""


def extract_questions_llm(text: str) -> list[dict]:
    """Use DeepSeek to extract structured questions from text."""
    if not settings.deepseek_api_key:
        return []

    # Chunk text into manageable pieces
    chunks = []
    current = []
    current_len = 0
    for para in text.split("\n"):
        if current_len + len(para) > 4000 and current:
            chunks.append("\n".join(current))
            current = []
            current_len = 0
        current.append(para)
        current_len += len(para)
    if current:
        chunks.append("\n".join(current))

    all_questions = []
    for i, chunk in enumerate(chunks):
        if len(chunk.strip()) < 80:
            continue

        try:
            resp = DEEPSEEK.chat.completions.create(
                model=settings.deepseek_model,
                messages=[
                    {"role": "system", "content": "你是专业教育数据提取助手。只返回JSON格式，不要其他内容。"},
                    {"role": "user", "content": EXTRACTION_PROMPT + "\n" + chunk},
                ],
                temperature=0.1,
                max_tokens=4096,
            )
            content = resp.choices[0].message.content

            # Extract JSON
            json_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
            json_str = json_m.group(1) if json_m else ""
            if not json_str:
                json_m = re.search(r"\[[\s\S]*\]", content)
                json_str = json_m.group(0) if json_m else ""

            if json_str:
                try:
                    qs = json.loads(json_str)
                    if isinstance(qs, list):
                        all_questions.extend(qs)
                        print(f"    Chunk {i+1}/{len(chunks)}: {len(qs)} questions")
                except json.JSONDecodeError:
                    print(f"    Chunk {i+1}/{len(chunks)}: JSON parse error")

            if i < len(chunks) - 1:
                time.sleep(0.3)

        except Exception as e:
            print(f"    Chunk {i+1}/{len(chunks)}: ERROR - {e}")

    return all_questions


# ── Import ────────────────────────────────────────────────────────

def import_all(session: Session, questions: list[dict]):
    """Import questions into DB with chapter/KP assignment."""
    # Get or create subject
    subj = session.query(Subject).filter(Subject.code == "gongcheng").first()
    if not subj:
        subj = Subject(code="gongcheng", name="工程材料学",
                       description="工程材料学题库（完整版）", icon="🔬")
        session.add(subj)
        session.flush()

    # Get chapter/KP maps
    ch_map = {}
    kp_map = {}
    for ch_data in CHAPTER_MAP.values():
        for kp_name in ch_data:
            # Check if KP exists
            existing = session.query(KnowledgePoint).filter(
                KnowledgePoint.name == kp_name
            ).first()
            if existing:
                kp_map[kp_name] = existing.id
                ch_map[existing.chapter_id] = True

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

    # Delete old questions
    session.query(Question).filter(Question.subject == "gongcheng").delete()
    session.commit()

    # Import new questions
    imported = 0
    seen = set()
    for q in questions:
        try:
            qtype = q.get("question_type", "")
            qtext = q.get("question_text", "").strip()
            answer = q.get("correct_answer", "").strip()
            explanation = q.get("explanation", "").strip()
            chapter = q.get("chapter", "")
            kp = q.get("knowledge_point", "")

            if not qtext or not answer or len(qtext) < 3:
                continue

            # Normalize type
            type_norm = {
                "选择题": "选择题", "判断题": "判断题", "填空题": "填空题",
                "简答题": "简答题", "名词解释": "名词解释",
                "单选": "选择题", "多选": "选择题", "判断": "判断题",
                "填空": "填空题", "简答": "简答题",
            }
            qtype = type_norm.get(qtype, qtype)

            # Deduplicate
            key = qtext[:80] + qtype
            if key in seen:
                continue
            seen.add(key)

            # Find chapter
            ch_id = ch_map.get(chapter)
            if not ch_id:
                for name, cid in ch_map.items():
                    if isinstance(name, str) and chapter and (chapter[:4] in name or name[:4] in chapter):
                        ch_id = cid
                        chapter = name
                        break
            if not ch_id:
                ch_id = list(ch_map.values())[0]
                chapter = list(ch_map.keys())[0]

            # Find KP
            kp_id = kp_map.get(kp)
            if not kp_id:
                # Try matching
                for kp_name, kid in kp_map.items():
                    if kp and kp in kp_name:
                        kp_id = kid
                        break
            if not kp_id:
                kp_id = list(kp_map.values())[0] if kp_map else None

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
                source_file="工程材料学题库",
            )
            session.add(question)
            imported += 1

            if imported % 100 == 0:
                session.flush()
                print(f"    Imported {imported}...")

        except Exception as e:
            continue

    session.commit()
    return imported


# ── Main ──────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  FULL PIPELINE: Extract -> Parse -> Import")
    print("=" * 60)

    # Phase 1: Extract text from ALL files
    print("\n[Phase 1] Extracting text from ALL files...")
    all_text = ""
    file_count = 0

    for fname in sorted(os.listdir(TEST_DIR)):
        fpath = os.path.join(TEST_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        if fname.startswith("~$") or fname.startswith("_"):
            continue

        ext = os.path.splitext(fname)[1].lower()
        size_kb = os.path.getsize(fpath) / 1024

        print(f"  [{ext}] {fname} ({size_kb:.1f} KB) ... ", end="", flush=True)

        if ext == ".docx":
            text = extract_docx(fpath)
        elif ext == ".doc":
            text = extract_doc_via_ole(fpath)
        elif ext == ".pptx":
            text = extract_pptx(fpath)
        elif ext == ".ppt":
            # Old .ppt format - skip (OLE raw scan produces binary garbage)
            print("SKIP (old .ppt format)")
            continue
        elif ext == ".pdf":
            text = extract_pdf(fpath)
        else:
            print("SKIP")
            continue

        # Filter quality
        if text and len(text) > 100:
            chinese = sum(1 for c in text if "一" <= c <= "鿿")
            if chinese > 50:
                print(f"{len(text)} chars ({chinese} Chinese) OK")
                all_text += f"\n\n===== FILE: {fname} =====\n\n{text}"
                file_count += 1
            else:
                print(f"LOW CHINESE ({chinese})")
        else:
            print(f"SKIP ({len(text) if text else 0} chars)")

    print(f"\n  Total: {len(all_text)} chars from {file_count} files")

    # Phase 2: LLM extraction
    print("\n[Phase 2] Extracting questions via DeepSeek LLM...")
    llm_questions = []
    if settings.deepseek_api_key and all_text:
        llm_questions = extract_questions_llm(all_text)
    print(f"  LLM extracted: {len(llm_questions)} questions")

    # Phase 3: Import
    print("\n[Phase 3] Importing into database...")
    sync_url = async_engine.url.set(drivername="sqlite+pysqlite")
    sync_engine = create_engine(sync_url, connect_args={"check_same_thread": False})

    with Session(sync_engine) as session:
        imported = import_all(session, llm_questions)
        print(f"  Imported: {imported} questions")

        # Verify
        total = session.query(Question).filter(Question.subject == "gongcheng").count()
        print(f"\n  Total gongcheng questions: {total}")
        for qt in ["选择题", "判断题", "填空题", "简答题", "名词解释"]:
            cnt = session.query(Question).filter(
                Question.subject == "gongcheng", Question.question_type == qt
            ).count()
            print(f"    {qt}: {cnt}")

    sync_engine.dispose()
    print("\n[OK] Pipeline complete!")


if __name__ == "__main__":
    main()

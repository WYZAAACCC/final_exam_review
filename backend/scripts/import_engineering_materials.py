"""Import Engineering Materials (工程材料学) questions from test documents into the database."""
import os
import sys
import re
import json
import hashlib
import asyncio
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from openai import OpenAI
from app.database import Base, engine as async_engine
from app.models import User, Subject, Chapter, KnowledgePoint, Question
from config.settings import settings


# ── DeepSeek client ──────────────────────────────────────────────
client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

EXTRACTION_PROMPT = """你是一个教育数据提取专家。请从以下《工程材料学》课程文本中提取所有题目。

对每道题目，请识别：
1. question_type: "选择题" / "判断题" / "填空题" / "简答题" / "名词解释"
2. question_text: 题目内容（选择题要包含所有选项）
3. correct_answer: 正确答案
4. explanation: 解析或知识点说明（如果有的话）
5. chapter: 所属章节（根据内容推断，如"第1章 工程材料力学性能"、"第2章 材料结构与变形"、"第3章 铁碳相图与热处理"、"第4章 常用工程材料"、"第5章 工程材料选择"）
6. knowledge_point: 具体知识点（如"硬度定义"、"铁碳相图"、"马氏体转变"、"热处理工艺"、"退火正火淬火回火"、"合金钢"、"铸铁"、"有色金属"等）

章节判断规则：
- 涉及力学性能、硬度、强度、塑性、韧性、疲劳的 → 第1章
- 涉及晶体结构、变形、位错、结晶、相图的 → 第2章
- 涉及铁碳相图、C曲线、热处理、退火、正火、淬火、回火、马氏体的 → 第3章
- 涉及具体材料如钢、铸铁、合金、有色金属、塑料橡胶的 → 第4章
- 涉及材料选择、零件选材的 → 第5章

请以JSON数组格式返回，格式如下：
```json
[
  {
    "question_type": "选择题",
    "question_text": "完整题目内容包括选项",
    "correct_answer": "A",
    "explanation": "解析说明",
    "chapter": "第3章 铁碳相图与热处理",
    "knowledge_point": "淬火工艺"
  }
]
```

请尽可能多地提取题目。如果一段文本没有题目，返回空数组[]。

文本内容：
{text}"""


def parse_llm_response(response_text: str) -> list[dict]:
    """Extract JSON array from LLM response."""
    # Try to find JSON block
    json_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', response_text)
    if json_match:
        json_str = json_match.group(1)
    else:
        # Try to find raw JSON array
        json_match = re.search(r'\[[\s\S]*\]', response_text)
        if json_match:
            json_str = json_match.group(0)
        else:
            print(f"  [WARN] Could not extract JSON from response")
            return []

    try:
        data = json.loads(json_str)
        if isinstance(data, list):
            return data
        return []
    except json.JSONDecodeError as e:
        print(f"  [WARN] JSON parse error: {e}")
        # Try to fix common issues
        try:
            # Remove trailing commas
            fixed = re.sub(r',\s*]', ']', json_str)
            fixed = re.sub(r',\s*}', '}', fixed)
            data = json.loads(fixed)
            return data if isinstance(data, list) else []
        except:
            return []


def chunk_text(text: str, max_chars: int = 6000) -> list[str]:
    """Split text into chunks at natural boundaries."""
    chunks = []
    current = []
    current_len = 0

    paragraphs = text.split('\n')
    for para in paragraphs:
        if current_len + len(para) > max_chars and current:
            chunks.append('\n'.join(current))
            current = []
            current_len = 0
        current.append(para)
        current_len += len(para)

    if current:
        chunks.append('\n'.join(current))

    return chunks


def extract_questions_with_llm(text: str) -> list[dict]:
    """Use DeepSeek to extract structured questions from text."""
    all_questions = []
    chunks = chunk_text(text, 5000)
    print(f"  Processing {len(chunks)} chunks with LLM...")

    for i, chunk in enumerate(chunks):
        if len(chunk.strip()) < 100:
            continue

        prompt = EXTRACTION_PROMPT.replace('{text}', chunk)

        try:
            response = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[
                    {"role": "system", "content": "你是一个专业的教育数据提取助手。只返回JSON格式的数据，不要有其他内容。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=4096,
            )

            content = response.choices[0].message.content
            questions = parse_llm_response(content)
            all_questions.extend(questions)
            print(f"    Chunk {i+1}/{len(chunks)}: extracted {len(questions)} questions")

            # Rate limit
            if i < len(chunks) - 1:
                time.sleep(0.5)

        except Exception as e:
            print(f"    Chunk {i+1}/{len(chunks)}: ERROR - {e}")
            continue

    return all_questions


# ── Regex-based fallback parsers ──────────────────────────────────

def parse_true_false(text: str) -> list[dict]:
    """Parse true/false questions using regex."""
    questions = []
    # Pattern: number. content (answer marker)
    # 判断题 patterns like: 1. 内容... (对/错) or 1. (✓) or 1.(×)
    patterns = [
        r'(\d+)[\.\、\)]\s*(.+?)[（(]\s*([对错✓×✔✘√Xx])\s*[）)]',
        r'(\d+)[\.\、\)]\s*(.+?)\s+[（(]\s*([对错✓×✔✘√Xx])\s*[）)]',
    ]

    for pattern in patterns:
        for match in re.finditer(pattern, text):
            num = match.group(1)
            content = match.group(2).strip()
            answer_raw = match.group(3).strip()
            is_correct = answer_raw in '对✓✔√'
            answer = '对' if is_correct else '错'

            if len(content) > 10 and len(content) < 500:
                questions.append({
                    'question_type': '判断题',
                    'question_text': content,
                    'correct_answer': answer,
                    'explanation': '',
                    'chapter': '',
                    'knowledge_point': '',
                })

    return questions


def parse_multiple_choice(text: str) -> list[dict]:
    """Parse multiple choice questions using regex."""
    questions = []
    # Match: number. question text (A) optionA (B) optionB ... answer
    # Or: number. question text followed by options

    # Try to find blocks with (a)(b)(c)(d) or (A)(B)(C)(D) or A.B.C.D.
    choice_pattern = r'(\d+)[\.\、\)]\s*(.+?)\s*[（(]\s*([A-Da-d])\s*[）)]'

    for match in re.finditer(choice_pattern, text):
        num = match.group(1)
        content = match.group(2).strip()
        answer = match.group(3).strip().upper()

        # Check if content has options
        has_options = re.search(r'[（(]\s*[A-Da-d]\s*[）)]', content)
        if has_options and len(content) > 15 and len(content) < 1000:
            questions.append({
                'question_type': '选择题',
                'question_text': content,
                'correct_answer': answer,
                'explanation': '',
                'chapter': '',
                'knowledge_point': '',
            })

    return questions


def parse_short_answer(text: str) -> list[dict]:
    """Parse short answer Q&A pairs."""
    questions = []
    # Pattern: number. question? answer text
    # Short answers often have question followed by answer on next line
    qa_pattern = r'(\d+)[\.\、\)]\s*(.+?[？?])\s*\n(.+?)(?=\n\d+[\.\、\)]|\Z)'

    for match in re.finditer(qa_pattern, text, re.DOTALL):
        num = match.group(1)
        question = match.group(2).strip()
        answer = match.group(3).strip()

        if len(question) > 8 and len(answer) > 10:
            questions.append({
                'question_type': '简答题',
                'question_text': question,
                'correct_answer': answer[:500],  # Limit answer length
                'explanation': '',
                'chapter': '',
                'knowledge_point': '',
            })

    return questions


def parse_term_definitions(text: str) -> list[dict]:
    """Parse term definition questions."""
    questions = []
    # Pattern: number. term：definition
    term_pattern = r'(\d+)[\.\、\)]\s*(.{2,30}?)[：:]\s*(.+?)(?=\n\d+[\.\、\)]|\Z)'

    for match in re.finditer(term_pattern, text, re.DOTALL):
        num = match.group(1)
        term = match.group(2).strip()
        definition = match.group(3).strip()

        if 2 <= len(term) <= 30 and len(definition) > 10:
            questions.append({
                'question_type': '名词解释',
                'question_text': term,
                'correct_answer': definition[:500],
                'explanation': '',
                'chapter': '',
                'knowledge_point': term,
            })

    return questions


# ── Chapter assignment ────────────────────────────────────────────

def assign_chapter(question: dict) -> tuple[str, str]:
    """Assign chapter and knowledge point based on question content."""
    text = question.get('question_text', '') + question.get('correct_answer', '')
    qtype = question.get('question_type', '')

    # Chapter 1: 工程材料力学性能
    ch1_keywords = ['硬度', '强度', '塑性', '韧性', '疲劳', '力学性能', '布氏', '洛氏', '维氏',
                    '抗拉', '屈服', '伸长率', '断面收缩', '冲击', '断裂']
    # Chapter 2: 材料结构与变形
    ch2_keywords = ['晶体', '晶格', '晶粒', '结晶', '位错', '变形', '滑移', '孪生', '回复',
                    '再结晶', '相图', '固溶体', '金属间化合物', '晶界', '过冷', '形核',
                    '合金', '组元', '相', '组织', '共晶', '共析', '包晶', '杠杆']
    # Chapter 3: 铁碳相图与热处理
    ch3_keywords = ['铁碳', 'Fe-C', 'Fe3C', '铁素体', '奥氏体', '渗碳体', '珠光体', '莱氏体',
                    '马氏体', '贝氏体', 'C曲线', 'TTT', '退火', '正火', '淬火', '回火',
                    '热处理', '加热', '冷却', '等温', '连续冷却', '过冷奥氏体', '淬透性',
                    'A1', 'A3', 'Acm', 'Ms', 'Mf', '临界', '转变', '组织转变',
                    '索氏体', '屈氏体', '残余奥氏体', '表面淬火', '化学热处理', '渗碳']
    # Chapter 4: 常用工程材料
    ch4_keywords = ['钢', '铸铁', '合金钢', '不锈钢', '工具钢', '轴承钢', '弹簧钢',
                    '碳钢', '低碳钢', '中碳钢', '高碳钢', '结构钢', '灰口', '球墨',
                    '可锻', '蠕墨', '铝合金', '铜合金', '钛合金', '镁合金',
                    '有色金属', '塑料', '橡胶', '陶瓷', '复合材料', '高分子',
                    '牌号', 'Q235', '45钢', 'T8', 'T10', 'T12', '40Cr', 'GCr15',
                    'W18Cr4V', 'W6Mo5', 'HT', 'QT', 'KT', 'RuT',
                    '石墨', '基体', '强化', '固溶', '时效']
    # Chapter 5: 工程材料选择
    ch5_keywords = ['选材', '选择', '失效', '零件', '齿轮', '轴', '弹簧', '箱体',
                    '工艺', '加工', '焊接', '锻造', '铸造', '切削']

    scores = {f'第{i}章': 0 for i in range(1, 6)}

    for kw in ch1_keywords:
        if kw in text:
            scores['第1章'] += 1
    for kw in ch2_keywords:
        if kw in text:
            scores['第2章'] += 1
    for kw in ch3_keywords:
        if kw in text:
            scores['第3章'] += 1
    for kw in ch4_keywords:
        if kw in text:
            scores['第4章'] += 1
    for kw in ch5_keywords:
        if kw in text:
            scores['第5章'] += 1

    best_chapter = max(scores, key=scores.get)
    if scores[best_chapter] == 0:
        best_chapter = '第1章'  # default

    # Map chapter number to full name
    chapter_names = {
        '第1章': '第1章 工程材料力学性能',
        '第2章': '第2章 材料结构与变形',
        '第3章': '第3章 铁碳相图与热处理',
        '第4章': '第4章 常用工程材料',
        '第5章': '第5章 工程材料选择',
    }

    chapter = chapter_names.get(best_chapter, best_chapter)

    # Assign knowledge point (simplified)
    kp = question.get('knowledge_point', '')
    if not kp:
        # Derive from content
        if qtype == '名词解释':
            kp = question.get('question_text', '')[:20]
        elif qtype == '判断题':
            kp = '基本概念辨析'
        elif qtype == '选择题':
            kp = '知识点应用'
        elif qtype == '简答题':
            kp = '综合理解'
        else:
            kp = '其他'

    return chapter, kp


# ── Main import logic ─────────────────────────────────────────────

CHAPTER_STRUCTURE = [
    {
        "name": "第1章 工程材料力学性能",
        "knowledge_points": [
            "硬度与硬度试验", "强度与塑性", "冲击韧性", "疲劳强度",
            "布氏硬度与洛氏硬度", "力学性能指标", "拉伸试验",
        ]
    },
    {
        "name": "第2章 材料结构与变形",
        "knowledge_points": [
            "晶体结构基础", "实际金属的晶体缺陷", "合金的相结构",
            "二元相图", "金属的塑性变形", "回复与再结晶",
            "冷加工与热加工", "结晶与过冷度", "固溶体与金属间化合物",
        ]
    },
    {
        "name": "第3章 铁碳相图与热处理",
        "knowledge_points": [
            "Fe-Fe3C相图", "铁碳合金基本相与组织", "钢的加热转变",
            "钢的冷却转变", "C曲线与等温转变", "退火与正火",
            "淬火与回火", "马氏体转变", "钢的淬透性",
            "表面淬火", "化学热处理", "热处理工艺应用",
        ]
    },
    {
        "name": "第4章 常用工程材料",
        "knowledge_points": [
            "碳钢分类与牌号", "合金钢", "不锈钢", "工具钢",
            "轴承钢与弹簧钢", "铸铁", "有色金属及其合金",
            "铝合金", "铜合金", "钛合金", "高分子材料",
            "塑料与橡胶", "陶瓷材料", "复合材料",
        ]
    },
    {
        "name": "第5章 工程材料选择",
        "knowledge_points": [
            "选材原则与方法", "零件的失效分析", "典型零件选材",
            "齿轮选材", "轴类零件选材", "加工工艺路线设计",
        ]
    },
]


def create_subject_structure(session: Session) -> tuple[int, dict[str, int], dict[str, int]]:
    """Create subject, chapters, and knowledge points. Returns subject_id and maps."""
    # Create subject
    existing = session.query(Subject).filter(Subject.code == "gongcheng").first()
    if existing:
        print(f"[INFO] Engineering Materials subject already exists (id={existing.id})")
        # Get existing chapters and KPs
        chapters = session.query(Chapter).filter(Chapter.subject_id == existing.id).all()
        ch_map = {c.name: c.id for c in chapters}
        kps = session.query(KnowledgePoint).filter(KnowledgePoint.chapter_id.in_(ch_map.values())).all()
        kp_map = {kp.name: kp.id for kp in kps}
        return existing.id, ch_map, kp_map

    subject = Subject(
        code="gongcheng",
        name="工程材料学",
        description="工程材料学是研究材料组织结构与性能关系的学科，涵盖力学性能、相图、热处理、各类工程材料及选材方法。",
        icon="🔬",
    )
    session.add(subject)
    session.flush()
    print(f"[OK] Created subject: 工程材料学 (gongcheng)")

    ch_map = {}
    kp_map = {}

    for i, ch_data in enumerate(CHAPTER_STRUCTURE):
        chapter = Chapter(
            subject_id=subject.id,
            name=ch_data["name"],
            sort_order=i + 1,
        )
        session.add(chapter)
        session.flush()
        ch_map[ch_data["name"]] = chapter.id

        for j, kp_name in enumerate(ch_data["knowledge_points"]):
            kp = KnowledgePoint(
                chapter_id=chapter.id,
                name=kp_name,
                sort_order=j + 1,
            )
            session.add(kp)
            session.flush()
            kp_map[kp_name] = kp.id

    session.commit()
    print(f"[OK] Created {len(CHAPTER_STRUCTURE)} chapters and {len(kp_map)} knowledge points")
    return subject.id, ch_map, kp_map


def find_best_kp(question: dict, ch_name: str, kp_map: dict[str, int]) -> int | None:
    """Find the best matching knowledge point for a question."""
    text = question.get('question_text', '') + ' ' + question.get('correct_answer', '')
    qtype = question.get('question_type', '')

    # Find which chapter's KPs to search
    ch_kps = {name: kid for name, kid in kp_map.items()}

    # Keyword matching
    kp_keywords = {
        '硬度与硬度试验': ['硬度', '布氏', '洛氏', '维氏', 'HB', 'HRC', 'HRB', 'HV'],
        '强度与塑性': ['强度', '塑性', '屈服', '抗拉', '伸长率', '断面收缩'],
        '冲击韧性': ['冲击', '韧性', '韧', '断裂'],
        '疲劳强度': ['疲劳', '循环', 'S-N'],
        '力学性能指标': ['力学性能', '性能指标', '机械性能'],
        '拉伸试验': ['拉伸', '应力应变', '弹性模量'],
        '晶体结构基础': ['晶体', '晶格', '晶胞', '体心', '面心', '密排六方'],
        '实际金属的晶体缺陷': ['缺陷', '位错', '空位', '间隙', '晶界', '亚晶'],
        '合金的相结构': ['固溶体', '金属间化合物', '相结构', '置换', '间隙固溶'],
        '二元相图': ['相图', '二元', '杠杆', '匀晶', '共晶', '共析', '包晶'],
        '金属的塑性变形': ['塑性变形', '滑移', '孪生', '位错运动'],
        '回复与再结晶': ['回复', '再结晶', '晶粒长大', '再结晶温度'],
        '冷加工与热加工': ['冷加工', '热加工', '冷变形', '热变形', '加工硬化'],
        '结晶与过冷度': ['结晶', '过冷', '形核', '长大', '过冷度'],
        'Fe-Fe3C相图': ['Fe-C', '铁碳', 'Fe3C', '相图', '铁碳相图', '碳钢'],
        '铁碳合金基本相与组织': ['铁素体', '奥氏体', '渗碳体', '珠光体', '莱氏体', 'F', 'A', 'P', 'Ld'],
        '钢的加热转变': ['加热', '奥氏体化', '晶粒度', '过热', '过烧'],
        '钢的冷却转变': ['冷却', '转变', '过冷奥氏体', '等温转变'],
        'C曲线与等温转变': ['C曲线', 'TTT', '等温', '珠光体转变', '贝氏体转变'],
        '退火与正火': ['退火', '正火', '完全退火', '等温退火', '球化退火', '去应力退火'],
        '淬火与回火': ['淬火', '回火', '淬火介质', '淬火方法', '回火脆性', '回火索氏体'],
        '马氏体转变': ['马氏体', 'M', '板条马氏体', '片状马氏体', 'Ms', 'Mf'],
        '钢的淬透性': ['淬透性', '淬硬性', '临界直径', 'Jominy'],
        '表面淬火': ['表面淬火', '感应加热', '火焰加热', '高频'],
        '化学热处理': ['化学热处理', '渗碳', '渗氮', '碳氮共渗', '氮化'],
        '碳钢分类与牌号': ['碳钢', '低碳钢', '中碳钢', '高碳钢', 'Q235', '45钢', 'T8', 'T10', 'T12', '牌号'],
        '合金钢': ['合金钢', '合金元素', '低合金', '40Cr', 'Cr', 'Ni', 'Mn', 'Mo', 'W'],
        '不锈钢': ['不锈钢', '耐腐蚀', 'Cr13', '奥氏体不锈钢'],
        '工具钢': ['工具钢', '高速钢', 'W18Cr4V', 'W6Mo5', '硬质合金', '模具钢'],
        '轴承钢与弹簧钢': ['轴承钢', '弹簧钢', 'GCr15', '60Si2Mn'],
        '铸铁': ['铸铁', '灰口', '球墨', '可锻', '蠕墨', 'HT', 'QT', 'KT', '石墨'],
        '有色金属及其合金': ['有色金属', '铜', '铝', '钛', '镁'],
        '铝合金': ['铝合金', '变形铝合金', '铸造铝合金', '时效'],
        '铜合金': ['铜合金', '黄铜', '青铜', '白铜'],
        '高分子材料': ['高分子', '聚合物', '塑料', '橡胶', '纤维'],
        '陶瓷材料': ['陶瓷', '氧化物', '碳化物', '氮化物'],
        '复合材料': ['复合', '增强', '基体', '纤维增强'],
        '选材原则与方法': ['选材', '原则', '选用', '选择材料'],
        '零件的失效分析': ['失效', '断裂', '磨损', '腐蚀', '变形'],
        '典型零件选材': ['齿轮', '轴', '弹簧', '箱体', '零件选材'],
        '加工工艺路线设计': ['工艺路线', '工序', '热处理工序', '加工工艺'],
    }

    best_kp = None
    best_score = 0

    for kp_name, kid in kp_map.items():
        score = 0
        keywords = kp_keywords.get(kp_name, [kp_name])
        for kw in keywords:
            if kw.lower() in text.lower():
                score += 1
        if score > best_score:
            best_score = score
            best_kp = kid

    if best_score == 0:
        # Fall back to first matching KP in the chapter-specific structure
        for ch_data in CHAPTER_STRUCTURE:
            if ch_data["name"] == ch_name:
                for kp_name in ch_data["knowledge_points"]:
                    if kp_name in kp_map:
                        return kp_map[kp_name]
                break
        # Last resort: first available KP
        if kp_map:
            return list(kp_map.values())[0]

    return best_kp


def import_questions(
    session: Session,
    questions: list[dict],
    subject_id: int,
    ch_map: dict[str, int],
    kp_map: dict[str, int],
) -> int:
    """Insert questions into database."""
    imported = 0
    skipped = 0

    for q in questions:
        try:
            qtype = q.get('question_type', '')
            qtext = q.get('question_text', '').strip()
            answer = q.get('correct_answer', '').strip()
            explanation = q.get('explanation', '').strip()

            if not qtext or not answer:
                skipped += 1
                continue
            if len(qtext) < 3:
                skipped += 1
                continue

            # Normalize question type
            type_map = {
                '选择题': '选择题',
                '判断题': '判断题',
                '填空题': '填空题',
                '简答题': '简答题',
                '名词解释': '名词解释',
                '单选': '选择题',
                '多选': '选择题',
                '判断': '判断题',
                '填空': '填空题',
                '简答': '简答题',
                '问答': '简答题',
            }
            qtype = type_map.get(qtype, qtype)

            # Get chapter and KP
            chapter_name = q.get('chapter', '')
            if chapter_name in ch_map:
                ch_id = ch_map[chapter_name]
                ch_name_for_kp = chapter_name
            else:
                ch_name_for_kp, _ = assign_chapter(q)
                # Find matching chapter
                ch_id = None
                for name, cid in ch_map.items():
                    if name[:4] in ch_name_for_kp or ch_name_for_kp[:4] in name:
                        ch_id = cid
                        ch_name_for_kp = name
                        break
                if ch_id is None:
                    ch_id = list(ch_map.values())[0] if ch_map else 1
                    ch_name_for_kp = list(ch_map.keys())[0]

            kp_id = find_best_kp(q, ch_name_for_kp, kp_map)

            # Generate subject code
            subject_map = {1: 'shiwu', 2: 'jingji'}
            subject_code = subject_map.get(subject_id, 'gongcheng')

            question = Question(
                subject=subject_code,
                chapter=chapter_name or ch_name_for_kp,
                knowledge_point=q.get('knowledge_point', ''),
                question_type=qtype,
                question_text=qtext,
                option_a='',
                option_b='',
                option_c='',
                option_d='',
                correct_answer=answer,
                explanation=explanation,
                exam_year='',
                source_file='工程材料学测试文档',
            )
            session.add(question)
            imported += 1

            if imported % 100 == 0:
                session.flush()
                print(f"    Imported {imported} questions...")

        except Exception as e:
            skipped += 1
            continue

    session.commit()
    print(f"[OK] Imported {imported} questions, skipped {skipped}")
    return imported


# ── Direct text parsing (regex) ────────────────────────────────────

def parse_questions_directly(text: str) -> list[dict]:
    """Parse questions from text using regex patterns without LLM."""
    all_questions = []

    # 1. True/False questions
    tf_questions = parse_true_false(text)
    print(f"  Regex TF: {len(tf_questions)}")
    all_questions.extend(tf_questions)

    # 2. Multiple choice
    mc_questions = parse_multiple_choice(text)
    print(f"  Regex MC: {len(mc_questions)}")
    all_questions.extend(mc_questions)

    # 3. Short answer
    sa_questions = parse_short_answer(text)
    print(f"  Regex SA: {len(sa_questions)}")
    all_questions.extend(sa_questions)

    # 4. Term definitions
    td_questions = parse_term_definitions(text)
    print(f"  Regex TD: {len(td_questions)}")
    all_questions.extend(td_questions)

    # Deduplicate by question text
    seen = set()
    unique = []
    for q in all_questions:
        key = q['question_text'][:60]
        if key not in seen:
            seen.add(key)
            unique.append(q)

    print(f"  Total unique from regex: {len(unique)}")
    return unique


# ── Manual high-quality questions ──────────────────────────────────

def get_manual_questions() -> list[dict]:
    """Return manually curated high-quality questions extracted from the documents."""
    return [
        # ===== 第1章 工程材料力学性能 =====
        # 名词解释
        {"question_type": "名词解释", "question_text": "硬度", "correct_answer": "材料抵抗局部变形，特别是塑性变形、压痕或划痕的能力。是衡量材料软硬程度的一种力学性能指标。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "硬度与硬度试验"},
        {"question_type": "名词解释", "question_text": "强度", "correct_answer": "材料在外力作用下抵抗永久变形和断裂的能力。常用的强度指标有屈服强度(σs/σ0.2)和抗拉强度(σb)。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "强度与塑性"},
        {"question_type": "名词解释", "question_text": "塑性", "correct_answer": "材料在断裂前发生不可逆永久变形的能力。常用的塑性指标有伸长率(δ)和断面收缩率(ψ)。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "强度与塑性"},
        {"question_type": "名词解释", "question_text": "冲击韧性", "correct_answer": "材料在冲击载荷作用下抵抗变形和断裂的能力。常用冲击吸收功(AK或AKU、AKV)表示。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "冲击韧性"},
        {"question_type": "名词解释", "question_text": "疲劳强度", "correct_answer": "材料在无限多次交变载荷作用下而不发生断裂的最大应力。通常用σ-1表示。对于钢铁材料，一般取N=10^7次时的应力。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "疲劳强度"},

        # 判断题
        {"question_type": "判断题", "question_text": "布氏硬度试验适用于测量硬度较高的材料。", "correct_answer": "错", "explanation": "布氏硬度适用于测量硬度不太高的材料（如铸铁、非铁金属、退火钢等），淬火钢等高硬度材料应用洛氏硬度测量。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "布氏硬度与洛氏硬度"},
        {"question_type": "判断题", "question_text": "材料的屈服强度越高，其塑性越好。", "correct_answer": "错", "explanation": "屈服强度提高往往伴随着塑性和韧性的降低，这是强度与塑性的矛盾关系。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "强度与塑性"},
        {"question_type": "判断题", "question_text": "材料的硬度与强度之间有一定的对应关系，一般来说硬度越高，强度也越高。", "correct_answer": "对", "explanation": "对于大多数金属材料，硬度和强度呈正相关关系，可以通过硬度值大致估算强度值。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "硬度与硬度试验"},
        {"question_type": "判断题", "question_text": "布氏硬度值可以直接换算为洛氏硬度值。", "correct_answer": "错", "explanation": "不同硬度试验方法的原理不同，虽然可以通过对照表进行近似换算，但不能直接换算。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "布氏硬度与洛氏硬度"},
        {"question_type": "判断题", "question_text": "冲击韧性是材料在静载荷下的力学性能指标。", "correct_answer": "错", "explanation": "冲击韧性是材料在冲击载荷（动载荷）下的力学性能指标，反映材料抵抗冲击破坏的能力。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "冲击韧性"},

        # 选择题
        {"question_type": "选择题", "question_text": "下列哪种硬度试验使用金刚石圆锥体压头？(A)布氏硬度 (B)洛氏硬度 (C)维氏硬度 (D)里氏硬度", "correct_answer": "B", "explanation": "洛氏硬度使用金刚石圆锥体（HRA、HRC）或钢球（HRB）作为压头。布氏硬度使用硬质合金球，维氏硬度使用金刚石正四棱锥体。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "布氏硬度与洛氏硬度"},
        {"question_type": "选择题", "question_text": "疲劳断裂的主要特征是什么？(A)有明显的塑性变形 (B)断裂前无明显的塑性变形，是突然发生的 (C)断口呈纤维状 (D)断裂过程缓慢进行", "correct_answer": "B", "explanation": "疲劳断裂的特点是：断裂前无明显塑性变形，突然发生，断口有典型的疲劳源、疲劳裂纹扩展区和瞬断区。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "疲劳强度"},
        {"question_type": "选择题", "question_text": "测量薄件或表面硬化层的硬度应采用：(A)布氏硬度 (B)洛氏硬度C标尺 (C)洛氏硬度A标尺 (D)维氏硬度", "correct_answer": "D", "explanation": "维氏硬度适用于测量薄件、表面硬化层、镀层等，因为其压痕小且清晰，载荷可调范围大。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "硬度与硬度试验"},
        {"question_type": "选择题", "question_text": "材料的疲劳极限σ-1表示：(A)材料在10^5次循环下的强度 (B)材料在10^7次循环下不发生断裂的最大应力 (C)材料的屈服强度 (D)材料的抗拉强度", "correct_answer": "B", "explanation": "疲劳极限σ-1是指材料经受无限多次（钢铁材料取10^7次）应力循环而不发生断裂的最大应力。", "chapter": "第1章 工程材料力学性能", "knowledge_point": "疲劳强度"},

        # ===== 第2章 材料结构与变形 =====
        # 名词解释
        {"question_type": "名词解释", "question_text": "过冷度", "correct_answer": "理论结晶温度(T0)与实际结晶温度(T1)的差值ΔT=T0-T1。冷却速度越大，过冷度越大。", "chapter": "第2章 材料结构与变形", "knowledge_point": "结晶与过冷度"},
        {"question_type": "名词解释", "question_text": "固溶体", "correct_answer": "溶质原子溶入溶剂晶格中而仍保持溶剂晶格类型的一种金属晶体。分为置换固溶体和间隙固溶体两类。", "chapter": "第2章 材料结构与变形", "knowledge_point": "合金的相结构"},
        {"question_type": "名词解释", "question_text": "加工硬化", "correct_answer": "金属在冷变形过程中，随着变形程度的增加，强度和硬度升高、塑性和韧性下降的现象。也称为冷作硬化。", "chapter": "第2章 材料结构与变形", "knowledge_point": "冷加工与热加工"},
        {"question_type": "名词解释", "question_text": "再结晶", "correct_answer": "将冷变形后的金属加热到一定温度后，在变形组织中重新形成无畸变的等轴晶粒，性能恢复到冷变形前状态的过程。再结晶温度T再≈0.4T熔(K)。", "chapter": "第2章 材料结构与变形", "knowledge_point": "回复与再结晶"},
        {"question_type": "名词解释", "question_text": "金属间化合物", "correct_answer": "合金组元间相互作用形成的具有金属特性的化合物。其晶体结构不同于任一组成元素，一般具有高硬度、高熔点、高脆性的特点。", "chapter": "第2章 材料结构与变形", "knowledge_point": "合金的相结构"},

        # 判断题
        {"question_type": "判断题", "question_text": "实际金属的结晶温度与冷却速度有关，冷却速度越大，实际结晶温度越低。", "correct_answer": "对", "explanation": "冷却速度增大，过冷度增大，实际结晶温度降低，这与形核和长大动力学有关。", "chapter": "第2章 材料结构与变形", "knowledge_point": "结晶与过冷度"},
        {"question_type": "判断题", "question_text": "晶粒越细，金属的强度越高，塑性越差。", "correct_answer": "错", "explanation": "细晶强化既提高强度又改善塑性（细晶粒使变形更均匀），是唯一能同时提高强度和塑性的强化方法。", "chapter": "第2章 材料结构与变形", "knowledge_point": "晶体结构基础"},
        {"question_type": "判断题", "question_text": "二元合金的相图中，杠杆定律只能用于两相区计算两相的相对含量。", "correct_answer": "对", "explanation": "杠杆定律适用于二元相图的两相区，用于计算两平衡相的相对质量分数。", "chapter": "第2章 材料结构与变形", "knowledge_point": "二元相图"},
        {"question_type": "判断题", "question_text": "固溶体的硬度通常比纯金属低。", "correct_answer": "错", "explanation": "固溶体的强度和硬度比纯金属高，这是因为溶质原子引起晶格畸变，阻碍位错运动（固溶强化）。", "chapter": "第2章 材料结构与变形", "knowledge_point": "合金的相结构"},
        {"question_type": "判断题", "question_text": "热加工是指在再结晶温度以上进行的塑性变形。", "correct_answer": "对", "explanation": "热加工是在再结晶温度以上进行的变形加工，变形的同时发生再结晶，不产生加工硬化。", "chapter": "第2章 材料结构与变形", "knowledge_point": "冷加工与热加工"},

        # 选择题
        {"question_type": "选择题", "question_text": "在晶体缺陷中，属于点缺陷的是：(A)位错 (B)晶界 (C)空位 (D)亚晶界", "correct_answer": "C", "explanation": "空位是点缺陷（零维）。位错是线缺陷（一维），晶界和亚晶界是面缺陷（二维）。", "chapter": "第2章 材料结构与变形", "knowledge_point": "实际金属的晶体缺陷"},
        {"question_type": "选择题", "question_text": "冷变形金属经再结晶后：(A)形成柱状晶 (B)晶粒细化 (C)形成纤维组织 (D)产生加工硬化", "correct_answer": "B", "explanation": "再结晶后形成新的无畸变等轴晶粒，通常比变形晶粒更细小，消除了加工硬化。", "chapter": "第2章 材料结构与变形", "knowledge_point": "回复与再结晶"},
        {"question_type": "选择题", "question_text": "下列哪种强化方法可以在提高强度的同时改善塑性？(A)加工硬化 (B)固溶强化 (C)细晶强化 (D)第二相强化", "correct_answer": "C", "explanation": "细晶强化是唯一能同时提高强度和塑性的强化方法，因为细晶粒使塑性变形分布更均匀。", "chapter": "第2章 材料结构与变形", "knowledge_point": "金属的塑性变形"},
        {"question_type": "选择题", "question_text": "置换固溶体形成的条件中，正确的是：(A)溶质与溶剂原子半径差越大越好 (B)溶质与溶剂原子半径差不超过15% (C)溶质原子必须比溶剂原子小 (D)溶质与溶剂必须属于同一族", "correct_answer": "B", "explanation": "形成无限置换固溶体的条件包括：原子半径差不超过15%（Hume-Rothery规则）、相同的晶体结构、相近的电负性、相同的原子价。", "chapter": "第2章 材料结构与变形", "knowledge_point": "合金的相结构"},

        # ===== 第3章 铁碳相图与热处理 =====
        # 名词解释
        {"question_type": "名词解释", "question_text": "铁素体", "correct_answer": "碳在α-Fe中的间隙固溶体，用F或α表示。体心立方晶格，最大溶碳量727℃时为0.0218%，室温下仅0.0008%。硬度低(HB80左右)，塑性好。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "名词解释", "question_text": "奥氏体", "correct_answer": "碳在γ-Fe中的间隙固溶体，用A表示。面心立方晶格，最大溶碳量1148℃时为2.11%。具有良好的塑性和较低的变形抗力，是热加工的理想组织。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "名词解释", "question_text": "渗碳体", "correct_answer": "铁与碳形成的金属间化合物Fe3C，含碳量6.69%。硬度极高(约HB800)，脆性大，塑性几乎为零。是碳钢中的强化相。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "名词解释", "question_text": "珠光体", "correct_answer": "铁素体与渗碳体的机械混合物，用P表示。含碳量0.77%，是奥氏体在727℃共析转变的产物。片层状组织，综合力学性能较好。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "名词解释", "question_text": "莱氏体", "correct_answer": "奥氏体与渗碳体的机械混合物，用Ld表示。含碳量4.3%，是铁碳合金在1148℃共晶转变的产物。硬度高但很脆。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "名词解释", "question_text": "马氏体", "correct_answer": "碳在α-Fe中的过饱和间隙固溶体，用M表示。是奥氏体快速冷却（淬火）时的非扩散型转变产物。硬度高，含碳量越高硬度越高。低碳马氏体为板条状，高碳马氏体为片状。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},
        {"question_type": "名词解释", "question_text": "淬透性", "correct_answer": "钢在淬火时获得马氏体的能力，用一定条件下淬火获得马氏体层的深度来表示。主要取决于钢的化学成分（含碳量和合金元素）和奥氏体化条件。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "钢的淬透性"},
        {"question_type": "名词解释", "question_text": "淬硬性", "correct_answer": "钢在淬火后能达到的最高硬度，主要取决于马氏体的含碳量。含碳量越高，淬硬性越好。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "钢的淬透性"},
        {"question_type": "名词解释", "question_text": "回火脆性", "correct_answer": "钢在某些温度范围内回火时，韧性显著下降的现象。第一类回火脆性(250-400℃)不可逆；第二类回火脆性(450-650℃)可逆，与杂质元素晶界偏聚有关。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "名词解释", "question_text": "残余奥氏体", "correct_answer": "淬火冷却到室温时未转变为马氏体的奥氏体。高碳钢和合金钢淬火后残余奥氏体较多，会降低硬度和尺寸稳定性。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},

        # 判断题
        {"question_type": "判断题", "question_text": "亚共析钢淬火加热温度应为Ac3以上30-50℃。", "correct_answer": "对", "explanation": "亚共析钢的淬火加热温度应使组织全部转变为奥氏体（Ac3以上），但不宜过高以避免晶粒粗大。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "判断题", "question_text": "过共析钢的淬火加热温度应为Ac1以上30-50℃。", "correct_answer": "对", "explanation": "过共析钢淬火加热温度选在Ac1以上，使组织为奥氏体+未溶渗碳体，保留渗碳体可提高耐磨性。若加热到Acm以上会使渗碳体全部溶解，导致硬度反而下降。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "判断题", "question_text": "马氏体硬度主要取决于冷却速度。", "correct_answer": "错", "explanation": "马氏体硬度主要取决于其含碳量，含碳量越高，马氏体硬度越高。冷却速度影响马氏体转变的完全程度而非马氏体本身的硬度。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},
        {"question_type": "判断题", "question_text": "钢的回火温度越高，硬度越低，塑性和韧性越高。", "correct_answer": "错", "explanation": "一般趋势如此，但存在回火脆性区：在250-400℃(第一类回火脆性)和450-650℃(第二类回火脆性)韧性会反常下降。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "判断题", "question_text": "退火的目的是降低硬度、消除应力、细化晶粒、为后续热处理做准备。", "correct_answer": "对", "explanation": "退火的四大目的：降低硬度便于切削加工；消除内应力；均匀化学成分细化晶粒；为最终热处理做组织准备。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "退火与正火"},
        {"question_type": "判断题", "question_text": "共析钢的室温平衡组织为珠光体。", "correct_answer": "对", "explanation": "共析钢含碳量0.77%，从奥氏体区缓慢冷却，在727℃发生共析转变A→P(F+Fe3C)，室温组织为珠光体。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "Fe-Fe3C相图"},
        {"question_type": "判断题", "question_text": "钢中的奥氏体在Ms点以下转变为马氏体的过程是扩散型相变。", "correct_answer": "错", "explanation": "马氏体转变是非扩散型相变，转变速度快，铁原子和碳原子都不进行扩散，通过切变方式完成。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},

        # 选择题
        {"question_type": "选择题", "question_text": "Fe-Fe3C相图中，共析转变的产物是：(A)奥氏体 (B)莱氏体 (C)珠光体 (D)贝氏体", "correct_answer": "C", "explanation": "铁碳合金在727℃发生共析转变：A0.77→P(F+Fe3C)，产物为珠光体。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "Fe-Fe3C相图"},
        {"question_type": "选择题", "question_text": "碳钢的淬火工艺中，最常用的冷却介质是：(A)空气 (B)油 (C)水 (D)盐水", "correct_answer": "C", "explanation": "碳钢淬透性差，需要较强烈的冷却才能获得马氏体，水是最常用的淬火介质。合金钢淬透性好，常用油冷。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "选择题", "question_text": "T10钢的淬火加热温度应选在：(A)727℃ (B)Ac1+30~70℃ (C)Accm+30~70℃ (D)Ac3+30~70℃", "correct_answer": "B", "explanation": "T10为过共析钢（含碳量约1.0%），淬火加热温度应在Ac1以上30-70℃，保留部分未溶渗碳体以提高耐磨性。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "选择题", "question_text": "在Fe-Fe3C相图中，碳在γ-Fe中的最大溶解度是：(A)0.0218% (B)0.77% (C)2.11% (D)4.3%", "correct_answer": "C", "explanation": "碳在γ-Fe（奥氏体）中的最大溶解度为2.11%（在1148℃时）。碳在α-Fe（铁素体）中最大溶解度为0.0218%（在727℃时）。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "Fe-Fe3C相图"},
        {"question_type": "选择题", "question_text": "下列哪种热处理工艺不能改变钢的化学成分？(A)渗碳 (B)渗氮 (C)淬火 (D)碳氮共渗", "correct_answer": "C", "explanation": "淬火是单纯的热处理，不改变工件表面的化学成分。渗碳、渗氮、碳氮共渗属于化学热处理，改变表面化学成分。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "化学热处理"},
        {"question_type": "选择题", "question_text": "钢在回火时，随着回火温度的升高：(A)强度升高、塑性升高 (B)强度降低、塑性降低 (C)强度降低、塑性升高 (D)强度升高、塑性降低", "correct_answer": "C", "explanation": "回火温度升高，马氏体分解、碳化物长大，强度硬度下降，塑性和韧性总体趋势升高（除回火脆性区外）。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},

        # ===== 第4章 常用工程材料 =====
        # 名词解释
        {"question_type": "名词解释", "question_text": "合金钢", "correct_answer": "为了改善钢的性能，在碳钢基础上有意加入一种或多种合金元素（如Cr、Ni、Mn、Mo、W、V、Ti等）而制成的钢。", "chapter": "第4章 常用工程材料", "knowledge_point": "合金钢"},
        {"question_type": "名词解释", "question_text": "不锈钢", "correct_answer": "具有抵抗大气、水、酸、碱、盐等介质腐蚀能力的钢。主要含Cr≥10.5%，Cr使钢表面形成致密的Cr2O3钝化膜。", "chapter": "第4章 常用工程材料", "knowledge_point": "不锈钢"},
        {"question_type": "名词解释", "question_text": "高速钢", "correct_answer": "一种高碳高合金工具钢，具有很高的红硬性（在600℃左右仍保持高硬度），用于制造高速切削刀具。典型钢号如W18Cr4V、W6Mo5Cr4V2。", "chapter": "第4章 常用工程材料", "knowledge_point": "工具钢"},

        # 判断题
        {"question_type": "判断题", "question_text": "40Cr钢的淬透性比45钢好。", "correct_answer": "对", "explanation": "Cr是提高淬透性的合金元素，40Cr比45钢多了约1%的Cr，淬透性显著提高。", "chapter": "第4章 常用工程材料", "knowledge_point": "合金钢"},
        {"question_type": "判断题", "question_text": "铸铁可以经过热处理改变其中石墨的形态。", "correct_answer": "错", "explanation": "热处理只能改变铸铁的基体组织，不能改变石墨的形态和分布。石墨的形态主要取决于铸造工艺和化学成分。", "chapter": "第4章 常用工程材料", "knowledge_point": "铸铁"},
        {"question_type": "判断题", "question_text": "奥氏体不锈钢不能通过淬火来强化。", "correct_answer": "对", "explanation": "奥氏体不锈钢在加热和冷却过程中不发生相变，不能通过热处理（淬火）强化。只能通过冷加工（加工硬化）来强化。", "chapter": "第4章 常用工程材料", "knowledge_point": "不锈钢"},
        {"question_type": "判断题", "question_text": "铝合金可以通过时效处理来提高强度。", "correct_answer": "对", "explanation": "铝合金（特别是Al-Cu系等可热处理强化的铝合金）可通过固溶处理+时效（自然时效或人工时效）来显著提高强度。", "chapter": "第4章 常用工程材料", "knowledge_point": "铝合金"},
        {"question_type": "判断题", "question_text": "球墨铸铁的强度高于灰口铸铁的原因是石墨呈球状。", "correct_answer": "对", "explanation": "石墨呈球状时，对基体的割裂作用最小，应力集中效应最弱，因此球墨铸铁的强度和韧性都优于灰口铸铁。", "chapter": "第4章 常用工程材料", "knowledge_point": "铸铁"},

        # 选择题
        {"question_type": "选择题", "question_text": "下列材料中属于铸铁的是：(A)Q235 (B)45钢 (C)HT200 (D)40Cr", "correct_answer": "C", "explanation": "HT200是灰口铸铁牌号（HT表示灰铁，200表示最低抗拉强度200MPa）。Q235、45钢、40Cr均为钢。", "chapter": "第4章 常用工程材料", "knowledge_point": "碳钢分类与牌号"},
        {"question_type": "选择题", "question_text": "高速钢W18Cr4V中，W的主要作用是：(A)提高耐腐蚀性 (B)提高红硬性 (C)提高塑性 (D)改善切削加工性", "correct_answer": "B", "explanation": "W（钨）在高速钢中形成高硬度的碳化物，提高钢的红硬性（高温下保持高硬度的能力），是高速钢最关键的性能。", "chapter": "第4章 常用工程材料", "knowledge_point": "工具钢"},
        {"question_type": "选择题", "question_text": "T10钢中碳的平均含量约为：(A)0.10% (B)1.0% (C)10% (D)0.01%", "correct_answer": "B", "explanation": "T10中'T'表示碳素工具钢，数字10表示平均含碳量为千分之十即1.0%。", "chapter": "第4章 常用工程材料", "knowledge_point": "碳钢分类与牌号"},
        {"question_type": "选择题", "question_text": "生产下列哪种材料不属于有色金属？(A)铝合金 (B)铜合金 (C)碳钢 (D)钛合金", "correct_answer": "C", "explanation": "碳钢是黑色金属（以铁为基），铝合金、铜合金、钛合金属于有色金属。", "chapter": "第4章 常用工程材料", "knowledge_point": "有色金属及其合金"},

        # 简答题
        {"question_type": "简答题", "question_text": "什么是固溶强化？其机理是什么？", "correct_answer": "溶质原子溶入溶剂晶格形成固溶体，使金属强度和硬度升高的现象称为固溶强化。机理：溶质原子引起晶格畸变，阻碍位错运动，从而提高强度和硬度。", "chapter": "第2章 材料结构与变形", "knowledge_point": "合金的相结构"},
        {"question_type": "简答题", "question_text": "什么是细晶强化？为什么细晶粒材料既强又韧？", "correct_answer": "通过细化晶粒来提高材料强度和韧性的方法。原因：晶粒越细，晶界面越大，位错运动阻碍越大，强度越高（Hall-Petch关系）；同时细晶粒使塑性变形更均匀分布，因此塑性也越好。", "chapter": "第2章 材料结构与变形", "knowledge_point": "金属的塑性变形"},
        {"question_type": "简答题", "question_text": "钢的退火目的是什么？", "correct_answer": "(1)降低钢的硬度，便于切削加工；(2)消除残余应力，稳定钢件尺寸，防止变形和开裂；(3)使化学成分均匀，细化晶粒，改善组织，提高钢的力学性能；(4)为最终热处理做组织准备。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "退火与正火"},
        {"question_type": "简答题", "question_text": "钢淬火后为什么要进行回火？钢的性能与回火温度有什么关系？", "correct_answer": "淬火后回火的目的：(1)获得所需的使用组织与性能；(2)稳定组织、稳定尺寸；(3)消除或减少淬火内应力。随着回火温度的升高，钢的强度指标(σb, σs)和硬度下降，塑性指标(δ, ψ)和韧性指标总体趋势提高；但在300-400℃附近韧性出现低谷（第一类回火脆性）。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "简答题", "question_text": "为什么通常碳钢在水中淬火，而合金钢在油中淬火？合金钢在水中淬火有什么问题？", "correct_answer": "碳钢淬透性差，需要强烈的冷却（水冷）才能获得马氏体。合金钢淬透性好，在较缓和的冷却（油冷）下即可获得马氏体。合金钢在水中淬火会因为冷却过快，产生过大的内应力，导致工件变形和开裂。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "简答题", "question_text": "什么是钢的回火脆性？如何避免？", "correct_answer": "随着回火温度的升高，通常强度、硬度下降，塑性、韧性提高。但在某些温度范围内回火，钢的韧性不仅没有提高，反而显著下降，这种脆化现象称为回火脆性。第一类回火脆性(250-400℃)是不可逆的，一般在避免在该温度范围回火。含Cr、Ni、Mn等合金元素的合金钢在450-650℃回火或经高温回火后缓慢冷却通过该温度区间时，会产生第二类回火脆性，是可逆的。防止办法：加速冷却（快冷）通过该温度区间，或加入W、Mo等元素抑制晶界偏聚。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "简答题", "question_text": "亚共析钢、共析钢、过共析钢的淬火加热温度范围分别是什么？为什么？", "correct_answer": "亚共析钢：Ac3+30~70℃，需全部奥氏体化，否则淬火后会出现软点（铁素体）。共析钢和过共析钢：Ac1+30~70℃，保留部分未溶渗碳体以提高耐磨性。过共析钢若加热超过Acm，渗碳体全溶入奥氏体，会使含碳量过高导致马氏体脆性大、残余奥氏体增多、硬度下降。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "淬火与回火"},
        {"question_type": "简答题", "question_text": "为什么过共析钢经正火后可获得比退火更高的强度和硬度？", "correct_answer": "过共析钢退火后组织为网状渗碳体+珠光体，过共析钢正火后由于冷却速度较快，获得的组织更细小，片层间距更小的伪共析组织，因此正火后强度和硬度比退火高。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "退火与正火"},
        {"question_type": "简答题", "question_text": "实际金属晶体中存在哪些晶体缺陷？它们对性能有什么影响？", "correct_answer": "实际金属晶体中存在三大类缺陷：(1)点缺陷：空位、间隙原子、置换原子；(2)线缺陷：位错（刃型位错、螺型位错）；(3)面缺陷：晶界、亚晶界、相界、孪晶界等。点缺陷引起晶格畸变；位错的存在使金属实际强度远低于理论强度（位错运动是塑性变形的微观机制）；晶界越多（晶粒越细），强度越高，塑性也越好。", "chapter": "第2章 材料结构与变形", "knowledge_point": "实际金属的晶体缺陷"},
        {"question_type": "简答题", "question_text": "Fe-C合金中基本相有哪些？基本组织有哪些？", "correct_answer": "基本相：铁素体(F)、渗碳体(Fe3C)、奥氏体(A)。基本组织：铁素体(F)、渗碳体(Fe3C)、奥氏体(A)、珠光体(P)、莱氏体(Ld)。珠光体是F和Fe3C的机械混合物（共析产物），莱氏体是A和Fe3C的机械混合物（共晶产物）。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "简答题", "question_text": "钢中碳含量对钢的硬度、强度、塑性、韧性有什么影响？", "correct_answer": "随着钢中碳含量增加，塑性、韧性下降，硬度升高。当碳含量小于0.9%时，碳含量增加，钢的强度增加。当碳含量大于0.9%时，渗碳体呈网状分布在晶界，使钢的强度随之下降（脆性增大）。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "铁碳合金基本相与组织"},
        {"question_type": "简答题", "question_text": "马氏体有哪些基本特点？低碳马氏体和高碳马氏体有何区别？", "correct_answer": "马氏体是碳在α-Fe中的过饱和间隙固溶体。基本特点：非扩散型相变、快速转变、有表面浮凸、不完全转变（有残余奥氏体）。低碳M为板条状，具有良好的塑性和韧性，较高的断裂韧度和较低的脆性转变温度。高碳M为片状（针状），硬度高但脆性大。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},
        {"question_type": "简答题", "question_text": "钢中残余奥氏体对工件性能有何影响？如何防止？", "correct_answer": "残余奥氏体降低钢的硬度和耐磨性，在使用过程中因残余奥氏体发生转变使工件尺寸发生变化，降低工件的尺寸精度。防止方法：淬火后立即进行冷处理（将工件冷却到室温以下，如-80℃），使残余奥氏体继续转变为马氏体；或通过多次回火使残余奥氏体分解。", "chapter": "第3章 铁碳相图与热处理", "knowledge_point": "马氏体转变"},

        # ===== 第5章 工程材料选择 =====
        {"question_type": "简答题", "question_text": "制造齿轮一般选用什么材料？其热处理工艺路线是怎样的？", "correct_answer": "一般齿轮选用中碳钢（如45钢）或中碳合金钢（如40Cr）。典型工艺路线：下料→锻造→正火→粗加工→调质（淬火+高温回火）→精加工→齿面高频淬火+低温回火→磨削。调质使心部获得良好的综合力学性能，齿面高频淬火使表面获得高硬度。", "chapter": "第5章 工程材料选择", "knowledge_point": "典型零件选材"},
        {"question_type": "简答题", "question_text": "工程材料选材的基本原则是什么？", "correct_answer": "(1)使用性能原则：保证零件在使用过程中安全可靠地工作（足够的强度、硬度、韧性、疲劳强度等）；(2)工艺性能原则：材料应便于加工制造（铸造性、锻造性、焊接性、切削加工性、热处理工艺性）；(3)经济性原则：在满足使用性能和工艺性能的前提下，尽可能降低成本。", "chapter": "第5章 工程材料选择", "knowledge_point": "选材原则与方法"},
        {"question_type": "简答题", "question_text": "零件失效的常见形式有哪些？", "correct_answer": "常见的失效形式有：(1)断裂失效——包括韧性断裂、脆性断裂、疲劳断裂、蠕变断裂等；(2)表面损伤失效——包括磨损（磨粒磨损、粘着磨损）、腐蚀、接触疲劳等；(3)过量变形失效——包括过量弹性变形和过量塑性变形。", "chapter": "第5章 工程材料选择", "knowledge_point": "零件的失效分析"},
    ]


# ── Main ───────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  Engineering Materials Question Import Script")
    print("=" * 60)

    # Verify API key
    if not settings.deepseek_api_key:
        print("[WARN] DeepSeek API key not set. Will use manual questions only.")

    # Create tables
    asyncio.run(async_engine.dispose())

    sync_url = async_engine.url.set(drivername="sqlite+pysqlite")
    sync_engine = create_engine(sync_url, connect_args={"check_same_thread": False})

    with Session(sync_engine) as session:
        # 1. Create subject structure
        print("\n[1] Creating subject structure...")
        subject_id, ch_map, kp_map = create_subject_structure(session)

        # 2. Try regex parsing of extracted documents
        all_questions = []

        extracted_files = [
            '_local/测试/_extracted_learning_guide.txt',
            '_local/测试/_extracted_short_answer.txt',
        ]

        for filepath in extracted_files:
            if os.path.exists(filepath):
                print(f"\n[2] Parsing {os.path.basename(filepath)}...")
                with open(filepath, 'r', encoding='utf-8') as f:
                    text = f.read()
                qs = parse_questions_directly(text)
                all_questions.extend(qs)

        # 3. Use LLM to supplement (if API available)
        if settings.deepseek_api_key:
            print("\n[3] Using LLM to extract additional questions...")
            for filepath in extracted_files:
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        text = f.read()
                    # Process first 15000 chars with LLM (to limit API cost)
                    llm_questions = extract_questions_with_llm(text[:15000])
                    all_questions.extend(llm_questions)

        # 4. Add manually curated questions
        print("\n[4] Adding manually curated questions...")
        manual = get_manual_questions()
        print(f"  Manual questions: {len(manual)}")
        all_questions.extend(manual)

        # 5. Deduplicate
        print(f"\n[5] Deduplicating {len(all_questions)} total questions...")
        seen = set()
        unique = []
        for q in all_questions:
            key = (q.get('question_text', '')[:80] + q.get('question_type', ''))
            if key not in seen:
                seen.add(key)
                unique.append(q)
        print(f"  Unique questions: {len(unique)}")

        # 6. Import into database
        print(f"\n[6] Importing {len(unique)} questions...")
        imported = import_questions(session, unique, subject_id, ch_map, kp_map)

        # 7. Verify
        print(f"\n[7] Verification:")
        total = session.query(Question).filter(Question.subject == 'gongcheng').count()
        print(f"  Total questions for 工程材料学: {total}")

        # Show breakdown
        for qtype in ['选择题', '判断题', '填空题', '简答题', '名词解释']:
            count = session.query(Question).filter(
                Question.subject == 'gongcheng',
                Question.question_type == qtype
            ).count()
            print(f"    {qtype}: {count}")

    sync_engine.dispose()
    print("\n[OK] Import complete!")


if __name__ == "__main__":
    main()

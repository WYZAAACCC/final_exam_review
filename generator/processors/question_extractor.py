import os
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from ..config import MAX_CONCURRENT_LLM_CALLS, QUESTION_TYPES

class QuestionExtractor:
    def __init__(self, llm_client=None):
        self.llm = llm_client
        self._use_llm = llm_client is not None

    def _make_thread_llm(self):
        if not self._use_llm:
            return None
        from ..llm.client import DeepSeekClient
        return DeepSeekClient.create_flash()

    def extract_all(self, classified_docs):
        question_docs = []
        question_docs.extend(classified_docs.get("exercise", []))
        question_docs.extend(classified_docs.get("exam", []))

        all_questions = []

        print(f"[INFO] 从 {len(question_docs)} 个文档中提取题目...")

        max_workers = min(3, max(len(question_docs), 1))

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {}
            for doc in question_docs:
                thread_llm = self._make_thread_llm()
                future = executor.submit(self._extract_from_doc, doc, thread_llm)
                future_map[future] = doc.get('file_name', '')

            for future in as_completed(future_map, timeout=600):
                fname = future_map[future]
                try:
                    questions = future.result(timeout=180)
                    if questions:
                        all_questions.extend(questions)
                        print(f"[OK] 从 {fname} 提取了 {len(questions)} 道题目")
                except TimeoutError:
                    print(f"[WARN] 从 {fname} 提取题目超时")
                except Exception as e:
                    print(f"[ERROR] 从 {fname} 提取题目失败: {e}")

        image_docs = classified_docs.get("image", [])
        for doc in image_docs:
            questions = self._extract_image_questions(doc)
            all_questions.extend(questions)

        print(f"[INFO] 共提取 {len(all_questions)} 道题目")
        all_questions = self._fix_question_types(all_questions)
        return all_questions

    def _extract_from_doc(self, doc, llm=None):
        text = doc.get("text", "")
        if not text or len(text.strip()) < 10:
            return []

        questions = []

        if llm:
            try:
                if len(text) > 15000:
                    chunks = self._split_text_for_questions(text, 12000)
                    for chunk in chunks:
                        try:
                            result = llm.extract_questions(chunk)
                        except Exception as e:
                            print(f"[WARN] LLM题目提取异常: {e}")
                            result = None
                        if result and result.get("questions"):
                            for q in result["questions"]:
                                q["source_file"] = doc.get("file_name", "")
                            questions.extend(result["questions"])
                else:
                    try:
                        result = llm.extract_questions(text)
                    except Exception as e:
                        print(f"[WARN] LLM题目提取异常: {e}")
                        result = None
                    if result and result.get("questions"):
                        for q in result["questions"]:
                            q["source_file"] = doc.get("file_name", "")
                        questions.extend(result["questions"])
            except Exception as e:
                print(f"[WARN] LLM题目提取失败，使用本地提取: {e}")

        if not questions:
            questions = self._local_extract_questions(text, doc.get("file_name", ""))

        return questions

    def _detect_question_type(self, content):
        if not content:
            return "填空题"
        judge_patterns = [
            r'（\s*[\√✓×✗√X×]\s*）',
            r'\(\s*[\√✓×✗√X×]\s*\)',
            r'（\s*对\s*）|（\s*错\s*）',
            r'\(\s*对\s*\)|\(\s*错\s*\)',
            r'判断.*对错',
            r'是否正确',
            r'正确的是',
        ]
        for pattern in judge_patterns:
            if re.search(pattern, content):
                return "判断题"
        if re.search(r'^\s*[（\(]\s*[）\)]\s*', content) or re.search(r'[。；]\s*[（\(]\s*[）\)]', content):
            return "判断题"
        if '____' in content or '___' in content:
            return "填空题"
        if re.search(r'[（\(]\s*[）\)]', content):
            return "判断题"
        return "填空题"

    def _fix_question_types(self, questions):
        fixed = []
        for q in questions:
            content = q.get("content", "")
            current_type = q.get("type", "")

            if current_type == "填空题":
                new_type = self._detect_question_type(content)
                if new_type != current_type:
                    q["type"] = new_type

            if q.get("type") == "判断题":
                split_qs = self._split_judge_questions(q)
                fixed.extend(split_qs)
            elif q.get("type") == "填空题" and len(content) > 300:
                split_qs = self._split_long_questions(q)
                fixed.extend(split_qs)
            else:
                fixed.append(q)

        fixed = self._filter_garbage(fixed)
        return fixed

    def _split_long_questions(self, q):
        content = q.get("content", "")

        if re.search(r'答[：:]\s*', content):
            answer_pos = re.search(r'答[：:]\s*', content)
            if answer_pos.start() < len(content) * 0.3:
                return []

        if re.search(r'答题要点[：:]', content):
            return []

        if re.search(r'\d+[\.\、．]\s*[A-Da-d][\.\、．\s]', content) and len(content) < 100:
            return []

        sentences = re.split(r'[。；\n]', content)
        valid = [s.strip() for s in sentences if len(s.strip()) > 8]
        if len(valid) > 10:
            return []

        if len(content) > 800:
            return []

        return [q]

    def _filter_garbage(self, questions):
        filtered = []
        for q in questions:
            content = q.get("content", "").strip()
            q_type = q.get("type", "")

            if len(content) < 8:
                continue

            if re.match(r'^[\d\.\s]+[A-Da-d][\.\s]+', content):
                continue

            if re.search(r'\d+[\.\、．]\s*[A-Da-d][\.\、．\s]', content) and len(content) < 80:
                continue

            if re.search(r'答[：:]\s*', content) and len(content) > 300:
                answer_pos = re.search(r'答[：:]\s*', content)
                if answer_pos and answer_pos.start() < len(content) * 0.5:
                    continue

            if re.search(r'答题要点[：:]', content):
                continue

            if re.search(r'解\d?[：:]\s*', content) and len(content) > 200:
                continue

            if len(content) > 800 and q_type in ("填空题", "判断题"):
                continue

            filtered.append(q)
        return filtered

    def _split_judge_questions(self, q):
        content = q.get("content", "")

        parts = re.split(r'(?<=[。；])\s*\n\s*(?=[（\(]\s*[）\)])', content)
        if len(parts) <= 1:
            parts = re.split(r'(?<=[。；])\s*(?=[（\(]\s*[）\)])', content)
        if len(parts) <= 1:
            parts = re.split(r'\n\s*(?=[（\(]\s*[）\)])', content)

        if len(parts) <= 1:
            cleaned = self._clean_judge_question(content)
            if cleaned:
                q["content"] = cleaned
                return [q]
            return [q]

        result = []
        for part in parts:
            part = part.strip()
            if not part or len(part) < 4:
                continue
            cleaned = self._clean_judge_question(part)
            if cleaned:
                result.append({
                    "type": "判断题",
                    "content": cleaned,
                    "options": [],
                    "answer": "",
                    "explanation": "",
                    "has_image": q.get("has_image", False),
                    "source_file": q.get("source_file", ""),
                })
        return result if result else [q]

    def _clean_judge_question(self, content):
        content = content.strip()
        content = re.sub(r'^\d+[\.\、．]\s*', '', content)

        content = re.sub(r'\n\s*(对|错|正确|不正确)[。，；.].*$', '', content, flags=re.DOTALL)
        content = re.sub(r'[。；]\s*(对|错|正确|不正确)[。，；.].*$', '', content, flags=re.DOTALL)

        lines = content.split('\n')
        question_lines = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if re.match(r'^(对|错|正确|不正确)[。，；.]', line):
                break
            if re.match(r'^\d+[\.\、．]\s*[（\(]', line):
                if question_lines:
                    break
            question_lines.append(line)

        content = ' '.join(question_lines).strip()
        content = re.sub(r'\s+', ' ', content)

        if not re.search(r'[（\(]\s*[）\)]', content):
            content = content.rstrip('。；') + '（  ）'
        else:
            content = re.sub(r'[（\(]\s*[）\)]', '（  ）', content, count=1)

        content = content.strip()
        if not content.endswith('。') and not content.endswith('（  ）'):
            content = content + '。'

        return content if len(content) >= 6 else ""

    def _local_extract_questions(self, text, source_file=""):
        questions = []

        choice_pattern = re.compile(
            r'(\d+[\.\、．])\s*(.*?(?:（\s*）|\(\s*\)))\s*\n?\s*A[\.\、．]\s*(.+?)\s*\n?\s*B[\.\、．]\s*(.+?)\s*\n?\s*C[\.\、．]\s*(.+?)\s*\n?\s*D[\.\、．]\s*(.+?)(?=\n\s*\d+[\.\、．]|\n\s*[一二三四五六七八九十]|$)',
            re.DOTALL
        )

        for match in choice_pattern.finditer(text):
            q_num = match.group(1).strip()
            q_content = match.group(2).strip()
            opt_a = match.group(3).strip()
            opt_b = match.group(4).strip()
            opt_c = match.group(5).strip()
            opt_d = match.group(6).strip()

            questions.append({
                "type": "选择题",
                "content": q_content,
                "options": [f"A. {opt_a}", f"B. {opt_b}", f"C. {opt_c}", f"D. {opt_d}"],
                "answer": "",
                "explanation": "",
                "has_image": False,
                "source_file": source_file
            })

        fill_pattern = re.compile(
            r'(\d+[\.\、．])\s*(.+?（\s*.{0,20}\s*）.+?|.+\_\_\_.+?)(?=\n\s*\d+[\.\、．]|\n\s*[一二三四五六七八九十]|$)',
            re.DOTALL
        )

        for match in fill_pattern.finditer(text):
            q_content = match.group(2).strip()
            if '____' in q_content or '___' in q_content or '（' in q_content:
                already_found = any(q["content"] == q_content for q in questions)
                if not already_found:
                    q_type = self._detect_question_type(q_content)
                    questions.append({
                        "type": q_type,
                        "content": q_content,
                        "options": [],
                        "answer": "",
                        "explanation": "",
                        "has_image": False,
                        "source_file": source_file
                    })

        essay_pattern = re.compile(
            r'(?:简答|论述|分析|说明|解释|比较|阐述|试述|试分析|试说明|为什么|如何|何为|什么是|简述)[：:]\s*(.+?)(?=\n\s*(?:简答|论述|分析|说明|解释|比较|阐述|试述|试分析|试说明|为什么|如何|何为|什么是|简述)|\n\s*\d+[\.\、．]|\n\s*[一二三四五六七八九十]|$)',
            re.DOTALL
        )

        for match in essay_pattern.finditer(text):
            q_content = match.group(1).strip()
            if len(q_content) > 5:
                already_found = any(q["content"] == q_content for q in questions)
                if not already_found:
                    questions.append({
                        "type": "简答题",
                        "content": q_content,
                        "options": [],
                        "answer": "",
                        "explanation": "",
                        "has_image": False,
                        "source_file": source_file
                    })

        section_pattern = re.compile(
            r'[一二三四五六七八九十]+[\.\、．]\s*(选择题|填空题|简答题|计算题|论述题|分析题|大题)',
        )
        section_matches = list(section_pattern.finditer(text))

        for i, sm in enumerate(section_matches):
            section_type = sm.group(1)
            start = sm.end()
            end = section_matches[i+1].start() if i+1 < len(section_matches) else len(text)
            section_text = text[start:end]

            q_pattern = re.compile(r'(\d+[\.\、．])\s*(.+?)(?=\n\s*\d+[\.\、．]|\Z)', re.DOTALL)
            for qm in q_pattern.finditer(section_text):
                q_content = qm.group(2).strip()
                if len(q_content) > 5:
                    already_found = any(q["content"] == q_content for q in questions)
                    if not already_found:
                        mapped_type = section_type
                        if section_type == "论述题" or section_type == "分析题":
                            mapped_type = "大题"

                        questions.append({
                            "type": mapped_type,
                            "content": q_content,
                            "options": [],
                            "answer": "",
                            "explanation": "",
                            "has_image": False,
                            "source_file": source_file
                        })

        return questions

    def _extract_image_questions(self, doc):
        questions = []
        images = doc.get("images", [])

        for img in images:
            img_path = img.get("path", "")
            if not img_path or not os.path.exists(img_path):
                continue

            description = f"[图片: {img.get('filename', '')}]"

            if self.llm:
                try:
                    llm_desc = self.llm.analyze_image_content(
                        img_path,
                        context=f"这是课程材料中的图片，文件名: {doc.get('file_name', '')}"
                    )
                    if llm_desc:
                        description = llm_desc
                except Exception as e:
                    print(f"[WARN] 图片分析失败: {e}")

            questions.append({
                "type": "图片题",
                "content": description,
                "options": [],
                "answer": "",
                "has_image": True,
                "image_path": img_path,
                "image_filename": img.get("filename", ""),
                "source_file": doc.get("file_name", "")
            })

        return questions

    def classify_questions(self, questions):
        classified = {}
        for qt in QUESTION_TYPES:
            classified[qt] = []

        for q in questions:
            q_type = q.get("type", "")
            matched = False
            for qt in QUESTION_TYPES:
                if qt in q_type or q_type in qt:
                    classified[qt].append(q)
                    matched = True
                    break
            if not matched:
                if "选择" in q_type:
                    classified["选择题"].append(q)
                elif "填空" in q_type:
                    classified["填空题"].append(q)
                elif "简答" in q_type or "计算" in q_type:
                    classified["简答题"].append(q)
                elif "图片" in q_type:
                    classified["简答题"].append(q)
                else:
                    classified["大题"].append(q)

        for qt in QUESTION_TYPES:
            print(f"  {qt}: {len(classified[qt])} 道")

        return classified

    def _split_text_for_questions(self, text, max_length):
        chunks = []
        while len(text) > max_length:
            split_pos = text.rfind("\n", 0, max_length)
            if split_pos == -1:
                split_pos = max_length
            chunks.append(text[:split_pos])
            text = text[split_pos:]
        if text:
            chunks.append(text)
        return chunks

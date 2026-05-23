import os
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from ..config import MAX_CONCURRENT_LLM_CALLS

class ContentOrganizer:
    def __init__(self, llm_client=None):
        self.llm = llm_client
        self._use_llm = llm_client is not None

    def _make_thread_llm(self):
        if not self._use_llm:
            return None
        from ..llm.client import DeepSeekClient
        return DeepSeekClient.create_pro()

    def organize(self, classified_docs, subject_name=""):
        courseware = classified_docs.get("courseware", [])
        summary = classified_docs.get("summary", [])

        chapter_map = {}

        for doc in courseware:
            chapter_info = doc.get("chapter_info")
            if chapter_info:
                chapter_num = chapter_info.get("chapter_number", 0)
                sub_number = chapter_info.get("sub_number", 0)
            else:
                chapter_num = self._infer_chapter_number(doc, len(chapter_map) + 1)
                sub_number = 0

            chapter_title = self._extract_chapter_title(doc)

            if chapter_num not in chapter_map:
                chapter_map[chapter_num] = {
                    "chapter_number": chapter_num,
                    "chapter_title": chapter_title,
                    "source_file": doc.get("file_name", ""),
                    "raw_text": doc.get("text", ""),
                    "images": doc.get("images", []),
                    "organized_content": "",
                    "questions": [],
                    "summary_docs": [],
                    "sub_sections": [],
                    "_all_titles": [chapter_title]
                }
            else:
                existing = chapter_map[chapter_num]
                existing["raw_text"] += "\n\n" + doc.get("text", "")
                existing["images"].extend(doc.get("images", []))
                existing["_all_titles"].append(chapter_title)

            if sub_number > 0:
                chapter_map[chapter_num]["sub_sections"].append({
                    "sub_number": sub_number,
                    "title": chapter_title,
                    "source_file": doc.get("file_name", ""),
                    "text": doc.get("text", ""),
                    "images": doc.get("images", [])
                })

        for doc in summary:
            matched_chapter = self._match_summary_to_chapter(doc, list(chapter_map.values()))
            if matched_chapter is not None and matched_chapter in chapter_map:
                chapter_map[matched_chapter]["summary_docs"].append(doc)
            else:
                best_ch = self._find_best_matching_chapter(doc, chapter_map)
                if best_ch is not None:
                    chapter_map[best_ch]["summary_docs"].append(doc)
                else:
                    ch_num = max(chapter_map.keys(), default=0) + 1
                    chapter_map[ch_num] = {
                        "chapter_number": ch_num,
                        "chapter_title": os.path.splitext(doc.get("file_name", ""))[0],
                        "source_file": doc.get("file_name", ""),
                        "raw_text": doc.get("text", ""),
                        "images": doc.get("images", []),
                        "organized_content": "",
                        "questions": [],
                        "summary_docs": [doc],
                        "sub_sections": []
                    }

        for ch_num in chapter_map:
            ch = chapter_map[ch_num]
            all_titles = ch.pop("_all_titles", [])
            if all_titles:
                ch["chapter_title"] = self._pick_best_title(all_titles, ch_num)

        chapters = sorted(chapter_map.values(), key=lambda x: x["chapter_number"])

        print(f"[INFO] 共识别 {len(chapters)} 个章节")
        for ch in chapters:
            sub_count = len(ch.get("sub_sections", []))
            sub_info = f" (含{sub_count}个小节)" if sub_count > 1 else ""
            print(f"  第{ch['chapter_number']}章: {ch['chapter_title']}{sub_info} (来源: {ch['source_file']})")

        return chapters

    def process_chapters(self, chapters, subject_name=""):
        print(f"[INFO] 开始处理 {len(chapters)} 个章节的内容...")

        with ThreadPoolExecutor(max_workers=min(MAX_CONCURRENT_LLM_CALLS, len(chapters))) as executor:
            future_map = {}
            for chapter in chapters:
                thread_llm = self._make_thread_llm()
                future = executor.submit(
                    self._process_single_chapter, chapter, subject_name, thread_llm
                )
                future_map[future] = chapter["chapter_number"]

            for future in as_completed(future_map, timeout=600):
                ch_num = future_map[future]
                try:
                    result = future.result(timeout=120)
                    for chapter in chapters:
                        if chapter["chapter_number"] == ch_num:
                            chapter["organized_content"] = result
                            break
                    print(f"[OK] 第{ch_num}章内容梳理完成")
                except Exception as e:
                    print(f"[ERROR] 第{ch_num}章处理失败: {e}")
                    for chapter in chapters:
                        if chapter["chapter_number"] == ch_num:
                            chapter["organized_content"] = chapter["raw_text"]
                            break

        return chapters

    def _process_single_chapter(self, chapter, subject_name, llm=None):
        raw_text = chapter["raw_text"]

        if not raw_text or len(raw_text.strip()) < 10:
            return "（本章内容为空或过少）"

        for summary_doc in chapter.get("summary_docs", []):
            raw_text += "\n\n" + summary_doc.get("text", "")

        if not llm:
            return self._format_raw_text(raw_text, chapter["chapter_title"])

        if len(raw_text) > 12000:
            chunks = self._split_text(raw_text, 10000)
            organized_parts = []
            for i, chunk in enumerate(chunks):
                part_title = f"{chapter['chapter_title']} (第{i+1}部分/{len(chunks)}部分)"
                try:
                    result = llm.organize_chapter(part_title, chunk, subject_name)
                except Exception as e:
                    print(f"[WARN] 第{i+1}部分LLM调用异常: {e}")
                    result = None
                if result:
                    organized_parts.append(result)
                else:
                    organized_parts.append(self._format_raw_text(chunk, part_title))
            result = "\n\n".join(organized_parts)
            return result if result.strip() else self._format_raw_text(raw_text, chapter["chapter_title"])
        else:
            try:
                result = llm.organize_chapter(
                    chapter["chapter_title"], raw_text, subject_name
                )
            except Exception as e:
                print(f"[WARN] LLM调用异常: {e}")
                result = None
            return result if result else self._format_raw_text(raw_text, chapter["chapter_title"])

    def _format_raw_text(self, raw_text, title=""):
        lines = [f"## {title}\n"] if title else []
        for line in raw_text.split("\n"):
            line = line.strip()
            if line.startswith("---"):
                continue
            if line:
                lines.append(line)
        return "\n\n".join(lines)

    def insert_questions(self, chapters, all_questions):
        print(f"[INFO] 将 {len(all_questions)} 道题目匹配到各章节...")

        for chapter in chapters:
            if not all_questions:
                continue

            matched = self.llm.match_questions_to_chapter(
                chapter["chapter_title"],
                chapter.get("organized_content", chapter.get("raw_text", "")),
                all_questions
            )
            chapter["questions"] = matched

            remaining_questions = [q for q in all_questions if q not in matched]
            all_questions = remaining_questions

        for chapter in chapters:
            if not chapter.get("questions"):
                print(f"[INFO] 第{chapter['chapter_number']}章无匹配题目，生成例题...")
                content_for_gen = chapter.get("organized_content") or chapter.get("raw_text") or ""
                generated = self.llm.generate_example_questions(
                    chapter["chapter_title"],
                    content_for_gen[:2000] if content_for_gen else "",
                    subject_name="工程材料",
                    count=3
                )
                if generated and generated.get("questions"):
                    chapter["questions"] = generated["questions"]

        return chapters

    def _extract_chapter_title(self, doc):
        file_name = doc.get("file_name", "")
        name_without_ext = os.path.splitext(file_name)[0]

        match = re.search(r"第\d+章\s*(.+?)(?:\.|$)", file_name)
        if match:
            title = match.group(1).strip()
            title = re.sub(r'^[-_\d]+', '', title).strip()
            if title:
                return title

        match = re.search(r"第\d+[-_](.+?)(?:\.|$)", file_name)
        if match:
            title = match.group(1).strip()
            title = re.sub(r'^[-_\d]+', '', title).strip()
            if title:
                return title

        return name_without_ext

    def _pick_best_title(self, titles, chapter_num):
        chapter_names = {
            1: "工程材料力学性能",
            2: "材料结构与变形",
            3: "铁碳相图与热处理",
            4: "常用工程材料",
            5: "工程材料选择",
        }
        if chapter_num in chapter_names:
            return chapter_names[chapter_num]

        scored = []
        for title in titles:
            score = 0
            if "总结" in title or "复习" in title:
                score -= 2
            if re.match(r'^\d', title):
                score -= 3
            if len(title) >= 4:
                score += 2
            if "材料" in title or "性能" in title or "结构" in title:
                score += 1
            scored.append((score, title))

        scored.sort(key=lambda x: -x[0])
        return scored[0][1] if scored else titles[0]

    def _infer_chapter_number(self, doc, fallback):
        text = doc.get("text", "")[:200]
        match = re.search(r"第(\d+)章", text)
        if match:
            return int(match.group(1))
        return fallback

    def _match_summary_to_chapter(self, summary_doc, chapters):
        summary_name = summary_doc.get("file_name", "").lower()
        summary_text = summary_doc.get("text", "")[:500].lower()

        for chapter in chapters:
            ch_num = chapter.get("chapter_number", 0)
            title = chapter.get("chapter_title", "").lower()
            if title and title in summary_name:
                return ch_num
            if title and title in summary_text:
                return ch_num
            if f"第{ch_num}章" in summary_name:
                return ch_num

        return None

    def _find_best_matching_chapter(self, doc, chapter_map):
        file_name = doc.get("file_name", "").lower()
        text = doc.get("text", "")[:500].lower()
        combined = file_name + " " + text

        chapter_keywords = {
            1: ["力学性能", "强度", "硬度", "塑性", "韧性"],
            2: ["结构", "变形", "晶体", "位错", "晶格"],
            3: ["铁碳", "相图", "热处理", "c曲线", "淬火", "回火", "退火", "正火"],
            4: ["钢", "合金", "铸铁", "铜", "铝", "有色", "塑料", "橡胶", "牌号"],
            5: ["选材", "材料选择", "失效", "疲劳"],
        }

        best_ch = None
        best_score = 0
        for ch_num in chapter_map:
            keywords = chapter_keywords.get(ch_num, [])
            score = sum(1 for kw in keywords if kw in combined)
            if score > best_score:
                best_score = score
                best_ch = ch_num

        return best_ch if best_score >= 1 else None

    def _split_text(self, text, max_length):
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

import os
import re
from ..config import COURSEWARE_KEYWORDS, EXERCISE_KEYWORDS, EXAM_KEYWORDS, SUMMARY_KEYWORDS, IMAGE_KEYWORDS

class DocClassifier:
    CATEGORIES = ["courseware", "exercise", "exam", "summary", "image", "other"]

    CHAPTER_MAP = {
        1: ["力学性能", "强度", "硬度", "塑性", "韧性"],
        2: ["结构", "变形", "晶体", "位错", "晶格"],
        3: ["铁碳", "相图", "热处理", "c曲线", "淬火", "回火", "退火", "正火"],
        4: ["钢", "合金", "铸铁", "铜", "铝", "有色", "塑料", "橡胶"],
        5: ["选材", "材料选择", "失效", "疲劳"],
    }

    def classify(self, file_result):
        file_name = file_result.get("file_name", "").lower()
        text = file_result.get("text", "").lower()[:500]

        scores = {
            "courseware": 0,
            "exercise": 0,
            "exam": 0,
            "summary": 0,
            "image": 0,
        }

        for kw in COURSEWARE_KEYWORDS:
            if kw in file_name:
                scores["courseware"] += 2
            if kw in text:
                scores["courseware"] += 1

        for kw in EXERCISE_KEYWORDS:
            if kw in file_name:
                scores["exercise"] += 2
            if kw in text:
                scores["exercise"] += 1

        for kw in EXAM_KEYWORDS:
            if kw in file_name:
                scores["exam"] += 2
            if kw in text:
                scores["exam"] += 1

        for kw in SUMMARY_KEYWORDS:
            if kw in file_name:
                scores["summary"] += 2
            if kw in text:
                scores["summary"] += 1

        for kw in IMAGE_KEYWORDS:
            if kw in file_name:
                scores["image"] += 2

        if file_result.get("type") == "image":
            scores["image"] += 5

        chapter_info = self._extract_chapter_info(file_name)
        if chapter_info:
            scores["courseware"] += 5

        max_category = max(scores, key=scores.get)
        if scores[max_category] == 0:
            max_category = "other"

        return {
            "category": max_category,
            "scores": scores,
            "chapter_info": chapter_info
        }

    def _extract_chapter_info(self, file_name):
        patterns = [
            r"第(\d+)章[-_]?\d*",
            r"第(\d+)章",
            r"第(\d+)讲",
            r"chapter\s*(\d+)",
            r"Lecture\s*(\d+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, file_name, re.IGNORECASE)
            if match:
                chapter_num = int(match.group(1))
                sub_match = re.search(r"第\d+章[-_](\d+)", file_name)
                sub_number = int(sub_match.group(1)) if sub_match else 0
                return {"chapter_number": chapter_num, "sub_number": sub_number}

        return None

    def _guess_chapter_from_content(self, file_name, text):
        combined = (file_name + " " + text[:500]).lower()
        best_chapter = 0
        best_score = 0
        for ch_num, keywords in self.CHAPTER_MAP.items():
            score = sum(1 for kw in keywords if kw in combined)
            if score > best_score:
                best_score = score
                best_chapter = ch_num
        if best_score >= 1:
            return {"chapter_number": best_chapter, "sub_number": 0}
        return None

    def classify_all(self, parsed_results):
        classified = {
            "courseware": [],
            "exercise": [],
            "exam": [],
            "summary": [],
            "image": [],
            "other": []
        }

        for result in parsed_results:
            classification = self.classify(result)
            category = classification["category"]
            result["category"] = category
            result["chapter_info"] = classification["chapter_info"]
            classified[category].append(result)

        classified["courseware"].sort(
            key=lambda x: (
                x.get("chapter_info", {}).get("chapter_number", 999) if x.get("chapter_info") else 999,
                x.get("chapter_info", {}).get("sub_number", 0) if x.get("chapter_info") else 0
            )
        )

        self._merge_summaries_into_courseware(classified)

        return classified

    def _merge_summaries_into_courseware(self, classified):
        summary_docs = classified.get("summary", [])
        if not summary_docs:
            return

        courseware_chapters = {}
        for doc in classified["courseware"]:
            ch_info = doc.get("chapter_info")
            if ch_info:
                ch_num = ch_info["chapter_number"]
                if ch_num not in courseware_chapters:
                    courseware_chapters[ch_num] = []
                courseware_chapters[ch_num].append(doc)

        merged = []
        remaining = []

        for doc in summary_docs:
            ch_info = doc.get("chapter_info")
            if ch_info:
                ch_num = ch_info["chapter_number"]
                if ch_num in courseware_chapters:
                    for cw_doc in courseware_chapters[ch_num]:
                        cw_doc.setdefault("summary_docs", []).append(doc)
                    merged.append(doc)
                    continue

            guessed = self._guess_chapter_from_content(
                doc.get("file_name", ""), doc.get("text", "")
            )
            if guessed and guessed["chapter_number"] in courseware_chapters:
                ch_num = guessed["chapter_number"]
                for cw_doc in courseware_chapters[ch_num]:
                    cw_doc.setdefault("summary_docs", []).append(doc)
                merged.append(doc)
            else:
                remaining.append(doc)

        classified["summary"] = remaining

        print(f"[INFO] 合并了 {len(merged)} 个总结/复习文档到对应章节，"
              f"剩余 {len(remaining)} 个未匹配")

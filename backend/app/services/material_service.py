"""Material generation service - integrates the document parsing pipeline."""
import os
import json
import asyncio
from pathlib import Path
from datetime import datetime


class MaterialGenerator:
    """Generates review materials from course documents."""

    SUPPORTED_EXTENSIONS = {".ppt", ".pptx", ".pdf", ".doc", ".docx", ".jpg", ".png"}

    QUESTION_TYPES = ["选择题", "填空题", "判断题", "简答题", "计算题", "大题"]

    CHAPTER_KEYWORDS = {
        "default": {
            1: ["基本概念", "概论", "绪论", "基础", "概述"],
            2: ["原理", "理论", "结构", "组成"],
            3: ["方法", "技术", "工艺", "过程"],
            4: ["应用", "材料", "产品", "系统"],
            5: ["发展", "趋势", "展望", "前沿"],
        }
    }

    def classify_document(self, filename: str) -> str:
        """Classify document by filename: courseware, exercise, exam, summary."""
        name_lower = filename.lower()
        if any(kw in name_lower for kw in ["习题", "练习", "题库", "exercise"]):
            return "exercise"
        if any(kw in name_lower for kw in ["期末", "考试", "试题", "试卷", "真题", "exam"]):
            return "exam"
        if any(kw in name_lower for kw in ["总结", "复习", "大纲", "提纲", "summary"]):
            return "summary"
        return "courseware"

    def infer_subject_from_files(self, files: list[str]) -> str:
        """Infer subject name from file names."""
        keywords = set()
        for f in files:
            basename = os.path.splitext(os.path.basename(f))[0]
            for part in basename.replace("_", " ").replace("-", " ").split():
                if len(part) >= 2 and not part.isdigit():
                    keywords.add(part)
        return "课程" if not keywords else list(keywords)[0]

    def extract_chapter_number(self, filename: str) -> int:
        """Extract chapter number from filename."""
        import re
        patterns = [
            r'第\s*(\d+)\s*章',
            r'[Cc]hapter\s*(\d+)',
            r'ch(\d+)',
            r'第\s*(\d+)\s*[节讲]',
        ]
        for pattern in patterns:
            match = re.search(pattern, filename)
            if match:
                return int(match.group(1))
        return 0

    async def generate_from_directory(
        self,
        input_dir: str,
        output_dir: str,
        subject_name: str = "",
        use_llm: bool = True,
        level: str = "intermediate",
        focus_weak_points: bool = False,
        weak_points: list[str] | None = None,
    ) -> dict:
        """Generate review materials from a directory of course files."""
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

        os.makedirs(output_dir, exist_ok=True)

        # Scan files
        files = []
        for root, dirs, filenames in os.walk(input_dir):
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                if ext in self.SUPPORTED_EXTENSIONS:
                    files.append(os.path.join(root, fn))

        if not files:
            return {"error": "No supported files found", "files_found": 0}

        if not subject_name:
            subject_name = self.infer_subject_from_files(files)

        # Parse documents (use existing parsers)
        parsed = await self._parse_documents(files, output_dir)

        # Classify
        classified = self._classify_documents(parsed)

        # Organize by chapter
        chapters = []
        if use_llm:
            chapters = await self._organize_with_llm(classified, subject_name, level, focus_weak_points, weak_points or [])
        else:
            chapters = self._organize_local(classified, focus_weak_points, weak_points or [])

        # Generate markdown
        md_content = self._generate_markdown(subject_name, chapters, level, focus_weak_points)
        md_path = os.path.join(output_dir, f"{subject_name}_复习笔记.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        return {
            "subject": subject_name,
            "files_parsed": len(parsed),
            "chapters": len(chapters),
            "output_md": md_path,
            "chapters_data": chapters,
        }

    async def _parse_documents(self, files: list[str], output_dir: str) -> list[dict]:
        """Parse documents using existing parsers."""
        parsed = []
        image_dir = os.path.join(output_dir, "images")
        os.makedirs(image_dir, exist_ok=True)

        for filepath in files:
            ext = os.path.splitext(filepath)[1].lower()
            try:
                if ext in (".docx", ".doc"):
                    from app.parsing.docx_parser import DocxParser
                    parser = DocxParser()
                    result = parser.parse(filepath, image_dir)
                elif ext in (".pptx", ".ppt"):
                    from app.parsing.pptx_parser import PptxParser
                    parser = PptxParser()
                    result = parser.parse(filepath, image_dir)
                elif ext == ".pdf":
                    from app.parsing.pdf_parser import PDFParser
                    parser = PDFParser()
                    result = parser.parse(filepath)
                    result["file_name"] = os.path.basename(filepath)
                    result["type"] = "pdf"
                else:
                    continue

                result["file_path"] = filepath
                result["file_name"] = os.path.basename(filepath)
                parsed.append(result)
            except Exception as e:
                parsed.append({
                    "file_name": os.path.basename(filepath),
                    "file_path": filepath,
                    "type": ext,
                    "text": f"[解析失败: {e}]",
                    "error": str(e),
                })
        return parsed

    def _classify_documents(self, parsed: list[dict]) -> dict:
        """Classify documents by type."""
        classified = {
            "courseware": [],
            "exercise": [],
            "exam": [],
            "summary": [],
            "other": [],
        }
        for doc in parsed:
            category = self.classify_document(doc.get("file_name", ""))
            if category in classified:
                classified[category].append(doc)
            else:
                classified["other"].append(doc)
        return classified

    async def _organize_with_llm(self, classified: dict, subject_name: str, level: str = "intermediate", focus_weak_points: bool = False, weak_points: list[str] | None = None) -> list[dict]:
        """Organize content using LLM with tiered prompts based on difficulty level."""
        from openai import AsyncOpenAI
        from config.deepseek_config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

        chapters = []
        all_docs = (
            classified.get("courseware", []) +
            classified.get("summary", []) +
            classified.get("exercise", []) +
            classified.get("exam", [])
        )

        # Group by chapter number
        chapter_groups = {}
        for doc in all_docs:
            ch_num = self.extract_chapter_number(doc.get("file_name", ""))
            if ch_num == 0:
                ch_num = max(chapter_groups.keys(), default=0) + 1 if chapter_groups else 1
            chapter_groups.setdefault(ch_num, []).append(doc)

        if DEEPSEEK_API_KEY:
            client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
            for ch_num in sorted(chapter_groups.keys()):
                docs = chapter_groups[ch_num]
                combined_text = "\n\n".join(
                    d.get("text", "")[:15000] for d in docs
                )

                title = self._infer_chapter_title(docs, ch_num)
                summary = await self._llm_summarize_tiered(
                    client, DEEPSEEK_MODEL, combined_text, subject_name, title,
                    level=level,
                    focus_weak_points=focus_weak_points,
                    weak_points=weak_points or [],
                )

                chapters.append({
                    "chapter_number": ch_num,
                    "chapter_title": title,
                    "summary": summary,
                    "raw_text": combined_text[:20000],
                    "documents": [d.get("file_name", "") for d in docs],
                    "level": level,
                })
        else:
            for ch_num in sorted(chapter_groups.keys()):
                docs = chapter_groups[ch_num]
                title = self._infer_chapter_title(docs, ch_num)
                chapters.append({
                    "chapter_number": ch_num,
                    "chapter_title": title,
                    "summary": "",
                    "raw_text": "\n\n".join(d.get("text", "")[:15000] for d in docs),
                    "documents": [d.get("file_name", "") for d in docs],
                    "level": level,
                })

        return chapters

    def _organize_local(self, classified: dict, focus_weak_points: bool = False, weak_points: list[str] | None = None) -> list[dict]:
        """Organize without LLM."""
        chapters = []
        all_docs = (
            classified.get("courseware", []) +
            classified.get("summary", []) +
            classified.get("exercise", []) +
            classified.get("exam", [])
        )
        chapter_groups = {}
        for doc in all_docs:
            ch_num = self.extract_chapter_number(doc.get("file_name", ""))
            if ch_num == 0:
                ch_num = max(chapter_groups.keys(), default=0) + 1 if chapter_groups else 1
            chapter_groups.setdefault(ch_num, []).append(doc)

        for ch_num in sorted(chapter_groups.keys()):
            docs = chapter_groups[ch_num]
            chapters.append({
                "chapter_number": ch_num,
                "chapter_title": self._infer_chapter_title(docs, ch_num),
                "summary": "",
                "raw_text": "\n\n".join(d.get("text", "")[:5000] for d in docs),
                "documents": [d.get("file_name", "") for d in docs],
            })
        return chapters

    TIER_PROMPTS = {
        "beginner": {
            "system": "你是耐心的入门导师，专门为零基础学生讲解知识。用最简单的语言、生活中的例子来解释抽象概念。遵循「概念引入→具体例子→知识要点→基础练习」的教学顺序。每个章节都给出完整的学习路径，让学生从零开始逐步掌握。",
            "template": """请为{subject_name}课程的"{chapter_title}"章节生成零基础入门教程。

课件原文：
{text}

要求：
1. 用通俗易懂的语言讲解核心概念（像给第一次接触这门课的学生讲）
2. 每个重要概念配一个生活化的例子帮助理解
3. 列出本章必须掌握的5-10个基础知识要点
4. 给出2-3道基础练习题（附答案和解析）
5. 总结本章学习路径和学习建议
{focus_section}
输出格式：Markdown，层次分明。""",
        },
        "intermediate": {
            "system": "你是考前复习助手，帮助学生串联知识点、掌握核心考点。输出结构清晰的复习笔记，重点突出考试高频内容。",
            "template": """请为{subject_name}课程的"{chapter_title}"章节生成考前复习笔记。

课件原文：
{text}

要求：
1. 提炼本章核心考点（3-6个）
2. 用表格对比易混淆的概念和公式
3. 总结常见考试题型和解题思路
4. 列出本章知识框架（用思维导图式缩进结构）
5. 标注高频考点（★标记重要程度）
{focus_section}
输出格式：Markdown，条理清晰便于复习。""",
        },
        "advanced": {
            "system": "你是考前冲刺教练，聚焦考试难点、高频易错点、解题技巧和出题陷阱。输出精炼的冲刺笔记，用表格和对比突出关键区别。",
            "template": """请为{subject_name}课程的"{chapter_title}"章节生成考前冲刺笔记。

课件原文：
{text}

要求：
1. 列出本章TOP5难点和攻克方法
2. 总结3-5个考试常见陷阱（学生最容易错的地方）
3. 快速解题技巧和公式速记
4. 高频考点速查表（知识点→考察方式→得分要点）
5. 考前最后一分钟检查清单
{focus_section}
输出格式：Markdown，精炼、速查导向，适合考前快速浏览。""",
        },
    }

    async def _llm_summarize_tiered(self, client, model, text, subject_name, chapter_title, level="intermediate", focus_weak_points=False, weak_points=None):
        """Use LLM to summarize chapter content with tiered prompts."""
        tier = self.TIER_PROMPTS.get(level, self.TIER_PROMPTS["intermediate"])

        focus_section = ""
        if focus_weak_points and weak_points:
            wp_list = "\n".join(f"- ⚠️ {wp}" for wp in weak_points[:10])
            focus_section = f"""
特别注意：以下知识点是该学生的薄弱环节，请在笔记中用 ⚠️ 重点攻克 标记并在相关内容处详细讲解：
{wp_list}
"""

        prompt = tier["template"].format(
            subject_name=subject_name,
            chapter_title=chapter_title,
            text=text[:20000],
            focus_section=focus_section,
        )

        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": tier["system"]},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=8000,
            )
            return response.choices[0].message.content
        except Exception:
            return ""

    async def _llm_summarize(self, client, model, text, subject_name, chapter_title) -> str:
        """Use LLM to summarize chapter content (kept for backward compatibility)."""
        return await self._llm_summarize_tiered(client, model, text, subject_name, chapter_title, "intermediate")

    def _infer_chapter_title(self, docs: list[dict], ch_num: int) -> str:
        """Infer chapter title from documents."""
        for doc in docs:
            text = doc.get("text", "")
            if text and len(text) > 10:
                first_line = text.strip().split("\n")[0]
                if len(first_line) < 50 and first_line:
                    return first_line.strip("-_ #")
        return f"第{ch_num}章"

    LEVEL_LABELS = {
        "beginner": "零基础入门",
        "intermediate": "核心复习",
        "advanced": "冲刺提升",
    }

    def _generate_markdown(self, subject_name: str, chapters: list[dict], level: str = "intermediate", focus_weak_points: bool = False) -> str:
        """Generate markdown review document with level-appropriate structure."""
        level_label = self.LEVEL_LABELS.get(level, "核心复习")
        lines = [
            f"# {subject_name} 期末复习笔记",
            "",
            f"> **难度等级：{level_label}**",
            f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        ]

        if focus_weak_points:
            lines.append("> ⚠️ **薄弱点攻坚模式** — 已重点标注需加强的知识点")

        lines.extend([
            "",
            "---",
            "",
            "## 目录",
            "",
        ])

        for ch in chapters:
            lines.append(f"- [第{ch['chapter_number']}章 {ch['chapter_title']}]")
        lines.append("")

        # Level-specific introduction
        if level == "beginner":
            lines.extend([
                "> 📘 **使用说明**：本笔记为零基础同学设计，从最基本的概念讲起，循序渐进。",
                "> 建议按照章节顺序学习，先理解概念再看例题，最后做练习题巩固。",
                "",
            ])
        elif level == "advanced":
            lines.extend([
                "> 📕 **使用说明**：本笔记为冲刺阶段设计，聚焦难点和易错点。",
                "> 建议先过一遍速查表，重点攻克标注的薄弱环节，考前用检查清单自测。",
                "",
            ])

        for ch in chapters:
            ch_title = f"## 第{ch['chapter_number']}章 {ch['chapter_title']}"
            if focus_weak_points and any(
                wp in ch.get("summary", "") + ch.get("raw_text", "")
                for wp in (ch.get("_weak_points", []))
            ):
                ch_title += " ⚠️"
            lines.append(ch_title)
            lines.append("")
            if ch.get("summary"):
                lines.append(ch["summary"])
            lines.append("")
            lines.append("---")
            lines.append("")

        return "\n".join(lines)

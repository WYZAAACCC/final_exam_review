import os
import re

class MdGenerator:
    TYPO_FIXES = {
        '晶只界': '晶界', '回炎': '回火', '奥氏休': '奥氏体',
        '固溶休': '固溶体', '基休': '基体', '人布': '分布',
        '石黑': '石墨', '休心': '体心', '普通话结构钢': '普通结构钢',
        '淬火：：': '淬火：', '表面淬火：：': '表面淬火：',
        '搞疲劳': '抗疲劳', '残作': '残余',
    }

    def __init__(self, output_dir, image_dir_name="images"):
        self.output_dir = output_dir
        self.image_dir_name = image_dir_name
        os.makedirs(output_dir, exist_ok=True)

    def generate(self, subject_name, chapters, classified_questions=None):
        md_lines = []
        md_lines.append(f"# {subject_name} 期末速记手册\n\n")
        md_lines.append("> 精炼速记版 - 直击考点 - 快速通关\n\n---\n\n")

        md_lines.append("## 知识导图\n\n")
        for chapter in chapters:
            ch_num = chapter.get("chapter_number", 0)
            ch_title = chapter.get("chapter_title", "")
            anchor = f"第{ch_num}章-{self._anchor(ch_title)}"
            md_lines.append(f"- [第{ch_num}章 {ch_title}](#{anchor})\n")

            content = chapter.get("organized_content", "")
            sub_sections = re.findall(r'^### (.+)$', content, re.MULTILINE)
            for ss in sub_sections[:6]:
                ss_anchor = self._anchor(ss)
                md_lines.append(f"  - [{ss}](#{ss_anchor})\n")

        md_lines.append("\n---\n\n")

        for chapter in chapters:
            ch_num = chapter.get("chapter_number", 0)
            ch_title = chapter.get("chapter_title", "")
            md_lines.append(f"\n# 第{ch_num}章 {ch_title}\n\n")

            content = chapter.get("organized_content", "")
            if content:
                content = self._process_images_in_content(content, chapter.get("images", []))
                content = self._strip_emoji(content)
                content = self._fix_typos(content)
                content = self._clean_format(content)
                md_lines.append(content + "\n\n")

            questions = chapter.get("questions", [])
            if questions:
                md_lines.append("---\n\n")
                md_lines.append(f"## 标志性习题（{len(questions)}题）\n\n")
                for i, q in enumerate(questions, 1):
                    md_lines.append(self._format_question(q, i))

            md_lines.append("\n---\n\n")

        if classified_questions:
            total = sum(len(qs) for qs in classified_questions.values())
            md_lines.append(f"\n## 题库统计\n\n")
            md_lines.append(f"> 共 **{total}** 道题目，完整题库请使用答题平台练习\n\n")
            md_lines.append("| 题型 | 数量 |\n|------|------|\n")
            for q_type, questions in classified_questions.items():
                if questions:
                    md_lines.append(f"| {q_type} | {len(questions)} |\n")
            md_lines.append(f"\n> 启动答题平台：`python main.py --quiz-only -i 测试 -s {subject_name}`\n")

        md_content = "".join(md_lines)
        output_path = os.path.join(self.output_dir, f"{subject_name}_期末复习笔记.md")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        print(f"[OK] Markdown: {output_path} ({len(md_content)} 字)")
        return output_path

    def _format_question(self, question, index):
        lines = []
        q_type = question.get("type", "")
        content = question.get("content", "")
        options = question.get("options", [])
        answer = question.get("answer", "")
        explanation = question.get("explanation", "")
        has_image = question.get("has_image", False)
        image_filename = question.get("image_filename", "")

        content = self._fix_typos(content)
        answer = self._fix_typos(answer) if answer else ""
        explanation = self._fix_typos(explanation) if explanation else ""

        content = self._clean_question_content(content, q_type)

        type_icon = {"选择题": "○", "判断题": "◇", "填空题": "□", "简答题": "☆", "计算题": "☆", "大题": "☆"}.get(q_type, "·")

        lines.append(f"**{type_icon} 题{index} [{q_type}]**\n\n")
        lines.append(f"> {content}\n\n")

        if has_image and image_filename:
            lines.append(f"![题目图片]({self.image_dir_name}/{image_filename})\n\n")

        if options:
            for opt in options:
                lines.append(f"- {opt}\n")
            lines.append("\n")

        if answer or explanation:
            lines.append(f"<details><summary>查看答案与解析</summary>\n\n")
            if answer:
                lines.append(f"**答案：** {answer}\n\n")
            if explanation:
                lines.append(f"**解析：** {explanation}\n\n")
            lines.append(f"</details>\n\n")

        return "".join(lines)

    def _clean_question_content(self, content, q_type):
        content = content.strip()
        content = re.sub(r'\n{2,}', '\n', content)

        if q_type == "判断题":
            content = re.sub(r'^\d+[\.\、．]\s*', '', content)
            if not re.search(r'[（\(]\s*[）\)]', content):
                content = content.rstrip('。；') + '（  ）'
            content = re.sub(r'[。；]\s*(对|错|正确|不正确)[。，；\n].*$', '', content, flags=re.DOTALL)
            content = re.sub(r'\n\s*(对|错|正确|不正确).*$', '', content, flags=re.DOTALL)
            content = content.strip().rstrip('。；') + '。'

        if q_type == "填空题":
            content = re.sub(r'^\d+[\.\、．]\s*', '', content)
            content = re.sub(r'答[：:]\s*.*$', '', content, flags=re.DOTALL)
            content = re.sub(r'解\d?[：:]\s*.*$', '', content, flags=re.DOTALL)
            content = re.sub(r'答题要点[：:]\s*.*$', '', content, flags=re.DOTALL)
            content = content.strip()
            if len(content) > 200:
                first_period = re.search(r'[。；]', content[50:])
                if first_period:
                    content = content[:50 + first_period.start() + 1].strip()

        if q_type in ("简答题", "大题", "计算题"):
            content = re.sub(r'^\d+[\.\、．]\s*', '', content)
            content = re.sub(r'^答[：:]\s*', '', content, count=1)
            content = re.sub(r'^解\d?[：:]\s*', '', content, count=1)
            content = re.sub(r'答题要点[：:]\s*.*$', '', content, flags=re.DOTALL)
            content = content.strip()
            if len(content) > 300:
                first_period = re.search(r'[。；]', content[200:])
                if first_period:
                    content = content[:200 + first_period.start() + 1].strip()
                else:
                    content = content[:200].strip() + '……'

        content = re.sub(r'\s+', ' ', content)
        return content

    def _strip_emoji(self, text):
        emoji_chars = '⭐📖📊🔴💡⚠️🎯📝🔘✏️🔢📋📑✅🔑📄'
        for ec in emoji_chars:
            text = text.replace(ec, '')
        return text

    def _fix_typos(self, text):
        if not text:
            return text
        for wrong, right in self.TYPO_FIXES.items():
            text = text.replace(wrong, right)
        return text

    def _clean_format(self, text):
        text = re.sub(r'^>\s*\*\*(.+?)\*\*\s*', r'**\1** ', text, flags=re.MULTILINE)
        text = re.sub(r'^>\s+', '', text, flags=re.MULTILINE)
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text

    def _process_images_in_content(self, content, images):
        if not images:
            return content
        for img in images:
            filename = img.get("filename", "")
            if not filename:
                continue
            img_rel_path = f"{self.image_dir_name}/{filename}"
            placeholders = [f"[图片: {filename}]", f"![{filename}]({filename})"]
            for p in placeholders:
                if p in content:
                    content = content.replace(p, f"![{filename}]({img_rel_path})")
        return content

    def _anchor(self, text):
        return re.sub(r'[^\w\u4e00-\u9fff]', '-', text).lower()

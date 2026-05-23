import os
import sys
import json
import time
import re
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

from .config import DEEPSEEK_API_KEY, MAX_CONCURRENT_PARSERS, MAX_CONCURRENT_LLM_CALLS, QUESTIONS_PER_CHAPTER
from .parsers import parse_directory
from .processors.doc_classifier import DocClassifier
from .processors.content_organizer import ContentOrganizer
from .processors.question_extractor import QuestionExtractor
from .output.md_generator import MdGenerator
from .output.pdf_generator import PdfGenerator
from .output.docx_generator import DocxGenerator
from .llm.client import DeepSeekClient


def main():
    parser = argparse.ArgumentParser(description="期末复习系统 - 精炼速记版")
    parser.add_argument("--input", "-i", required=True, help="输入文件夹路径")
    parser.add_argument("--output", "-o", default=None, help="输出文件夹路径")
    parser.add_argument("--subject", "-s", default="课程", help="学科名称")
    parser.add_argument("--skip-parse", action="store_true", help="跳过文档解析")
    parser.add_argument("--skip-llm", action="store_true", help="跳过LLM处理")
    parser.add_argument("--no-llm", action="store_true", help="纯本地模式")
    parser.add_argument("--quiz", action="store_true", help="启动答题平台")
    parser.add_argument("--quiz-only", action="store_true", help="仅启动答题平台")
    args = parser.parse_args()

    input_dir = os.path.abspath(args.input)
    output_dir = args.output or os.path.join(os.path.dirname(input_dir), f"{args.subject}_复习资料")
    output_dir = os.path.abspath(output_dir)
    subject_name = args.subject

    image_dir = os.path.join(output_dir, "images")
    cache_dir = os.path.join(output_dir, ".cache")
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(image_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)

    print("=" * 60)
    print(f"  期末复习系统（精炼速记版）- {subject_name}")
    print(f"  输入: {input_dir}")
    print(f"  输出: {output_dir}")
    print("=" * 60)

    parsed_cache = os.path.join(cache_dir, "parsed_results.json")
    classified_cache = os.path.join(cache_dir, "classified_results.json")
    chapters_cache = os.path.join(cache_dir, "chapters_results.json")
    questions_cache = os.path.join(cache_dir, "questions_results.json")

    if args.quiz_only:
        _start_quiz(output_dir, subject_name)
        return

    use_llm = not args.no_llm and not args.skip_llm
    if use_llm:
        try:
            test_llm = DeepSeekClient()
            print("[INFO] LLM客户端已初始化")
            del test_llm
        except Exception as e:
            print(f"[WARN] LLM初始化失败: {e}，将使用本地模式")
            use_llm = False

    # Step 1: 解析文档
    print("\n" + "=" * 40)
    print("  第1步: 解析文档")
    print("=" * 40)

    if args.skip_parse and os.path.exists(parsed_cache):
        with open(parsed_cache, "r", encoding="utf-8") as f:
            parsed_results = json.load(f)
        print(f"[INFO] 使用缓存: {len(parsed_results)} 个文件")
    else:
        t0 = time.time()
        parsed_results = parse_directory(input_dir, image_dir, max_workers=MAX_CONCURRENT_PARSERS)
        print(f"[INFO] 文档解析完成，耗时 {time.time()-t0:.1f}s")
        with open(parsed_cache, "w", encoding="utf-8") as f:
            json.dump(parsed_results, f, ensure_ascii=False, indent=2, default=str)

    if not parsed_results:
        print("[ERROR] 没有找到可解析的文档！")
        sys.exit(1)

    # Step 2: 分类文档
    print("\n" + "=" * 40)
    print("  第2步: 分类文档")
    print("=" * 40)

    classifier = DocClassifier()
    classified = classifier.classify_all(parsed_results)
    for cat, docs in classified.items():
        if docs:
            print(f"  {cat}: {len(docs)} 个文件")

    with open(classified_cache, "w", encoding="utf-8") as f:
        json.dump(classified, f, ensure_ascii=False, indent=2, default=str)

    # Step 3+4: 并行执行内容梳理和题目提取
    print("\n" + "=" * 40)
    print("  第3+4步: 并行处理 (内容梳理 + 题目提取)")
    print("=" * 40)

    chapters = None
    all_questions = None

    if args.skip_llm and os.path.exists(chapters_cache) and os.path.exists(questions_cache):
        with open(chapters_cache, "r", encoding="utf-8") as f:
            chapters = json.load(f)
        with open(questions_cache, "r", encoding="utf-8") as f:
            all_questions = json.load(f)
        extractor = QuestionExtractor()
        all_questions = extractor._fix_question_types(all_questions)
        print(f"[INFO] 使用缓存: {len(chapters)} 章节, {len(all_questions)} 道题")
    else:
        t0 = time.time()

        _extract_partial = []

        def _run_extract_safe(classified, use_llm):
            try:
                return _run_extract(classified, use_llm)
            except Exception as e:
                print(f"[ERROR] 题目提取异常: {e}")
                return list(_extract_partial)

        with ThreadPoolExecutor(max_workers=2) as executor:
            future_organize = executor.submit(_run_organize, classified, subject_name, use_llm)
            future_extract = executor.submit(_run_extract_safe, classified, use_llm)

            try:
                chapters = future_organize.result(timeout=600)
            except TimeoutError:
                print("[ERROR] 内容梳理超时(600秒)")
                chapters = []
            except Exception as e:
                print(f"[ERROR] 内容梳理失败: {e}")
                chapters = []

            try:
                all_questions = future_extract.result(timeout=900)
            except TimeoutError:
                print("[ERROR] 题目提取超时(900秒)")
                all_questions = list(_extract_partial)
            except Exception as e:
                print(f"[ERROR] 题目提取失败: {e}")
                all_questions = list(_extract_partial)

        if not chapters:
            print("[ERROR] 内容梳理结果为空，无法继续")
            sys.exit(1)

        print(f"[INFO] 并行处理完成，耗时 {time.time()-t0:.1f}s")

        with open(chapters_cache, "w", encoding="utf-8") as f:
            json.dump(chapters, f, ensure_ascii=False, indent=2, default=str)
        with open(questions_cache, "w", encoding="utf-8") as f:
            json.dump(all_questions, f, ensure_ascii=False, indent=2, default=str)

    extractor = QuestionExtractor()
    all_questions = extractor._fix_question_types(all_questions)
    classified_questions = extractor.classify_questions(all_questions)

    # Step 5: 精选题目到章节
    print("\n" + "=" * 40)
    print("  第5步: 精选标志性习题")
    print("=" * 40)

    chapters = _select_questions_for_chapters(chapters, all_questions, use_llm, subject_name)

    with open(chapters_cache, "w", encoding="utf-8") as f:
        json.dump(chapters, f, ensure_ascii=False, indent=2, default=str)

    # Step 6: 生成输出
    print("\n" + "=" * 40)
    print("  第6步: 生成输出文件")
    print("=" * 40)

    md_gen = MdGenerator(output_dir, image_dir_name="images")
    md_path = md_gen.generate(subject_name, chapters, classified_questions)

    docx_gen = DocxGenerator(output_dir)
    docx_path = docx_gen.generate(subject_name, chapters, classified_questions)

    pdf_gen = PdfGenerator(output_dir)
    pdf_path = pdf_gen.generate_from_md(md_path, subject_name)

    questions_json_path = os.path.join(output_dir, "questions_data.json")
    questions_data = {"questions": []}
    for q in all_questions:
        q_copy = dict(q)
        q_copy["chapter"] = ""
        for chapter in chapters:
            if any(ch_q.get("content") == q.get("content") for ch_q in chapter.get("questions", [])):
                q_copy["chapter"] = f"第{chapter['chapter_number']}章 {chapter['chapter_title']}"
                break
        questions_data["questions"].append(q_copy)
    with open(questions_json_path, "w", encoding="utf-8") as f:
        json.dump(questions_data, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print("  ✅ 复习资料生成完成！")
    print("=" * 60)
    print(f"  Markdown: {md_path}")
    print(f"  Word:     {docx_path}")
    if pdf_path:
        print(f"  PDF:      {pdf_path}")

    if args.quiz:
        _start_quiz(output_dir, subject_name)


def _run_organize(classified, subject_name, use_llm):
    llm = DeepSeekClient.create_pro() if use_llm else None
    organizer = ContentOrganizer(llm)
    chapters = organizer.organize(classified, subject_name)
    chapters = organizer.process_chapters(chapters, subject_name)
    return chapters


def _run_extract(classified, use_llm):
    llm = DeepSeekClient.create_flash() if use_llm else None
    extractor = QuestionExtractor(llm)
    return extractor.extract_all(classified)


def _select_questions_for_chapters(chapters, all_questions, llm_available, subject_name):
    if not all_questions:
        for ch in chapters:
            ch["questions"] = []
        return chapters

    print("[INFO] 本地关键词匹配题目到章节...")
    chapter_keyword_map = {
        1: ["力学性能", "强度", "硬度", "塑性", "韧性", "屈服", "抗拉", "伸长率", "断面收缩"],
        2: ["晶体", "结构", "变形", "位错", "晶格", "晶粒", "滑移", "孪晶", "再结晶"],
        3: ["铁碳", "相图", "热处理", "c曲线", "淬火", "回火", "退火", "正火", "奥氏体", "马氏体", "珠光体", "渗碳体", "铁素体"],
        4: ["钢", "合金", "铸铁", "铜", "铝", "有色", "塑料", "橡胶", "碳钢", "不锈钢", "黄铜", "青铜"],
        5: ["选材", "材料选择", "失效", "疲劳", "脆断"],
    }

    for chapter in chapters:
        ch_num = chapter.get("chapter_number", 0)
        ch_title = chapter.get("chapter_title", "").lower()
        matched = []

        for q in all_questions:
            q_content = q.get("content", "").lower()
            q_source = q.get("source_file", "").lower()

            if ch_title and ch_title in q_content:
                matched.append(q)
                continue
            if ch_title and ch_title in q_source:
                matched.append(q)
                continue

            keywords = chapter_keyword_map.get(ch_num, [])
            if any(kw in q_content for kw in keywords):
                matched.append(q)

        chapter["_matched_questions"] = matched
        print(f"  第{ch_num}章: 匹配 {len(matched)} 道题", end="")

    if llm_available:
        print("\n[INFO] LLM精选标志性习题...")

        def _llm_select_task(chapter, task_type):
            from .llm.client import DeepSeekClient as _DeepSeekClient
            thread_llm = _DeepSeekClient.create_pro()
            try:
                if task_type == "select":
                    return thread_llm.select_best_questions(
                        chapter["chapter_title"],
                        chapter.get("organized_content") or chapter.get("raw_text") or "",
                        chapter.get("_matched_questions", []),
                        QUESTIONS_PER_CHAPTER
                    )
                elif task_type == "generate":
                    return thread_llm.generate_example_questions(
                        chapter["chapter_title"],
                        (chapter.get("organized_content") or chapter.get("raw_text") or "")[:2000],
                        subject_name,
                        count=3
                    )
            except Exception as e:
                print(f"[WARN] 第{chapter['chapter_number']}章LLM精选失败: {e}")
            return None

        with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_LLM_CALLS) as executor:
            future_map = {}
            for chapter in chapters:
                matched = chapter.get("_matched_questions", [])
                if len(matched) > QUESTIONS_PER_CHAPTER:
                    future = executor.submit(_llm_select_task, chapter, "select")
                    future_map[future] = chapter["chapter_number"]
                elif matched:
                    chapter["questions"] = _diverse_select(matched, QUESTIONS_PER_CHAPTER)
                else:
                    future = executor.submit(_llm_select_task, chapter, "generate")
                    future_map[future] = chapter["chapter_number"]

            for future in as_completed(future_map, timeout=300):
                ch_num = future_map[future]
                try:
                    result = future.result(timeout=120)
                    for chapter in chapters:
                        if chapter["chapter_number"] == ch_num:
                            if isinstance(result, dict) and result.get("questions"):
                                chapter["questions"] = result["questions"][:QUESTIONS_PER_CHAPTER]
                            elif isinstance(result, list):
                                chapter["questions"] = result[:QUESTIONS_PER_CHAPTER]
                            break
                    print(f"  第{ch_num}章精选完成")
                except TimeoutError:
                    print(f"  第{ch_num}章精选超时")
                    for chapter in chapters:
                        if chapter["chapter_number"] == ch_num:
                            chapter["questions"] = _diverse_select(
                                chapter.get("_matched_questions", []), QUESTIONS_PER_CHAPTER
                            )
                            break
                except Exception as e:
                    print(f"  第{ch_num}章精选失败: {e}")
                    for chapter in chapters:
                        if chapter["chapter_number"] == ch_num:
                            chapter["questions"] = _diverse_select(
                                chapter.get("_matched_questions", []), QUESTIONS_PER_CHAPTER
                            )
                            break
    else:
        for chapter in chapters:
            matched = chapter.get("_matched_questions", [])
            chapter["questions"] = _diverse_select(matched, QUESTIONS_PER_CHAPTER)

    for chapter in chapters:
        chapter.pop("_matched_questions", None)
        questions = _filter_quality_questions(chapter.get("questions", []))
        chapter["questions"] = questions
        q_count = len(questions)
        print(f"  第{chapter['chapter_number']}章 {chapter['chapter_title']}: {q_count} 道精选题")

    chapters = _deduplicate_cross_chapter_questions(chapters)

    return chapters


def _deduplicate_cross_chapter_questions(chapters):
    seen_contents = set()
    for chapter in chapters:
        questions = chapter.get("questions", [])
        unique_questions = []
        for q in questions:
            content = q.get("content", "").strip()[:50]
            if content not in seen_contents:
                seen_contents.add(content)
                unique_questions.append(q)
        chapter["questions"] = unique_questions
    return chapters


def _filter_quality_questions(questions):
    filtered = []
    for q in questions:
        content = q.get("content", "").strip()
        q_type = q.get("type", "")

        if len(content) < 8:
            continue

        if re.match(r'^[\d\.\s]+[A-Da-d][\.\s]+[\d\.\s]+[A-Da-d]', content):
            continue

        if re.search(r'^[A-Da-d][\.\、．\s]', content, re.MULTILINE) and len(content) < 50:
            continue

        if re.search(r'\d+[\.\、．]\s*[A-Da-d][\.\、．\s]', content) and len(content) < 80:
            continue

        if re.search(r'[A-Da-d][\.\、．\s]+\d+[\.\、．\s]+[A-Da-d]', content):
            continue

        if re.match(r'^答[：:]', content):
            continue

        if re.search(r'答[：:]\s*', content) and len(content) > 100:
            answer_pos = re.search(r'答[：:]\s*', content)
            if answer_pos and answer_pos.start() < len(content) * 0.5:
                continue

        if re.search(r'解\d?[：:]\s*', content) and len(content) > 200:
            continue

        if re.search(r'答题要点[：:]\s*', content):
            continue

        if len(content) > 800 and q_type in ("填空题", "判断题"):
            continue

        if q_type == "判断题":
            if re.search(r'[a-dA-D][\.\、．、]\s*\S+', content):
                q["type"] = "选择题"
                q_type = "选择题"

        if q_type == "选择题":
            if not re.search(r'[A-Da-d][\.\、．、]', content):
                q["type"] = "填空题"
                q_type = "填空题"

        filtered.append(q)
    return filtered


def _diverse_select(questions, count):
    questions = _filter_quality_questions(questions)
    if len(questions) <= count:
        return questions

    by_type = {}
    for q in questions:
        qt = q.get("type", "其他")
        by_type.setdefault(qt, []).append(q)

    selected = []
    type_order = ["选择题", "判断题", "填空题", "简答题", "计算题", "大题", "其他"]
    per_type = max(1, count // len(by_type)) if by_type else count

    for qt in type_order:
        if qt in by_type:
            selected.extend(by_type[qt][:per_type])

    remaining = [q for q in questions if q not in selected]
    selected.extend(remaining)

    return selected[:count]


def _start_quiz(output_dir, subject_name):
    from .quiz.app import run_quiz_server, load_questions_from_json

    db_path = os.path.join(output_dir, "quiz.db")
    questions_json = os.path.join(output_dir, "questions_data.json")

    if os.path.exists(questions_json):
        load_questions_from_json(questions_json, db_path)
        print(f"\n[INFO] 答题平台已加载题目数据")

    print(f"\n  访问地址: http://localhost:5000")
    run_quiz_server(db_path)

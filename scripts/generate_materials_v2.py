"""Generate comprehensive, thesis-quality review materials for 工程材料学.
Reads all usable extracted text, groups by chapter, calls LLM with full context.
"""
import os
import sys
import json
import asyncio
import re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from openai import AsyncOpenAI
from config.deepseek_config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

TEST_DIR = r"D:\finalexam\测试"
EXTRACTED_DIR = os.path.join(TEST_DIR, "_extracted")
OUTPUT_DIR = r"D:\finalexam\output\materials"

# Chapter definitions for 工程材料学
CHAPTERS = {
    1: {
        "title": "工程材料力学性能",
        "keywords": ["力学性能", "拉伸", "硬度", "冲击", "疲劳", "断裂韧性", "强度", "塑性", "弹性", "刚度"],
        "file_patterns": ["第1章", "力学性能"],
    },
    2: {
        "title": "材料结构与变形",
        "keywords": ["晶体结构", "位错", "滑移", "固溶体", "金属化合物", "晶格", "结晶", "相图基础", "塑性变形", "回复", "再结晶", "扩散"],
        "file_patterns": ["第2章", "结构", "变形"],
    },
    3: {
        "title": "铁碳相图与热处理",
        "keywords": ["铁碳相图", "C曲线", "TTT", "热处理", "淬火", "回火", "退火", "正火", "马氏体", "奥氏体", "珠光体", "贝氏体", "表面热处理"],
        "file_patterns": ["第3章", "铁碳", "C曲线", "热处理"],
    },
    4: {
        "title": "常用工程材料",
        "keywords": ["合金钢", "铸铁", "有色金属", "铝合金", "钛合金", "铜合金", "塑料", "橡胶", "陶瓷", "复合材料", "工具钢", "不锈钢", "耐热钢"],
        "file_patterns": ["第4章", "常用工程材料", "铸铁", "合金钢", "有色金属", "塑料", "橡胶"],
    },
    5: {
        "title": "工程材料选择",
        "keywords": ["材料选择", "选材", "失效分析", "材料设计", "工艺选择", "经济性"],
        "file_patterns": ["第5章", "材料选择"],
    },
}

LEVEL_PROMPTS = {
    "beginner": {
        "system": """你是一位资深材料科学教授，专门为零基础学生编写教材。你的教学理念是：
- 用通俗易懂的语言解释抽象概念
- 从生活中的例子引入，建立直觉理解
- 循序渐进，逐步深入
- 每个概念都配具体实例和基础练习
- 格式要求：论文级别的严谨结构，层次分明，表格清晰，图表描述准确""",
        "user_template": """请为《工程材料学》课程编写 **{chapter_title}**（第{ch_num}章）的零基础入门教程。

## 参考资料（来自课程题库和课件）
{ref_text}

## 编写要求

### 一、章节概述（200字）
用简明语言概括本章要解决什么问题、在课程中的地位。

### 二、核心概念讲解（逐概念详述）
对每个核心概念，按照"定义 → 通俗理解 → 工程实例 → 注意事项"的结构展开：
{concept_list}

### 三、知识体系表
用表格展示本章所有知识点的层级关系、重要性（★标记）、掌握程度要求：

| 知识模块 | 核心知识点 | 重要性 | 要求程度 | 关联章节 |
|---------|-----------|-------|---------|---------|
| （示例） | （示例） | ★★★ | 熟练掌握 | 第X章 |

### 四、重点内容详解
选择3-5个最重要的知识点，每个用300-500字详细讲解，包括：
- 基本原理
- 公式及符号含义（如有）
- 典型数据或参数范围
- 工程应用实例

### 五、易混淆概念对比表
| 概念A | 概念B | 本质区别 | 判断方法 | 应用场景差异 |
|------|------|---------|---------|------------|

### 六、基础自测题（5道，附答案和解析）
包括选择题、填空题、判断题，覆盖本章最基础的知识点。

### 七、学习路径建议
分3步给出学习路线：
1. 先理解...（建立直觉）
2. 再掌握...（深入理论）
3. 最后练习...（巩固应用）

{weak_focus}

输出格式要求：
- 使用清晰的Markdown层级（## → ### → ####）
- 表格必须完整、对齐
- 公式使用LaTeX格式（如 $\\sigma = F/A$）
- 重要概念用**加粗**，关键公式用代码块
- 不要使用杂乱的特殊字符
- 语言风格：专业、清晰、教学性强""",
    },
    "intermediate": {
        "system": """你是一位工程材料学期末考试命题专家，精通考试大纲和常见考点。你的复习笔记：
- 精准提炼核心考点，按考试频率排序
- 用对比表格突出易混淆概念
- 总结常见题型和解题策略
- 构建清晰的知识框架
- 格式要求：论文级别的严谨结构，适合快速复习和查漏补缺""",
        "user_template": """请为《工程材料学》课程编写 **{chapter_title}**（第{ch_num}章）的核心复习笔记。

## 参考资料（来自课程题库和课件）
{ref_text}

## 编写要求

### 一、本章在考试中的地位
- 考试分值占比估算
- 主要考查题型
- 近年考查趋势

### 二、核心考点清单（按重要度排序）

| 序号 | 考点名称 | 重要度 | 常见题型 | 近5年出现频率 | 难度 |
|-----|---------|-------|---------|------------|-----|
| 1 | （示例） | ★★★ | 选择题/判断题 | 90% | 中等 |

### 三、知识框架图（文字版思维导图）
用缩进结构展示本章知识体系：
```
{chapter_title}
├── 模块1：XXX
│   ├── 知识点1.1
│   │   ├── 要点
│   │   └── 公式
│   └── 知识点1.2
├── 模块2：XXX
└── 模块3：XXX
```

### 四、公式汇总与速记

| 公式名称 | 表达式 | 各符号含义 | 适用条件 | 常考方式 |
|---------|-------|----------|---------|---------|

### 五、典型考题精讲（3道，含解题思路）
每道题包含：题目 → 考点识别 → 解题步骤 → 易错提醒 → 举一反三

### 六、易错点警示（5个以上）

| 易错点 | 错误原因 | 正确理解 | 记忆技巧 |
|-------|---------|---------|---------|

### 七、本章与其他章节的联系
- 前置知识：需要先掌握哪些章节的内容
- 后续应用：本章知识在后续哪些章节会用到
- 综合题型：可能出现的跨章节综合题

{weak_focus}

输出格式要求：
- 使用清晰的Markdown层级
- 表格必须完整、对齐
- 公式使用LaTeX格式
- ★标记重要程度（★★★必考，★★常考，★了解）
- 不要使用杂乱的特殊字符
- 语言风格：专业、精准、应试导向""",
    },
    "advanced": {
        "system": """你是工程材料学考前冲刺教练，专攻考试难点突破和快速提分。你的冲刺笔记：
- 聚焦最高频的难点和易错点
- 提供快速解题技巧和公式速查
- 揭示出题规律和常见陷阱
- 极简格式，适合考前30分钟快速浏览""",
        "user_template": """请为《工程材料学》课程编写 **{chapter_title}**（第{ch_num}章）的考前冲刺笔记。

## 参考资料（来自课程题库和课件）
{ref_text}

## 编写要求

### 一、TOP 5 难点攻克

| 排名 | 难点 | 攻克策略 | 关键突破口 | 预计用时 |
|-----|------|---------|----------|---------|
| 1 | （最难的） | （如何突破） | （关键点） | 10min |

对每个难点展开1-2句话的"一句话突破"。

### 二、考试陷阱TOP 5

| 陷阱编号 | 题目伪装 | 实际考点 | 易选错答案 | 正确解法 | 一句话防坑 |
|---------|---------|---------|----------|---------|----------|

### 三、快速解题技巧

#### 选择题秒杀法
- （列出3-5个快速判断的技巧）

#### 判断题关键词法
- （列出关键词→判断结论的映射）

#### 填空题公式法
- （列出常考填空的关键术语和数字）

### 四、考点速查表（A4一页纸）

| 考点关键词 | 一句话核心 | 关键公式/数据 | 常见出题方式 | 得分要点 |
|-----------|----------|-------------|------------|---------|

### 五、考前最后一分钟检查清单
- [ ] （本章最容易忘记的关键点1）
- [ ] （本章最容易忘记的关键点2）
- [ ] ...

### 六、跨章节综合题快速应对
- 本章与第X章的常见综合题类型
- 综合题的解题流程

{weak_focus}

输出格式要求：
- 极度精炼，快速扫描导向
- 表格为主，文字为辅
- 关键信息用**加粗**
- 公式使用LaTeX格式
- 不要使用杂乱的特殊字符
- 语言风格：精炼、直接、提分导向""",
    },
}

LEVEL_NAMES = {
    "beginner": "零基础入门",
    "intermediate": "核心复习",
    "advanced": "冲刺提升",
}


def collect_all_text():
    """Collect all usable text from extracted files, organized by chapter."""
    chapter_texts = {i: [] for i in range(1, 6)}
    general_texts = []

    # Load all extracted text files
    for fname in os.listdir(EXTRACTED_DIR):
        fpath = os.path.join(EXTRACTED_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception:
            continue

        # Skip files that are mostly binary garbage
        garbage_ratio = sum(1 for c in text[:5000] if ord(c) < 32 and c not in '\n\r\t') / min(5000, len(text))
        if garbage_ratio > 0.15:
            continue

        if len(text) < 200:
            continue

        # Try to assign to a chapter
        assigned = False
        for ch_num, ch_info in CHAPTERS.items():
            for pattern in ch_info["file_patterns"]:
                if pattern in fname:
                    chapter_texts[ch_num].append((fname, text))
                    assigned = True
                    break
            if assigned:
                break

        if not assigned:
            # Check content for chapter keywords
            for ch_num, ch_info in CHAPTERS.items():
                keyword_count = sum(1 for kw in ch_info["keywords"] if kw in text[:2000])
                if keyword_count >= 2:
                    chapter_texts[ch_num].append((fname, text))
                    assigned = True
                    break

        if not assigned:
            general_texts.append((fname, text))

    return chapter_texts, general_texts


def build_chapter_reference(chapter_texts, general_texts, ch_num):
    """Build comprehensive reference text for a chapter."""
    parts = []

    # Add chapter-specific texts
    chapter_files = chapter_texts.get(ch_num, [])
    for fname, text in chapter_files:
        # Take up to 8000 chars per file
        excerpt = text[:8000]
        parts.append(f"### 来源：{fname}\n{excerpt}")

    # Add relevant general texts (filter by chapter keywords)
    keywords = CHAPTERS[ch_num]["keywords"]
    for fname, text in general_texts:
        score = sum(1 for kw in keywords if kw in text[:3000])
        if score >= 2:
            excerpt = text[:5000]
            parts.append(f"### 来源：{fname}\n{excerpt}")

    combined = "\n\n---\n\n".join(parts)
    # Limit total reference to ~25000 chars
    if len(combined) > 25000:
        combined = combined[:25000] + "\n\n...(内容已截断，共" + str(len(combined)) + "字符)"
    return combined


def build_concept_list(ch_num):
    """Build a list of concepts for the chapter based on common knowledge of 工程材料学."""
    concepts = {
        1: "- 强度与塑性（抗拉强度、屈服强度、伸长率、断面收缩率）\n"
           "- 硬度（布氏硬度、洛氏硬度、维氏硬度）\n"
           "- 冲击韧性（冲击吸收能量、韧脆转变温度）\n"
           "- 疲劳强度（疲劳极限、S-N曲线、疲劳断口特征）\n"
           "- 断裂韧性（KIC、裂纹扩展、脆性断裂）\n"
           "- 弹性与刚度（弹性模量、胡克定律）\n"
           "- 力学性能指标的工程意义与测试方法",
        2: "- 三种典型晶体结构（BCC、FCC、HCP）\n"
           "- 晶体缺陷（点缺陷、线缺陷/位错、面缺陷）\n"
           "- 合金相结构（固溶体、金属化合物）\n"
           "- 固溶强化、细晶强化、弥散强化机制\n"
           "- 塑性变形的微观机制（滑移、孪生）\n"
           "- 冷塑性变形对组织性能的影响（加工硬化）\n"
           "- 回复与再结晶（回复、再结晶温度、晶粒长大）\n"
           "- 热加工与冷加工的区别",
        3: "- 铁碳相图的组成（组元、相、组织组成物）\n"
           "- 典型铁碳合金的平衡结晶过程（亚共析钢、共析钢、过共析钢、亚共晶白口铁等）\n"
           "- 杠杆定律及其应用\n"
           "- 奥氏体等温转变曲线（C曲线/TTT曲线）\n"
           "- 连续冷却转变曲线（CCT曲线）\n"
           "- 热处理四把火：退火、正火、淬火、回火（工艺、组织、性能、应用）\n"
           "- 淬透性与淬硬性的概念及区别\n"
           "- 表面热处理（表面淬火、化学热处理：渗碳、渗氮、碳氮共渗）\n"
           "- 马氏体转变特点\n"
           "- 回火脆性及防止措施",
        4: "- 碳钢的分类、牌号、性能与用途\n"
           "- 合金钢（合金元素的作用、分类、牌号）\n"
           "- 调质钢、弹簧钢、轴承钢、工具钢、高速钢\n"
           "- 不锈钢（铬不锈钢、铬镍不锈钢）\n"
           "- 耐热钢与耐热合金\n"
           "- 铸铁（灰铸铁、球墨铸铁、可锻铸铁、蠕墨铸铁）\n"
           "- 铝合金（变形铝合金、铸造铝合金、时效强化）\n"
           "- 铜合金（黄铜、青铜）\n"
           "- 钛合金（α型、α+β型、β型）\n"
           "- 轴承合金\n"
           "- 高分子材料（塑料、橡胶、纤维）的结构与性能\n"
           "- 陶瓷材料的结构与性能特点\n"
           "- 复合材料的基本概念",
        5: "- 材料选择的基本原则（使用性能、工艺性能、经济性）\n"
           "- 典型零件的失效分析\n"
           "- 材料选择的方法与步骤\n"
           "- 典型零件的选材案例分析（齿轮、轴、弹簧、箱体等）\n"
           "- 材料加工工艺选择（铸造、锻造、焊接、热处理工艺的适用性）\n"
           "- 材料选择与环境、可持续发展",
    }
    return concepts.get(ch_num, "- 核心概念待补充")


async def generate_chapter(client, model, ch_num, chapter_texts, general_texts, level, weak_points=None):
    """Generate a single chapter for a specific level."""
    ch_info = CHAPTERS[ch_num]
    ref_text = build_chapter_reference(chapter_texts, general_texts, ch_num)
    concept_list = build_concept_list(ch_num)

    prompt_config = LEVEL_PROMPTS[level]

    weak_focus = ""
    if weak_points:
        wp_filtered = [wp for wp in weak_points if any(kw in wp for kw in ch_info["keywords"])]
        if wp_filtered:
            weak_focus = "### ⚠️ 薄弱知识点重点攻克\n以下知识点需要特别详细讲解（标注 ⚠️ 重点攻克）：\n" + "\n".join(f"- {wp}" for wp in wp_filtered[:8])

    user_prompt = prompt_config["user_template"].format(
        ch_num=ch_num,
        chapter_title=ch_info["title"],
        ref_text=ref_text if ref_text else "（参考材料不足，请结合专业知识编写）",
        concept_list=concept_list,
        weak_focus=weak_focus,
    )

    print(f"  [第{ch_num}章 {ch_info['title']}] 发送LLM请求... (prompt长度: {len(user_prompt)} chars)")

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": prompt_config["system"]},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=12000,
        )
        content = response.choices[0].message.content
        print(f"  [第{ch_num}章] 完成，输出长度: {len(content)} chars")
        return content
    except Exception as e:
        print(f"  [第{ch_num}章] 错误: {e}")
        return f"## 第{ch_num}章 {ch_info['title']}\n\n生成失败: {e}\n"


async def main():
    print("=" * 60)
    print("开始生成工程材料学复习资料（V2 - 论文级质量）")
    print("=" * 60)

    if not DEEPSEEK_API_KEY:
        print("错误: 未设置DEEPSEEK_API_KEY")
        return

    client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

    print("\n[1/3] 收集文档文本...")
    chapter_texts, general_texts = collect_all_text()

    for ch_num in range(1, 6):
        n_files = len(chapter_texts.get(ch_num, []))
        total_chars = sum(len(t) for _, t in chapter_texts.get(ch_num, []))
        print(f"  第{ch_num}章: {n_files} 个文件, {total_chars:,} 字符")
    print(f"  通用文件: {len(general_texts)} 个")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for level in ["beginner", "intermediate", "advanced"]:
        level_name = LEVEL_NAMES[level]
        print(f"\n{'='*40}")
        print(f"[2/3] 生成 {level_name} 级别...")
        print(f"{'='*40}")

        # Generate chapter by chapter
        chapter_contents = []
        for ch_num in range(1, 6):
            content = await generate_chapter(
                client, DEEPSEEK_MODEL, ch_num,
                chapter_texts, general_texts, level
            )
            chapter_contents.append({
                "chapter_number": ch_num,
                "chapter_title": CHAPTERS[ch_num]["title"],
                "content": content,
            })

        # Assemble full document
        print(f"\n[3/3] 组装 {level_name} 文档...")

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        md_parts = [
            f"# 工程材料学 期末复习笔记",
            f"",
            f"> **难度等级：{level_name}**",
            f"> 生成时间：{timestamp}",
            f"> 本资料按章节组织，逐章逐点详细讲解，适合系统复习",
            f"",
            f"---",
            f"",
            f"## 课程概述",
            f"",
            f"《工程材料学》是机械工程、材料科学与工程等专业的核心基础课，",
            f"主要研究工程材料（金属材料、高分子材料、陶瓷材料、复合材料等）",
            f"的组成、结构、性能及其相互关系，以及如何通过改变材料的组织结构",
            f"来优化其性能，为工程设计和制造过程中的材料选择与使用提供科学依据。",
            f"",
            f"本课程共5章：",
            f"1. **工程材料力学性能** — 材料在各种载荷下的力学行为与性能指标",
            f"2. **材料结构与变形** — 材料的微观结构基础与塑性变形理论",
            f"3. **铁碳相图与热处理** — 最重要的工程合金体系及其热处理原理",
            f"4. **常用工程材料** — 各类工程材料的特点、牌号与应用",
            f"5. **工程材料选择** — 材料选择的原则、方法与典型案例",
            f"",
            f"---",
            f"",
            f"## 目录",
            f"",
        ]

        for ch in chapter_contents:
            md_parts.append(f"- [第{ch['chapter_number']}章 {ch['chapter_title']}](#第{ch['chapter_number']}章-{ch['chapter_title'].replace(' ', '-')})")

        md_parts.append("")
        md_parts.append("---")
        md_parts.append("")

        for ch in chapter_contents:
            md_parts.append(ch["content"])
            md_parts.append("")
            md_parts.append("---")
            md_parts.append("")

        full_md = "\n".join(md_parts)

        # Save
        fname = f"工程材料学_{level_name}_复习笔记.md"
        fpath = os.path.join(OUTPUT_DIR, fname)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(full_md)

        total_chars = sum(len(ch["content"]) for ch in chapter_contents)
        print(f"  已保存: {fpath}")
        print(f"  总字数: {len(full_md):,} 字符")
        print(f"  各章字数: ", {ch["chapter_number"]: len(ch["content"]) for ch in chapter_contents})

    print(f"\n{'='*60}")
    print("全部完成！")
    print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())

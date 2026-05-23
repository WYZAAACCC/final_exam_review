import os, re
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

_EMOJI = '⭐📖📊🔴💡⚠️🎯📝🔘✏️🔢📋📑✅🔑📄'

def _st(text):
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    for ec in _EMOJI:
        text = text.replace(ec, '')
    return text.strip()

class DocxGenerator:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate(self, subject_name, chapters, classified_questions=None):
        doc = Document()
        self._setup_page(doc); self._setup_styles(doc)
        self._add_cover(doc, subject_name)
        doc.add_page_break(); self._add_toc(doc, chapters)
        for ch in chapters:
            doc.add_page_break()
            self._add_chapter_header(doc, ch.get("chapter_number",0), ch.get("chapter_title",""))
            content = ch.get("organized_content","")
            if content:
                self._add_md(doc, content, ch.get("images",[]))
            qs = ch.get("questions",[])
            if qs:
                self._add_sec(doc, "本章例题与试题")
                for i, q in enumerate(qs, 1):
                    self._add_q(doc, q, i)
        if classified_questions:
            doc.add_page_break()
            self._add_h(doc, "题目汇总", 1, RGBColor(0x1a,0x52,0x76))
            for qt, qs in classified_questions.items():
                if qs:
                    self._add_sec(doc, f"{qt}（共{len(qs)}题）")
                    for i, q in enumerate(qs, 1):
                        self._add_q(doc, q, i)
        out = os.path.join(self.output_dir, f"{subject_name}_期末复习笔记.docx")
        doc.save(out); print(f"[OK] Word: {out}"); return out

    def _setup_page(self, doc):
        s = doc.sections[0]
        s.page_width=Cm(21); s.page_height=Cm(29.7)
        s.left_margin=Cm(2.5); s.right_margin=Cm(2.5)
        s.top_margin=Cm(2.5); s.bottom_margin=Cm(2.5)

    def _setup_styles(self, doc):
        st = doc.styles['Normal']
        st.font.name='微软雅黑'; st.font.size=Pt(11); st.font.color.rgb=RGBColor(0x33,0x33,0x33)
        st.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        st.paragraph_format.line_spacing_rule=WD_LINE_SPACING.ONE_POINT_FIVE
        st.paragraph_format.space_after=Pt(6)

    def _add_cover(self, doc, name):
        for _ in range(6): doc.add_paragraph("")
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=p.add_run(name); r.font.size=Pt(36); r.font.color.rgb=RGBColor(0x1a,0x52,0x76)
        r.font.bold=True; r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=p.add_run("期末速记手册"); r.font.size=Pt(28); r.font.color.rgb=RGBColor(0x2e,0x86,0xc1)
        r.font.bold=True; r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        doc.add_paragraph("")
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=p.add_run("精炼速记 - 直击考点 - 快速通关")
        r.font.size=Pt(14); r.font.color.rgb=RGBColor(0x88,0x88,0x88)
        r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_toc(self, doc, chapters):
        self._add_h(doc,"目录",1,RGBColor(0x1a,0x52,0x76))
        doc.add_paragraph("")
        for ch in chapters:
            n=ch.get("chapter_number",0); t=ch.get("chapter_title","")
            p=doc.add_paragraph()
            r=p.add_run(f"第{n}章  {t}")
            r.font.size=Pt(13); r.font.color.rgb=RGBColor(0x2e,0x86,0xc1)
            r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_chapter_header(self, doc, n, t):
        p=doc.add_paragraph()
        p.paragraph_format.element.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="EBF5FB"/>'))
        r=p.add_run(f"  第{n}章  {t}")
        r.font.size=Pt(22); r.font.color.rgb=RGBColor(0x1a,0x52,0x76); r.font.bold=True
        r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_h(self, doc, text, level=1, color=None):
        h=doc.add_heading(text, level=level)
        if color:
            for r in h.runs:
                r.font.color.rgb=color; r.font.name='微软雅黑'
                r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_sec(self, doc, text):
        p=doc.add_paragraph()
        r=p.add_run(text); r.font.size=Pt(16); r.font.color.rgb=RGBColor(0x2e,0x86,0xc1)
        r.font.bold=True; r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        p.paragraph_format.space_before=Pt(18); p.paragraph_format.space_after=Pt(10)

    def _add_box(self, doc, text, bg="FFF3CD", icon=""):
        p=doc.add_paragraph()
        p.paragraph_format.element.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg}"/>'))
        p.paragraph_format.left_indent=Cm(0.5); p.paragraph_format.right_indent=Cm(0.5)
        p.paragraph_format.space_before=Pt(6); p.paragraph_format.space_after=Pt(6)
        prefix = f"{icon} " if icon else ""
        r=p.add_run(f" {prefix}{_st(text)}")
        r.font.size=Pt(10.5); r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_md(self, doc, content, images):
        im = {img.get("filename",""): img.get("path","") for img in images}
        content = _st(content)
        lines = content.split("\n")
        i = 0
        while i < len(lines):
            line = lines[i].strip(); i += 1
            if not line: continue
            if line.startswith("#### "):
                self._add_h(doc, _st(line[5:]), 4, RGBColor(0x34,0x98,0xdb))
            elif line.startswith("### "):
                self._add_h(doc, _st(line[4:]), 3, RGBColor(0x28,0x74,0xa6))
            elif line.startswith("## "):
                self._add_h(doc, _st(line[3:]), 2, RGBColor(0x1a,0x52,0x76))
            elif line.startswith("# "):
                self._add_h(doc, _st(line[2:]), 1, RGBColor(0x1a,0x52,0x76))
            elif line.startswith("> "):
                text = line[2:].strip()
                if "考试重点" in text or "高频" in text:
                    self._add_box(doc, text, bg="FADBD8", icon="[重点]")
                elif "易错" in text:
                    self._add_box(doc, text, bg="FFF3CD", icon="[易错]")
                elif "技巧" in text or "记忆" in text:
                    self._add_box(doc, text, bg="D5F5E3", icon="[技巧]")
                else:
                    p=doc.add_paragraph()
                    r=p.add_run(_st(text)); r.font.italic=True; r.font.color.rgb=RGBColor(0x66,0x66,0x66)
            elif line.startswith("---"):
                p=doc.add_paragraph()
                r=p.add_run("─"*50); r.font.color.rgb=RGBColor(0xCC,0xCC,0xCC); r.font.size=Pt(8)
            elif line.startswith("![") and "](" in line:
                m = re.search(r'!\[(.*?)\]\((.*?)\)', line)
                if m:
                    fn = m.group(2).split("/")[-1]
                    ip = im.get(fn, os.path.join(self.output_dir,"images",fn))
                    if os.path.exists(ip):
                        try:
                            doc.add_picture(ip, width=Inches(5.5))
                            doc.paragraphs[-1].alignment=WD_ALIGN_PARAGRAPH.CENTER
                        except: pass
            elif line.startswith("| ") and "|" in line[1:]:
                tl = [line]
                while i < len(lines) and lines[i].strip().startswith("|"):
                    tl.append(lines[i].strip()); i += 1
                self._add_table(doc, tl)
            elif line.startswith("- ") or line.startswith("* "):
                p=doc.add_paragraph(style='List Bullet')
                self._add_rich(p, line[2:])
            else:
                p=doc.add_paragraph()
                self._add_rich(p, line)

    def _add_rich(self, p, text):
        for part in re.split(r'(\*\*.*?\*\*)', text):
            part = _st(part)
            if not part: continue
            if part.startswith("**") and part.endswith("**"):
                r=p.add_run(part[2:-2]); r.font.bold=True; r.font.color.rgb=RGBColor(0xc0,0x39,0x2b)
            else:
                r=p.add_run(part)
            r.font.name='微软雅黑'; r.font.size=Pt(11); r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')

    def _add_table(self, doc, tl):
        if len(tl) < 2: return
        hc = [c.strip() for c in tl[0].split("|") if c.strip()]
        if not hc: return
        nc = len(hc)
        dr = []
        for t in tl[2:]:
            cs = [c.strip() for c in t.split("|") if c.strip()]
            if cs:
                while len(cs)<nc: cs.append("")
                dr.append(cs[:nc])
        tb = doc.add_table(rows=1+len(dr), cols=nc)
        tb.style = 'Light Grid Accent 1'
        for j, ct in enumerate(hc):
            c=tb.rows[0].cells[j]; c.text=""
            r=c.paragraphs[0].add_run(_st(ct))
            r.font.bold=True; r.font.size=Pt(10.5); r.font.name='微软雅黑'
            r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        for ri, rd in enumerate(dr):
            for ci, ct in enumerate(rd):
                c=tb.rows[ri+1].cells[ci]; c.text=""
                r=c.paragraphs[0].add_run(_st(ct))
                r.font.size=Pt(10); r.font.name='微软雅黑'
                r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        doc.add_paragraph("")

    def _add_q(self, doc, q, idx):
        qt=q.get("type",""); ct=_st(q.get("content","")); opts=q.get("options",[])
        ans=_st(q.get("answer","")); exp=_st(q.get("explanation",""))
        hi=q.get("has_image",False); ip=q.get("image_path","")
        p=doc.add_paragraph()
        p.paragraph_format.element.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8F9FA"/>'))
        r=p.add_run(f" 题{idx} [{qt}]")
        r.font.bold=True; r.font.size=Pt(12); r.font.color.rgb=RGBColor(0x1a,0x52,0x76)
        r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        if ct:
            p=doc.add_paragraph()
            r=p.add_run("题目："); r.font.bold=True; r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
            r=p.add_run(ct); r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        if hi and ip and os.path.exists(ip):
            try: doc.add_picture(ip, width=Inches(4.5))
            except: pass
        if opts:
            tb=doc.add_table(rows=len(opts)+1, cols=2)
            tb.style='Light Grid Accent 1'
            tb.rows[0].cells[0].text="选项"; tb.rows[0].cells[1].text="内容"
            for j, o in enumerate(opts):
                l=chr(65+j) if j<26 else str(j+1)
                ot=o[2:].strip() if len(o)>2 and o[1] in '.、．' else o
                tb.rows[j+1].cells[0].text=l; tb.rows[j+1].cells[1].text=_st(ot)
        if ans:
            p=doc.add_paragraph()
            p.paragraph_format.element.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="D5F5E3"/>'))
            r=p.add_run("答案："); r.font.bold=True; r.font.color.rgb=RGBColor(0x1e,0x84,0x49)
            r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
            r=p.add_run(ans); r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        if exp:
            p=doc.add_paragraph()
            p.paragraph_format.element.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="EBF5FB"/>'))
            r=p.add_run("解析："); r.font.bold=True; r.font.color.rgb=RGBColor(0x2e,0x86,0xc1)
            r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
            r=p.add_run(exp); r.font.name='微软雅黑'; r.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
        doc.add_paragraph("")

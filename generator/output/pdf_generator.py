import os
import subprocess
import tempfile
import re

class PdfGenerator:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate_from_md(self, md_path, subject_name):
        pdf_path = os.path.join(self.output_dir, f"{subject_name}_期末复习笔记.pdf")

        try:
            result = self._try_weasyprint(md_path, pdf_path)
            if result:
                print(f"[OK] PDF文件已生成: {pdf_path}")
                return pdf_path
        except Exception as e:
            print(f"[WARN] WeasyPrint生成PDF失败: {e}")

        try:
            result = self._try_pandoc(md_path, pdf_path)
            if result:
                print(f"[OK] PDF文件已生成(pandoc): {pdf_path}")
                return pdf_path
        except Exception as e:
            print(f"[WARN] Pandoc生成PDF失败: {e}")

        try:
            result = self._try_reportlab(md_path, pdf_path, subject_name)
            if result:
                print(f"[OK] PDF文件已生成(reportlab): {pdf_path}")
                return pdf_path
        except Exception as e:
            print(f"[WARN] ReportLab生成PDF失败: {e}")

        print(f"[ERROR] 所有PDF生成方式均失败")
        return None

    def _try_pandoc(self, md_path, pdf_path):
        try:
            result = subprocess.run(
                ["pandoc", md_path, "-o", pdf_path,
                 "--pdf-engine=xelatex",
                 "-V", "CJKmainfont=SimSun",
                 "-V", "geometry:margin=2.5cm"],
                capture_output=True, text=True, timeout=120
            )
            return result.returncode == 0 and os.path.exists(pdf_path)
        except FileNotFoundError:
            return False

    def _try_weasyprint(self, md_path, pdf_path):
        try:
            import markdown
            from weasyprint import HTML

            with open(md_path, "r", encoding="utf-8") as f:
                md_content = f.read()

            html_content = markdown.markdown(
                md_content,
                extensions=["tables", "fenced_code", "toc", "attr_list", "md_in_html"]
            )

            full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@page {{
    size: A4;
    margin: 2.5cm;
    @bottom-center {{
        content: counter(page);
        font-size: 9pt;
        color: #999;
    }}
}}

body {{
    font-family: "Microsoft YaHei", "SimHei", "SimSun", sans-serif;
    font-size: 11pt;
    line-height: 1.8;
    color: #333;
}}

h1 {{
    color: #1a5276;
    border-bottom: 3px solid #1a5276;
    padding-bottom: 8px;
    margin-top: 30px;
    margin-bottom: 15px;
    font-size: 22pt;
    page-break-before: always;
}}
h1:first-of-type {{
    page-break-before: avoid;
}}

h2 {{
    color: #2e86c1;
    border-bottom: 2px solid #2e86c1;
    padding-bottom: 5px;
    margin-top: 25px;
    margin-bottom: 12px;
    font-size: 16pt;
}}

h3 {{
    color: #2874a6;
    border-left: 4px solid #2874a6;
    padding-left: 10px;
    margin-top: 20px;
    margin-bottom: 10px;
    font-size: 13pt;
}}

h4 {{
    color: #3498db;
    margin-top: 15px;
    margin-bottom: 8px;
    font-size: 12pt;
}}

p {{
    margin: 8px 0;
    text-align: justify;
}}

strong {{
    color: #c0392b;
    font-weight: 700;
}}

em {{
    color: #2e86c1;
    font-style: italic;
}}

img {{
    max-width: 90%;
    height: auto;
    margin: 15px auto;
    display: block;
    border: 1px solid #ddd;
    border-radius: 4px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}}

table {{
    border-collapse: collapse;
    width: 100%;
    margin: 15px 0;
    font-size: 10pt;
    box-shadow: 0 2px 8px rgba(0,0,0,0.05);
}}

th {{
    background-color: #2e86c1;
    color: white;
    padding: 10px 12px;
    text-align: left;
    font-weight: 600;
}}

td {{
    padding: 8px 12px;
    border-bottom: 1px solid #e0e0e0;
}}

tr:nth-child(even) {{
    background-color: #f8f9fa;
}}

tr:hover {{
    background-color: #ebf5fb;
}}

blockquote {{
    margin: 12px 0;
    padding: 10px 15px;
    border-radius: 6px;
    font-size: 10.5pt;
}}

details {{
    margin: 8px 0;
    padding: 10px 15px;
    background-color: #f8f9fa;
    border: 1px solid #e0e0e0;
    border-radius: 6px;
}}

summary {{
    cursor: pointer;
    font-weight: 600;
    color: #2e86c1;
}}

code {{
    background-color: #f4f4f4;
    padding: 2px 6px;
    border-radius: 3px;
    font-size: 10pt;
    font-family: "Consolas", "Courier New", monospace;
}}

hr {{
    border: none;
    border-top: 2px solid #e0e0e0;
    margin: 25px 0;
}}

ul, ol {{
    padding-left: 25px;
    margin: 8px 0;
}}

li {{
    margin: 4px 0;
}}

/* Highlight boxes */
blockquote.warning {{
    background-color: #FFF3CD;
    border-left: 4px solid #FFC107;
}}

blockquote.danger {{
    background-color: #FADBD8;
    border-left: 4px solid #E74C3C;
}}

blockquote.tip {{
    background-color: #D5F5E3;
    border-left: 4px solid #27AE60;
}}
</style>
</head>
<body>
{html_content}
</body>
</html>"""

            HTML(string=full_html, base_url=os.path.dirname(md_path)).write_pdf(pdf_path)
            return os.path.exists(pdf_path)
        except ImportError:
            return False

    def _try_reportlab(self, md_path, pdf_path, subject_name):
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.lib.units import cm
            from reportlab.lib import colors
            from xml.sax.saxutils import escape as xml_escape

            font_paths = [
                "C:/Windows/Fonts/msyh.ttc",
                "C:/Windows/Fonts/simsun.ttc",
                "C:/Windows/Fonts/simhei.ttf",
            ]

            font_name = None
            for fp in font_paths:
                if os.path.exists(fp):
                    try:
                        font_name = os.path.splitext(os.path.basename(fp))[0]
                        pdfmetrics.registerFont(TTFont(font_name, fp))
                        break
                    except Exception:
                        continue

            if not font_name:
                font_name = "Helvetica"

            doc = SimpleDocTemplate(
                pdf_path, pagesize=A4,
                leftMargin=2.5*cm, rightMargin=2.5*cm,
                topMargin=2.5*cm, bottomMargin=2.5*cm
            )

            styles = getSampleStyleSheet()
            styles.add(ParagraphStyle(name='CT', fontName=font_name, fontSize=22, leading=32, spaceAfter=15, textColor=colors.HexColor('#1a5276')))
            styles.add(ParagraphStyle(name='CH2', fontName=font_name, fontSize=16, leading=24, spaceAfter=10, spaceBefore=20, textColor=colors.HexColor('#2e86c1')))
            styles.add(ParagraphStyle(name='CH3', fontName=font_name, fontSize=13, leading=20, spaceAfter=8, spaceBefore=15, textColor=colors.HexColor('#2874a6')))
            styles.add(ParagraphStyle(name='CB', fontName=font_name, fontSize=11, leading=18, spaceAfter=6))
            styles.add(ParagraphStyle(name='CBold', fontName=font_name, fontSize=11, leading=18, spaceAfter=6, textColor=colors.HexColor('#c0392b')))

            with open(md_path, "r", encoding="utf-8") as f:
                md_content = f.read()

            def sx(text):
                text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
                return xml_escape(text)

            story = []
            for line in md_content.split("\n"):
                line = line.strip()
                if not line:
                    story.append(Spacer(1, 6))
                    continue

                if line.startswith("# ") and not line.startswith("## "):
                    story.append(Paragraph(sx(line[2:]), styles['CT']))
                elif line.startswith("## "):
                    story.append(Paragraph(sx(line[3:]), styles['CH2']))
                elif line.startswith("### "):
                    story.append(Paragraph(sx(line[4:]), styles['CH3']))
                elif line.startswith("---"):
                    story.append(Spacer(1, 10))
                elif line.startswith("| "):
                    pass
                elif line.startswith("!["):
                    pass
                else:
                    text = line.replace("**", "").replace("*", "").replace("`", "")
                    text = sx(text)
                    if text:
                        try:
                            story.append(Paragraph(text, styles['CB']))
                        except Exception:
                            pass

            doc.build(story)
            return os.path.exists(pdf_path)
        except Exception as e:
            print(f"[ERROR] ReportLab生成失败: {e}")
            return False

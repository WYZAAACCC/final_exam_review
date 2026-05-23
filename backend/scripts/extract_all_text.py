"""Extract text from ALL test documents — .doc, .docx, .ppt, .pptx, .pdf, .txt."""
import os
import re
import sys

TEST_DIR = r"D:\finalexam\测试"
OUT_DIR = os.path.join(TEST_DIR, "_extracted")
os.makedirs(OUT_DIR, exist_ok=True)


def extract_docx(filepath: str) -> str:
    """Extract text from .docx files."""
    try:
        from docx import Document
        doc = Document(filepath)
        lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        # Also check tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    t = cell.text.strip()
                    if t:
                        lines.append(t)
        return "\n".join(lines)
    except Exception as e:
        return f"[ERROR: {e}]"


def extract_doc_raw(filepath: str) -> str:
    """Extract text from .doc files by reading raw binary.

    .doc (OLE2 compound document) stores text in UTF-16LE within
    the WordDocument stream. This method does a raw scan for
    Chinese/ASCII text sequences.
    """
    try:
        with open(filepath, "rb") as f:
            raw = f.read()
    except Exception as e:
        return f"[ERROR reading file: {e}]"

    # Strategy 1: decode entire file as UTF-16LE, keep Chinese runs
    try:
        text = raw.decode("utf-16-le", errors="ignore")
        # Filter: keep runs with at least 2 consecutive Chinese chars
        # or printable text blocks
        cleaned = []
        buf = []
        for ch in text:
            if ch.isprintable() or ch in "\n\r\t":
                buf.append(ch)
            elif ch == "\x00":
                buf.append(" ")
            else:
                if buf:
                    line = "".join(buf).strip()
                    if len(line) > 2:
                        cleaned.append(line)
                    buf = []
        if buf:
            line = "".join(buf).strip()
            if len(line) > 2:
                cleaned.append(line)
        result = "\n".join(cleaned)
        if len(result) > 200:
            return result
    except Exception:
        pass

    # Strategy 2: scan for printable char sequences
    result_parts = []
    i = 0
    while i < len(raw) - 1:
        # Check for ASCII printable + NUL (UTF-16LE ASCII)
        chunk = []
        while i < len(raw) - 1:
            b = raw[i]
            if 0x20 <= b <= 0x7e:
                if i + 1 < len(raw) and raw[i + 1] == 0x00:
                    chunk.append(chr(b))
                    i += 2
                else:
                    break
            elif b >= 0x80:
                # Possibly Chinese UTF-16LE
                if i + 1 < len(raw):
                    val = b | (raw[i + 1] << 8)
                    if 0x4e00 <= val <= 0x9fff or 0x3000 <= val <= 0x303f or 0xff00 <= val <= 0xffef:
                        chunk.append(chr(val))
                        i += 2
                    else:
                        break
                else:
                    break
            else:
                break

        if len(chunk) > 5:
            result_parts.append("".join(chunk))
        i += 1

    result2 = "\n".join(result_parts)
    if len(result2) > len(result):
        return result2
    return result


def extract_pptx(filepath: str) -> str:
    """Extract text from .pptx and .ppt files using python-pptx."""
    try:
        from pptx import Presentation
        prs = Presentation(filepath)
        lines = []
        for slide_num, slide in enumerate(prs.slides, 1):
            slide_text = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if t:
                            slide_text.append(t)
                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            t = cell.text.strip()
                            if t:
                                slide_text.append(t)
            if slide_text:
                lines.append(f"--- Slide {slide_num} ---")
                lines.extend(slide_text)
        return "\n".join(lines)
    except Exception as e:
        # .ppt (old format) may not work with python-pptx
        # Try raw extraction
        if "not a PowerPoint file" in str(e).lower() or "package" in str(e).lower():
            return extract_doc_raw(filepath)
        return f"[ERROR: {e}]"


def extract_pdf(filepath: str) -> str:
    """Extract text from PDF files."""
    # Try pdfplumber first
    try:
        import pdfplumber
        with pdfplumber.open(filepath) as pdf:
            lines = []
            for page_num, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                if text and text.strip():
                    lines.append(f"--- Page {page_num} ---")
                    lines.append(text.strip())
            result = "\n".join(lines)
            if len(result) > 200:
                return result
    except Exception:
        pass

    # Try PyMuPDF
    try:
        import fitz
        doc = fitz.open(filepath)
        lines = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            if text and text.strip():
                lines.append(f"--- Page {page_num + 1} ---")
                lines.append(text.strip())
        doc.close()
        result = "\n".join(lines)
        if len(result) > 200:
            return result
    except Exception:
        pass

    return "[NO TEXT EXTRACTED - may be image-based PDF]"


def extract_all():
    """Extract text from all files in test directory."""
    results = {}

    for fname in sorted(os.listdir(TEST_DIR)):
        fpath = os.path.join(TEST_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        # Skip temp files and previously extracted
        if fname.startswith("~$") or fname.startswith("_extracted") or fname.startswith("_temp"):
            continue

        ext = os.path.splitext(fname)[1].lower()
        size_kb = os.path.getsize(fpath) / 1024

        print(f"  [{ext}] {fname} ({size_kb:.1f} KB) ... ", end="", flush=True)

        if ext == ".docx":
            text = extract_docx(fpath)
        elif ext == ".doc":
            text = extract_doc_raw(fpath)
        elif ext in (".ppt", ".pptx"):
            text = extract_pptx(fpath)
        elif ext == ".pdf":
            text = extract_pdf(fpath)
        elif ext == ".txt":
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        else:
            print(f"SKIP (unknown format)")
            continue

        if text and not text.startswith("[ERROR") and not text.startswith("[NO TEXT"):
            clean_text = text.strip()
            if len(clean_text) > 50:
                print(f"{len(clean_text)} chars OK")
                results[fname] = clean_text

                # Save extracted text
                out_name = f"_extracted_{os.path.splitext(fname)[0]}.txt"
                out_name = out_name.replace("&", "and").replace("《", "").replace("》", "")
                out_path = os.path.join(OUT_DIR, out_name)
                try:
                    with open(out_path, "w", encoding="utf-8") as f:
                        f.write(clean_text)
                except Exception:
                    pass
            else:
                print(f"TOO SHORT ({len(clean_text)} chars)")
        else:
            print(f"FAILED - {text[:80] if text else 'empty'}")

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("  TEXT EXTRACTION FROM ALL TEST FILES")
    print("=" * 60)
    print()

    results = extract_all()

    print()
    print("=" * 60)
    total_chars = sum(len(v) for v in results.values())
    print(f"  Extracted from {len(results)}/{34} non-temp files")
    print(f"  Total: {total_chars:,} characters (~{total_chars // 1000}K)")
    print(f"  Output: {OUT_DIR}")
    print("=" * 60)

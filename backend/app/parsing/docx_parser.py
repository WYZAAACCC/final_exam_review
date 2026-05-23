"""Extract raw text from DOCX files using python-docx."""

from docx import Document


def extract_text(file_path: str) -> str:
    """Extract all text from a DOCX file, paragraphs separated by newlines."""
    doc = Document(file_path)
    lines = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    return "\n".join(lines)

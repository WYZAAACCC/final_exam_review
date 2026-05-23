"""Extract raw text from PDF files using pdfplumber (primary) and PyMuPDF (fallback)."""

import fitz  # PyMuPDF


def extract_text(file_path: str) -> str:
    """Extract all text from a PDF file. Tries pdfplumber first, falls back to PyMuPDF."""
    # Try pdfplumber first for better layout handling
    try:
        import pdfplumber
        with pdfplumber.open(file_path) as pdf:
            parts = []
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    parts.append(text)
            if parts:
                return "\n\n".join(parts)
    except Exception:
        pass

    # Fallback to PyMuPDF
    doc = fitz.open(file_path)
    parts = []
    for page in doc:
        text = page.get_text()
        if text:
            parts.append(text)
    doc.close()
    return "\n\n".join(parts)

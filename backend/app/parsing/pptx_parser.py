"""Extract text and images from PPTX files."""
import os
import zipfile
import shutil
from xml.etree import ElementTree as ET


class PptxParser:
    """Parse PPTX files to extract text and embedded images."""

    def parse(self, file_path: str, image_dir: str = "") -> dict:
        """Extract text and images from a PPTX file."""
        result = {
            "file_name": os.path.basename(file_path),
            "type": "pptx",
            "text": "",
            "images": [],
            "slides": [],
        }

        os.makedirs(image_dir, exist_ok=True)

        try:
            with zipfile.ZipFile(file_path, "r") as z:
                # Extract images
                base_name = os.path.splitext(os.path.basename(file_path))[0]
                for name in z.namelist():
                    if name.startswith("ppt/media/") and not name.endswith("/"):
                        ext = os.path.splitext(name)[1].lower()
                        if ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff"):
                            out_name = f"{base_name}_{os.path.basename(name)}"
                            out_path = os.path.join(image_dir, out_name)
                            if not os.path.exists(out_path):
                                with z.open(name) as src, open(out_path, "wb") as dst:
                                    shutil.copyfileobj(src, dst)
                            result["images"].append(out_name)

                # Extract text from slides
                slide_texts = []
                slide_files = sorted(
                    [n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")],
                    key=lambda n: int("".join(c for c in n if c.isdigit()) or "0"),
                )

                for sf in slide_files:
                    with z.open(sf) as f:
                        tree = ET.parse(f)
                    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
                    texts = []
                    for t_elem in tree.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t"):
                        if t_elem.text:
                            texts.append(t_elem.text)
                    slide_text = " ".join(texts).strip()
                    if slide_text:
                        slide_texts.append(slide_text)

                result["text"] = "\n\n".join(slide_texts)
                result["slides"] = slide_texts

        except Exception as e:
            result["error"] = str(e)
            result["text"] = ""

        return result

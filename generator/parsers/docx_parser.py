import os
import zipfile
from docx import Document
import subprocess
import tempfile
import threading
import pythoncom

_DOC_LOCK = threading.Lock()

def _run_com_with_timeout(func, timeout=60):
    result_holder = [None]
    error_holder = [None]

    def _worker():
        try:
            result_holder[0] = func()
        except Exception as e:
            error_holder[0] = e

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout)

    if t.is_alive():
        print(f"[WARN] COM操作超时({timeout}秒)")
        return None

    if error_holder[0]:
        raise error_holder[0]
    return result_holder[0]

class DocxParser:
    def parse(self, file_path, output_image_dir):
        result = {
            "type": "docx",
            "file_name": os.path.basename(file_path),
            "paragraphs": [],
            "images": [],
            "text": ""
        }

        os.makedirs(output_image_dir, exist_ok=True)
        ext = os.path.splitext(file_path)[1].lower()

        converted_path = None
        if ext == ".doc":
            converted_path = self._convert_doc_to_docx(file_path, output_image_dir)
            if converted_path is None:
                text = self._extract_doc_text_fallback(file_path)
                result["text"] = text if text else "[无法解析此.doc文件]"
                return result
            file_path = converted_path

        try:
            doc = Document(file_path)
        except Exception as e:
            result["text"] = f"[文档打开失败: {e}]"
            return result

        all_text_parts = []
        img_index = 0

        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                result["paragraphs"].append(text)
                all_text_parts.append(text)

        for table in doc.tables:
            table_text = self._parse_table(table)
            if table_text:
                all_text_parts.append(table_text)

        try:
            img_index = self._extract_images_from_docx(file_path, output_image_dir, result, img_index)
        except Exception as e:
            print(f"[WARN] Word图片提取失败: {e}")

        result["text"] = "\n\n".join(all_text_parts)
        return result

    def _parse_table(self, table):
        rows_text = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows_text.append(" | ".join(cells))
        return "\n".join(rows_text) if rows_text else ""

    def _extract_images_from_docx(self, file_path, output_image_dir, result, img_index):
        base_name = os.path.splitext(result.get("file_name", "unknown"))[0]

        with zipfile.ZipFile(file_path, 'r') as z:
            image_files = [f for f in z.namelist() if f.startswith('word/media/')]

            for img_file in image_files:
                try:
                    img_data = z.read(img_file)
                    original_ext = os.path.splitext(img_file)[1]
                    if not original_ext:
                        original_ext = ".png"

                    img_filename = f"{base_name}_img{img_index}{original_ext}"
                    img_path = os.path.join(output_image_dir, img_filename)

                    with open(img_path, "wb") as f:
                        f.write(img_data)

                    result["images"].append({
                        "path": img_path,
                        "filename": img_filename,
                        "index": img_index
                    })
                    img_index += 1
                except Exception as e:
                    print(f"[WARN] 提取图片 {img_file} 失败: {e}")

        return img_index

    def _convert_doc_to_docx(self, doc_path, output_image_dir):
        if not _DOC_LOCK.acquire(timeout=10):
            print(f"[WARN] DOC转换锁获取超时，跳过: {os.path.basename(doc_path)}")
            return None

        abs_path = os.path.abspath(doc_path)
        temp_dir = tempfile.mkdtemp()
        docx_path = os.path.join(temp_dir, "converted.docx")
        abs_docx_path = os.path.abspath(docx_path)

        def _com_convert():
            pythoncom.CoInitialize()
            try:
                import win32com.client
                word = win32com.client.Dispatch("Word.Application")
                word.Visible = False
                word.DisplayAlerts = False
                doc = word.Documents.Open(abs_path)
                doc.SaveAs2(abs_docx_path, FileFormat=16)
                doc.Close(False)
                word.Quit()
                return docx_path
            finally:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        try:
            result = _run_com_with_timeout(_com_convert, timeout=90)
            if result and os.path.exists(result):
                print(f"[OK] .doc转换成功: {os.path.basename(doc_path)}")
                return result
        except ImportError:
            pass
        except Exception as e:
            print(f"[WARN] win32com转换失败: {e}")
        finally:
            _DOC_LOCK.release()

        try:
            result = subprocess.run(
                ["soffice", "--headless", "--convert-to", "docx",
                 "--outdir", temp_dir, abs_path],
                capture_output=True, text=True, timeout=60
            )
            if result.returncode == 0 and os.path.exists(docx_path):
                print(f"[OK] LibreOffice转换成功: {os.path.basename(doc_path)}")
                return docx_path
        except Exception as e:
            print(f"[WARN] LibreOffice转换失败: {e}")

        return None

    def _extract_doc_text_fallback(self, doc_path):
        if not _DOC_LOCK.acquire(timeout=10):
            print(f"[WARN] DOC文本提取锁获取超时，跳过: {os.path.basename(doc_path)}")
            return None

        abs_path = os.path.abspath(doc_path)
        temp_dir = tempfile.mkdtemp()
        pdf_path = os.path.join(temp_dir, "temp.pdf")
        abs_pdf_path = os.path.abspath(pdf_path)

        def _com_to_pdf():
            pythoncom.CoInitialize()
            try:
                import win32com.client
                word = win32com.client.Dispatch("Word.Application")
                word.Visible = False
                word.DisplayAlerts = False
                doc = word.Documents.Open(abs_path)
                doc.SaveAs2(abs_pdf_path, FileFormat=17)
                doc.Close(False)
                word.Quit()
                return pdf_path
            finally:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        try:
            result = _run_com_with_timeout(_com_to_pdf, timeout=90)
            if result and os.path.exists(result):
                import fitz
                pdf_doc = fitz.open(result)
                text_parts = []
                for page in pdf_doc:
                    text_parts.append(page.get_text("text"))
                pdf_doc.close()
                return "\n\n".join(text_parts)
        except Exception as e:
            print(f"[WARN] .doc文本提取失败: {e}")
        finally:
            _DOC_LOCK.release()

        return None

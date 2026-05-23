import os
import base64
import tempfile
import threading
import pythoncom
from pptx import Presentation
from PIL import Image
import io

_PPT_LOCK = threading.Lock()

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

class PptxParser:
    def parse(self, file_path, output_image_dir):
        result = {
            "type": "pptx",
            "file_name": os.path.basename(file_path),
            "slides": [],
            "images": [],
            "text": ""
        }

        os.makedirs(output_image_dir, exist_ok=True)
        ext = os.path.splitext(file_path)[1].lower()

        if ext == ".ppt":
            converted = self._convert_ppt_to_pptx(file_path)
            if converted:
                file_path = converted
            else:
                text = self._extract_ppt_text_fallback(file_path)
                result["text"] = text if text else "[无法解析此.ppt文件]"
                return result

        try:
            prs = Presentation(file_path)
        except Exception as e:
            result["text"] = f"[PPT打开失败: {e}]"
            return result

        all_text_parts = []
        img_index = 0

        for slide_num, slide in enumerate(prs.slides, 1):
            slide_text_parts = []
            slide_images = []

            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        text = para.text.strip()
                        if text:
                            slide_text_parts.append(text)

                if shape.shape_type == 13:
                    try:
                        image = shape.image
                        image_bytes = image.blob
                        ext_img = image.content_type.split("/")[-1]
                        if ext_img == "jpeg":
                            ext_img = "jpg"

                        img_filename = f"{os.path.splitext(result['file_name'])[0]}_slide{slide_num}_img{img_index}.{ext_img}"
                        img_path = os.path.join(output_image_dir, img_filename)

                        with open(img_path, "wb") as f:
                            f.write(image_bytes)

                        slide_images.append({
                            "path": img_path,
                            "filename": img_filename,
                            "slide": slide_num,
                            "index": img_index
                        })
                        img_index += 1
                    except Exception as e:
                        print(f"[WARN] PPT图片提取失败: {e}")

            slide_text = "\n".join(slide_text_parts)
            result["slides"].append({
                "slide_number": slide_num,
                "text": slide_text,
                "images": slide_images
            })
            all_text_parts.append(f"--- 幻灯片 {slide_num} ---\n{slide_text}")
            result["images"].extend(slide_images)

        result["text"] = "\n\n".join(all_text_parts)
        return result

    def _convert_ppt_to_pptx(self, ppt_path):
        if not _PPT_LOCK.acquire(timeout=10):
            print(f"[WARN] PPT转换锁获取超时，跳过: {os.path.basename(ppt_path)}")
            return None

        abs_path = os.path.abspath(ppt_path)
        temp_dir = tempfile.mkdtemp()
        pptx_path = os.path.join(temp_dir, "converted.pptx")
        abs_pptx_path = os.path.abspath(pptx_path)

        def _com_convert():
            pythoncom.CoInitialize()
            try:
                import win32com.client
                powerpoint = win32com.client.Dispatch("PowerPoint.Application")
                powerpoint.Visible = 1
                presentation = powerpoint.Presentations.Open(abs_path, WithWindow=False)
                presentation.SaveAs(abs_pptx_path, FileFormat=24)
                presentation.Close()
                powerpoint.Quit()
                return pptx_path
            finally:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        try:
            result = _run_com_with_timeout(_com_convert, timeout=120)
            if result and os.path.exists(result):
                print(f"[OK] .ppt转换成功: {os.path.basename(ppt_path)}")
                return result
        except ImportError:
            pass
        except Exception as e:
            print(f"[WARN] win32com PPT转换失败: {e}")
        finally:
            _PPT_LOCK.release()

        try:
            import subprocess
            result = subprocess.run(
                ["soffice", "--headless", "--convert-to", "pptx",
                 "--outdir", temp_dir, abs_path],
                capture_output=True, text=True, timeout=60
            )
            if result.returncode == 0 and os.path.exists(pptx_path):
                print(f"[OK] LibreOffice PPT转换成功: {os.path.basename(ppt_path)}")
                return pptx_path
        except Exception as e:
            print(f"[WARN] LibreOffice PPT转换失败: {e}")

        return None

    def _extract_ppt_text_fallback(self, ppt_path):
        if not _PPT_LOCK.acquire(timeout=10):
            print(f"[WARN] PPT文本提取锁获取超时，跳过: {os.path.basename(ppt_path)}")
            return None

        abs_path = os.path.abspath(ppt_path)

        def _com_extract():
            pythoncom.CoInitialize()
            try:
                import win32com.client
                powerpoint = win32com.client.Dispatch("PowerPoint.Application")
                powerpoint.Visible = 1
                presentation = powerpoint.Presentations.Open(abs_path, WithWindow=False)

                text_parts = []
                for i in range(1, presentation.Slides.Count + 1):
                    slide = presentation.Slides(i)
                    slide_text = []
                    for j in range(1, slide.Shapes.Count + 1):
                        shape = slide.Shapes(j)
                        if shape.HasTextFrame:
                            slide_text.append(shape.TextFrame.TextRange.Text)
                    text_parts.append(f"--- 幻灯片 {i} ---\n" + "\n".join(slide_text))

                presentation.Close()
                powerpoint.Quit()
                return "\n\n".join(text_parts)
            finally:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        try:
            result = _run_com_with_timeout(_com_extract, timeout=120)
            return result
        except Exception as e:
            print(f"[WARN] PPT文本提取失败: {e}")
            return None
        finally:
            _PPT_LOCK.release()

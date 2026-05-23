import os
import fitz
from PIL import Image
import io

class PdfParser:
    def parse(self, file_path, output_image_dir):
        result = {
            "type": "pdf",
            "file_name": os.path.basename(file_path),
            "pages": [],
            "images": [],
            "text": ""
        }

        os.makedirs(output_image_dir, exist_ok=True)
        try:
            doc = fitz.open(file_path)
        except Exception as e:
            result["text"] = f"[PDF打开失败: {e}]"
            return result

        try:
            all_text_parts = []
            img_index = 0

            for page_num in range(len(doc)):
                try:
                    page = doc[page_num]
                    page_text = page.get_text("text")
                except Exception as e:
                    print(f"[WARN] PDF第{page_num+1}页读取失败: {e}")
                    continue

                page_images = []
                try:
                    image_list = page.get_images(full=True)
                except Exception:
                    image_list = []

                for img_info in image_list:
                    try:
                        xref = img_info[0]
                        base_image = doc.extract_image(xref)
                        if base_image:
                            image_bytes = base_image["image"]
                            ext = base_image.get("ext", "png")

                            img_filename = f"{os.path.splitext(result['file_name'])[0]}_page{page_num+1}_img{img_index}.{ext}"
                            img_path = os.path.join(output_image_dir, img_filename)

                            with open(img_path, "wb") as f:
                                f.write(image_bytes)

                            page_images.append({
                                "path": img_path,
                                "filename": img_filename,
                                "page": page_num + 1,
                                "index": img_index
                            })
                            img_index += 1
                    except Exception as e:
                        print(f"[WARN] PDF图片提取失败: {e}")

                result["pages"].append({
                    "page_number": page_num + 1,
                    "text": page_text,
                    "images": page_images
                })
                all_text_parts.append(f"--- 第 {page_num+1} 页 ---\n{page_text}")
                result["images"].extend(page_images)

            result["text"] = "\n\n".join(all_text_parts)
        except Exception as e:
            result["text"] = f"[PDF解析异常: {e}]"
        finally:
            doc.close()
        return result

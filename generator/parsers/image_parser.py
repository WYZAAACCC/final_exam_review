import os
import base64
from PIL import Image
import io

class ImageParser:
    def parse(self, file_path, output_image_dir):
        result = {
            "type": "image",
            "file_name": os.path.basename(file_path),
            "images": [],
            "text": ""
        }

        os.makedirs(output_image_dir, exist_ok=True)

        try:
            img = Image.open(file_path)
            img.verify()
            img = Image.open(file_path)

            base_name = os.path.splitext(result["file_name"])[0]
            ext = os.path.splitext(file_path)[1].lower()
            if ext in (".jpg", ".jpeg"):
                ext = ".jpg"
            else:
                ext = ".png"

            img_filename = f"{base_name}{ext}"
            img_path = os.path.join(output_image_dir, img_filename)

            img.save(img_path)
            result["images"].append({
                "path": img_path,
                "filename": img_filename,
                "index": 0
            })
            result["text"] = f"[图片文件: {result['file_name']}]"

        except Exception as e:
            result["text"] = f"[图片解析失败: {e}]"

        return result

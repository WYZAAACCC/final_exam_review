from .pptx_parser import PptxParser
from .pdf_parser import PdfParser
from .docx_parser import DocxParser
from .image_parser import ImageParser
import os
from ..config import SUPPORTED_EXTENSIONS

PARSER_MAP = {
    ".ppt": PptxParser,
    ".pptx": PptxParser,
    ".pdf": PdfParser,
    ".doc": DocxParser,
    ".docx": DocxParser,
    ".jpg": ImageParser,
    ".jpeg": ImageParser,
    ".png": ImageParser,
    ".bmp": ImageParser,
    ".gif": ImageParser,
    ".tiff": ImageParser,
}

def get_parser(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    parser_class = PARSER_MAP.get(ext)
    if parser_class:
        return parser_class()
    return None

def parse_file(file_path, output_image_dir):
    parser = get_parser(file_path)
    if parser is None:
        print(f"[WARN] 不支持的文件格式: {file_path}")
        return None
    return parser.parse(file_path, output_image_dir)

def parse_directory(directory, output_image_dir, max_workers=4):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = []
    files = []
    for root, dirs, filenames in os.walk(directory):
        for fname in filenames:
            if fname.startswith("~$"):
                continue
            fpath = os.path.join(root, fname)
            ext = os.path.splitext(fname)[1].lower()
            if ext in SUPPORTED_EXTENSIONS:
                files.append(fpath)

    print(f"[INFO] 发现 {len(files)} 个支持的文件")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {}
        for fpath in files:
            future = executor.submit(parse_file, fpath, output_image_dir)
            future_map[future] = fpath

        for future in as_completed(future_map, timeout=600):
            fpath = future_map[future]
            try:
                result = future.result(timeout=120)
                if result:
                    result["file_path"] = fpath
                    results.append(result)
                    print(f"[OK] 解析完成: {os.path.basename(fpath)}")
            except TimeoutError:
                print(f"[ERROR] 解析超时: {os.path.basename(fpath)}")
            except Exception as e:
                print(f"[ERROR] 解析失败 {os.path.basename(fpath)}: {e}")

    return results

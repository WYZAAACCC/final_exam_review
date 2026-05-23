import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_KEY_FILE = os.path.join(BASE_DIR, "apykey.txt")

def get_api_key():
    if os.path.exists(API_KEY_FILE):
        with open(API_KEY_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return os.environ.get("DEEPSEEK_API_KEY", "")

DEEPSEEK_API_KEY = get_api_key()
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

DEEPSEEK_FLASH_MODEL = "deepseek-chat"
DEEPSEEK_PRO_MODEL = "deepseek-reasoner"

DEEPSEEK_MODEL = DEEPSEEK_FLASH_MODEL

SUPPORTED_EXTENSIONS = {
    ".ppt", ".pptx", ".pdf", ".doc", ".docx",
    ".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff"
}

COURSEWARE_KEYWORDS = ["第", "章", "课件", "讲义", "lecture", "chapter"]
EXERCISE_KEYWORDS = ["习题", "练习", "题库", "练习题", "自测", "exercise"]
EXAM_KEYWORDS = ["期末", "考试", "试题", "试卷", "真题", "exam"]
SUMMARY_KEYWORDS = ["总结", "复习", "大纲", "提纲", "summary", "review"]
IMAGE_KEYWORDS = ["图", "图片", "图形", "image", "figure"]

QUESTION_TYPES = ["选择题", "填空题", "判断题", "简答题", "计算题", "大题"]

MAX_LLM_TOKENS = 6000
MAX_LLM_TOKENS_FLASH = 4000
MAX_LLM_TOKENS_PRO = 8000
LLM_TEMPERATURE = 0.3
LLM_TIMEOUT = 60

MAX_CONCURRENT_LLM_CALLS = 5
MAX_CONCURRENT_PARSERS = 4

QUESTIONS_PER_CHAPTER = 5

IMAGE_DPI = 150

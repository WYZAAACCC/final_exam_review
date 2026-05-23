"""DeepSeek API configuration - reads from settings / .env."""
from config.settings import settings

DEEPSEEK_API_KEY = settings.deepseek_api_key
DEEPSEEK_BASE_URL = settings.deepseek_base_url
DEEPSEEK_MODEL = settings.deepseek_model
MAX_CONCURRENT = settings.max_concurrent_llm

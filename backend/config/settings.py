from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    app_name: str = "期末复习系统 API"
    app_version: str = "2.0.0"
    debug: bool = True

    database_url: str = "sqlite+aiosqlite:///" + str(
        Path(__file__).resolve().parent.parent / "quiz.db"
    )

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    secret_key: str = "exam-review-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    video_dir: str = str(Path(__file__).resolve().parent.parent.parent / "video")
    upload_dir: str = str(Path(__file__).resolve().parent.parent / "uploads")
    output_dir: str = str(Path(__file__).resolve().parent.parent.parent / "output")

    max_concurrent_llm: int = 10
    import_batch_size: int = 200

    class Config:
        env_file = str(Path(__file__).resolve().parent.parent.parent / ".env")
        env_file_encoding = "utf-8"


settings = Settings()

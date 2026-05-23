from datetime import datetime
from pydantic import BaseModel, Field


class QuestionOut(BaseModel):
    id: int
    subject: str
    chapter: str
    knowledge_point: str
    question_type: str
    question_text: str
    option_a: str = ""
    option_b: str = ""
    option_c: str = ""
    option_d: str = ""
    correct_answer: str = ""
    explanation: str = ""
    exam_year: str = ""
    image_paths: str = ""
    has_images: int = 0
    error_rate: float | None = None
    source_file: str = ""

    class Config:
        from_attributes = True


class QuestionListOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[QuestionOut]


class AnswerSubmit(BaseModel):
    user_answer: str = Field(..., min_length=1, max_length=5000)


class AnswerResult(BaseModel):
    question_id: int
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str = ""

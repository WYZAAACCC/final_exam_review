from datetime import datetime
from pydantic import BaseModel, Field


class QuizStartRequest(BaseModel):
    mode: str = Field(..., description="normal / random / sprint / wrong / chapter / knowledge")
    subject: str | None = None
    chapter: str | None = None
    knowledge_point: str | None = None
    question_type: str | None = None
    count: int | None = Field(default=None, le=200)


class QuizStartResponse(BaseModel):
    quiz_id: int
    mode: str
    total_questions: int
    questions: list[int]  # question IDs


class QuizSubmitRequest(BaseModel):
    question_id: int
    user_answer: str
    current_index: int = 0


class QuizSubmitResponse(BaseModel):
    question_id: int
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    current_index: int
    total_questions: int


class QuizCompleteResponse(BaseModel):
    quiz_id: int
    mode: str
    total_questions: int
    correct_count: int
    wrong_count: int
    accuracy: float
    completed_at: datetime | None = None

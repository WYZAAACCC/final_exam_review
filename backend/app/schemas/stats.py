from pydantic import BaseModel


class StatsOverview(BaseModel):
    total_answered: int
    total_correct: int
    accuracy: float
    wrong_count: int
    total_questions: int
    quiz_count: int = 0


class SubjectStats(BaseModel):
    code: str
    name: str
    total_answered: int
    total_correct: int
    accuracy: float


class WeakPoint(BaseModel):
    knowledge_point: str
    chapter: str
    subject: str
    wrong_count: int

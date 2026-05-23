from pydantic import BaseModel


class KnowledgePointInfo(BaseModel):
    id: int
    name: str
    question_count: int = 0

    class Config:
        from_attributes = True


class ChapterInfo(BaseModel):
    id: int
    name: str
    sort_order: int = 0
    question_count: int = 0
    knowledge_points: list[KnowledgePointInfo] = []

    class Config:
        from_attributes = True


class SubjectInfo(BaseModel):
    id: int
    code: str
    name: str
    question_count: int = 0

    class Config:
        from_attributes = True


class SubjectDetail(BaseModel):
    id: int
    code: str
    name: str
    question_count: int = 0
    chapters: list[ChapterInfo] = []

    class Config:
        from_attributes = True

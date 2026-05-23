from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Float, DateTime, ForeignKey, UniqueConstraint, Index, func, Boolean,
)
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), nullable=False, unique=True)
    password_hash = Column(String(128), nullable=False)
    display_name = Column(String(100), default="")
    created_at = Column(DateTime, default=func.now())
    last_login = Column(DateTime, nullable=True)


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(20), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, default="")
    icon = Column(String(50), default="")

    chapters = relationship("Chapter", back_populates="subject", order_by="Chapter.sort_order")


class Chapter(Base):
    __tablename__ = "chapters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    name = Column(String(200), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    subject = relationship("Subject", back_populates="chapters")
    knowledge_points = relationship(
        "KnowledgePoint", back_populates="chapter", order_by="KnowledgePoint.sort_order"
    )

    __table_args__ = (UniqueConstraint("subject_id", "name"),)


class KnowledgePoint(Base):
    __tablename__ = "knowledge_points"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    name = Column(String(200), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    chapter = relationship("Chapter", back_populates="knowledge_points")

    __table_args__ = (UniqueConstraint("chapter_id", "name"),)


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    subject = Column(String(20), nullable=False)
    chapter = Column(String(200), nullable=False)
    knowledge_point = Column(String(200), nullable=False)
    question_type = Column(String(20), nullable=False)
    difficulty = Column(String(10), default="medium")
    question_text = Column(Text, nullable=False)
    option_a = Column(Text, default="")
    option_b = Column(Text, default="")
    option_c = Column(Text, default="")
    option_d = Column(Text, default="")
    correct_answer = Column(String(20), nullable=False)
    explanation = Column(Text, default="")
    exam_year = Column(String(20), default="")
    source_file = Column(String(500), default="")
    image_paths = Column(Text, default="")  # JSON array of image file paths
    has_images = Column(Integer, default=0)  # 1 if question references images
    error_rate = Column(Float, nullable=True, default=0.0)
    times_answered = Column(Integer, default=0)
    times_correct = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_q_subject", "subject"),
        Index("idx_q_chapter", "chapter"),
        Index("idx_q_kp", "knowledge_point"),
        Index("idx_q_type", "question_type"),
        Index("idx_q_difficulty", "difficulty"),
        UniqueConstraint(
            "subject", "chapter", "knowledge_point", "question_type",
            "question_text", name="uq_question_dedup",
        ),
    )


class UserAnswer(Base):
    __tablename__ = "user_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    user_answer = Column(String(100), nullable=False)
    is_correct = Column(Integer, nullable=False, default=0)
    answered_at = Column(DateTime, default=func.now())

    question = relationship("Question")

    __table_args__ = (Index("idx_ua_qid", "question_id"), Index("idx_ua_uid", "user_id"))


class WrongAnswer(Base):
    __tablename__ = "wrong_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    incorrect_count = Column(Integer, nullable=False, default=1)
    last_answer = Column(String(100), nullable=False)
    first_wrong_at = Column(DateTime, default=func.now())
    last_wrong_at = Column(DateTime, default=func.now(), onupdate=func.now())

    question = relationship("Question")

    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_wrong_user_question"),
        Index("idx_wa_uid", "user_id"),
    )


class QuizSession(Base):
    __tablename__ = "quiz_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    mode = Column(String(50), nullable=False)
    subject_filter = Column(String(20), nullable=True)
    chapter_filter = Column(String(200), nullable=True)
    kp_filter = Column(String(200), nullable=True)
    total_questions = Column(Integer, nullable=False)
    correct_count = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (Index("idx_qs_uid", "user_id"),)


class VideoAnalysis(Base):
    __tablename__ = "video_analyses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    filename = Column(String(500), nullable=False)
    original_path = Column(String(1000), nullable=False)
    subject = Column(String(100), default="")
    status = Column(String(20), default="uploaded")  # uploaded, extracting, transcribing, analyzing, completed, failed
    duration_seconds = Column(Float, nullable=True)
    audio_path = Column(String(1000), default="")
    transcript_raw = Column(Text, default="")
    transcript_corrected = Column(Text, default="")
    error_message = Column(Text, default="")
    progress = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime, nullable=True)

    key_points = relationship("LectureKeyPoint", back_populates="video_analysis", order_by="LectureKeyPoint.timestamp_seconds")
    screenshots = relationship("VideoScreenshot", back_populates="video_analysis", order_by="VideoScreenshot.timestamp_seconds")

    __table_args__ = (Index("idx_va_uid", "user_id"),)


class LectureKeyPoint(Base):
    __tablename__ = "lecture_key_points"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_analysis_id = Column(Integer, ForeignKey("video_analyses.id"), nullable=False)
    timestamp_seconds = Column(Float, nullable=False)
    timestamp_str = Column(String(20), default="")
    content = Column(Text, nullable=False)
    key_point_type = Column(String(20), default="key_point")  # key_point, difficult_point, exam_focus, emphasis
    confidence = Column(Float, default=0.5)
    related_chapter = Column(String(200), default="")
    related_knowledge_point = Column(String(200), default="")
    related_question_ids = Column(Text, default="")  # JSON array of matched question IDs
    screenshot_paths = Column(Text, default="")
    created_at = Column(DateTime, default=func.now())

    video_analysis = relationship("VideoAnalysis", back_populates="key_points")

    __table_args__ = (Index("idx_lkp_vaid", "video_analysis_id"),)


class VideoScreenshot(Base):
    __tablename__ = "video_screenshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_analysis_id = Column(Integer, ForeignKey("video_analyses.id"), nullable=False)
    timestamp_seconds = Column(Float, nullable=False)
    image_path = Column(String(1000), nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=func.now())

    video_analysis = relationship("VideoAnalysis", back_populates="screenshots")

    __table_args__ = (Index("idx_vs_vaid", "video_analysis_id"),)


class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    subject = Column(String(100), nullable=False)
    material_type = Column(String(30), default="review")  # review, questions, lecture_notes, custom
    title = Column(String(300), nullable=False)
    content_md = Column(Text, default="")
    file_path_md = Column(String(1000), default="")
    file_path_docx = Column(String(1000), default="")
    file_path_pdf = Column(String(1000), default="")
    source_video_id = Column(Integer, nullable=True)
    chapters_covered = Column(Text, default="")
    question_count = Column(Integer, default=0)
    difficulty_level = Column(String(20), default="intermediate")  # beginner, intermediate, advanced
    created_at = Column(DateTime, default=func.now())

    __table_args__ = (Index("idx_sm_uid", "user_id"), Index("idx_sm_subject", "subject"))


class SpacedRepetition(Base):
    __tablename__ = "spaced_repetition"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    ease_factor = Column(Float, nullable=False, default=2.5)
    interval_days = Column(Integer, nullable=False, default=0)
    repetitions = Column(Integer, nullable=False, default=0)
    next_review_at = Column(DateTime, nullable=True)
    last_quality = Column(Integer, nullable=False, default=0)
    last_reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())

    question = relationship("Question")

    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_sr_user_question"),
        Index("idx_sr_uid", "user_id"),
        Index("idx_sr_next", "next_review_at"),
    )


class ExamPlan(Base):
    __tablename__ = "exam_plans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, default=1)
    subject = Column(String(100), nullable=False)
    exam_date = Column(DateTime, nullable=True)
    target_score = Column(Integer, default=85)
    daily_questions = Column(Integer, default=20)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())

    __table_args__ = (Index("idx_ep_uid", "user_id"),)


class AgentTrace(Base):
    __tablename__ = "agent_traces"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trace_id = Column(String(50), nullable=False)
    span_id = Column(String(50), nullable=False)
    parent_id = Column(String(50), default="")
    name = Column(String(200), nullable=False)
    kind = Column(String(20), default="agent_step")  # llm_call, tool_call, agent_step, planner, reflector
    started_at = Column(String(50), default="")
    ended_at = Column(String(50), default="")
    duration_ms = Column(Float, default=0)
    input_summary = Column(Text, default="")
    output_summary = Column(Text, default="")
    model = Column(String(50), default="")
    token_count = Column(Integer, default=0)
    status = Column(String(10), default="ok")  # ok, error
    error = Column(Text, default="")
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=func.now())

    __table_args__ = (
        Index("idx_at_trace", "trace_id"),
        Index("idx_at_kind", "kind"),
        Index("idx_at_created", "created_at"),
    )

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.utcnow()


class MentorProfile(Base):
    __tablename__ = "mentor_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    current_level: Mapped[str] = mapped_column(Text, default="")
    interest_area: Mapped[str] = mapped_column(Text, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    weekly_hours: Mapped[int] = mapped_column(Integer, default=5)
    preferred_language: Mapped[str] = mapped_column(Text, default="English")
    mentor_style: Mapped[str] = mapped_column(Text, default="balanced")
    default_mentor_mode: Mapped[str] = mapped_column(Text, default="senior_mentor")
    learning_preferences_json: Mapped[str] = mapped_column(Text, default="{}")
    strengths_json: Mapped[str] = mapped_column(Text, default="[]")
    weak_areas_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorSession(Base):
    __tablename__ = "mentor_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    mentor_mode: Mapped[str] = mapped_column(Text, default="senior_mentor")
    current_level: Mapped[str] = mapped_column(Text, default="")
    interest_area: Mapped[str] = mapped_column(Text, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    weekly_hours: Mapped[int] = mapped_column(Integer, default=5)
    preferred_language: Mapped[str] = mapped_column(Text, default="English")
    mentor_style: Mapped[str] = mapped_column(Text, default="balanced")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="completed")
    transcript_json: Mapped[str] = mapped_column(Text, default="[]")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")
    summary_text: Mapped[str] = mapped_column(Text, default="")
    main_confusion_or_need: Mapped[str] = mapped_column(Text, default="")
    recommended_next_session_mode: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[str] = mapped_column(Text, default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorTask(Base):
    __tablename__ = "mentor_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("mentor_sessions.id"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(Text, default="medium")
    suggested_time: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(Text, default="todo")
    source: Mapped[str] = mapped_column(Text, default="session_summary")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MentorMemoryNote(Base):
    __tablename__ = "mentor_memory_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("mentor_sessions.id"),
        nullable=True,
    )
    note_type: Mapped[str] = mapped_column(Text, default="summary")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MentorTaskProof(Base):
    __tablename__ = "mentor_task_proofs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_tasks.id"),
        nullable=False,
    )
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("mentor_sessions.id"),
        nullable=True,
    )
    proof_type: Mapped[str] = mapped_column(Text, default="text")
    title: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    evidence_text: Mapped[str] = mapped_column(Text, default="")
    review_json: Mapped[str] = mapped_column(Text, default="{}")
    review_score: Mapped[int] = mapped_column(Integer, default=0)
    review_status: Mapped[str] = mapped_column(Text, default="submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorCheckin(Base):
    __tablename__ = "mentor_checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("mentor_sessions.id"),
        nullable=True,
    )
    checkin_type: Mapped[str] = mapped_column(Text, default="progress")
    progress_summary: Mapped[str] = mapped_column(Text, default="")
    blockers_json: Mapped[str] = mapped_column(Text, default="[]")
    completed_task_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    open_task_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    next_focus: Mapped[str] = mapped_column(Text, default="")
    confidence_level: Mapped[str] = mapped_column(Text, default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MentorTaskEvent(Base):
    __tablename__ = "mentor_task_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_tasks.id"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    old_status: Mapped[str] = mapped_column(Text, default="")
    new_status: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MentorKnowledgeSource(Base):
    __tablename__ = "mentor_knowledge_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    content_hash: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorKnowledgeChunk(Base):
    __tablename__ = "mentor_knowledge_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_knowledge_sources.id"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorLearningPlan(Base):
    __tablename__ = "mentor_learning_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    goal: Mapped[str] = mapped_column(Text, default="")
    interest_area: Mapped[str] = mapped_column(Text, default="")
    current_level: Mapped[str] = mapped_column(Text, default="")
    weeks: Mapped[int] = mapped_column(Integer, default=4)
    plan_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(Text, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorLearningPlanItem(Base):
    __tablename__ = "mentor_learning_plan_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    learning_plan_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_learning_plans.id"),
        nullable=False,
    )
    week_number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    task_type: Mapped[str] = mapped_column(Text, default="learning")
    estimated_hours: Mapped[float] = mapped_column(Float, default=1.0)
    proof_required: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(Text, default="todo")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MentorFeedback(Base):
    __tablename__ = "mentor_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("mentor_sessions.id"),
        nullable=True,
    )
    message_id: Mapped[str] = mapped_column(Text, default="")
    feedback_target: Mapped[str] = mapped_column(Text, nullable=False, default="session")
    rating: Mapped[int] = mapped_column(Integer, default=0)
    issue_type: Mapped[str] = mapped_column(Text, default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MentorEvalCase(Base):
    __tablename__ = "mentor_eval_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, default="")
    mentor_mode: Mapped[str] = mapped_column(Text, default="senior_mentor")
    profile_json: Mapped[str] = mapped_column(Text, default="{}")
    user_input: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior_json: Mapped[str] = mapped_column(Text, default="{}")
    forbidden_behavior_json: Mapped[str] = mapped_column(Text, default="{}")
    rubric_json: Mapped[str] = mapped_column(Text, default="{}")
    is_active: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorEvalRun(Base):
    __tablename__ = "mentor_eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_name: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(Text, default="running")
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, default=0)
    average_score: Mapped[float] = mapped_column(Float, default=0.0)
    model_used: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")


class MentorEvalResult(Base):
    __tablename__ = "mentor_eval_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_eval_runs.id"),
        nullable=False,
    )
    case_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mentor_eval_cases.id"),
        nullable=False,
    )
    case_key: Mapped[str] = mapped_column(Text, default="")
    mentor_mode: Mapped[str] = mapped_column(Text, default="")
    user_input: Mapped[str] = mapped_column(Text, default="")
    mentor_response: Mapped[str] = mapped_column(Text, default="")
    evaluation_json: Mapped[str] = mapped_column(Text, default="{}")
    total_score: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failure_reasons_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MentorPromptVersion(Base):
    __tablename__ = "mentor_prompt_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    base_identity: Mapped[str] = mapped_column(Text, default="")
    core_rules: Mapped[str] = mapped_column(Text, default="")
    mode_rules_json: Mapped[str] = mapped_column(Text, default="{}")
    guardrail_rules_json: Mapped[str] = mapped_column(Text, default="{}")
    is_active: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


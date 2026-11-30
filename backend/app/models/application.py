from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.services.token_service import generate_appintelli_reference


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("candidate_id", "job_id", name="uq_candidate_job_application"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    cover_letter: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="submitted", nullable=False)
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    privacy_policy_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    appintelli_reference: Mapped[str] = mapped_column(
        String(64), default=generate_appintelli_reference, unique=True, index=True, nullable=False
    )
    public_screening_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    screening_status: Mapped[str] = mapped_column(String(50), default="pending_screening", nullable=False)
    screening_score: Mapped[int | None] = mapped_column(nullable=True)
    screening_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    screening_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    # Pipeline (app/core/pipeline.py). `stage` is the source of truth; `status` above is legacy.
    stage: Mapped[str] = mapped_column(String(30), default="new", index=True, nullable=False)
    stage_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    # Plain-text copy of the current AK opinion (application_opinions), kept for the old company portal.
    finalist_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What the client sees of the résumé on the presentation link (migration 0021). None: no résumé is shown.
    # original: the candidate's file, after someone checked it has no phone, e-mail or address (client_resume_key keeps
    # the key that was checked: a new file from the candidate needs a new check). redacted: a version without contacts
    # attached by the team (its own file in the bucket).
    client_resume_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    client_resume_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_resume_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_resume_type: Mapped[str | None] = mapped_column(String(10), nullable=True)
    client_resume_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    client_resume_set_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    client_resume_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Test/irrelevant applications hidden from every list and count by the admin.
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    candidate = relationship("Candidate", back_populates="applications")
    job = relationship("Job", back_populates="applications")
    client_resume_set_by = relationship("User", foreign_keys=[client_resume_set_by_user_id])
    screening_answers = relationship("ScreeningAnswer", back_populates="application", cascade="all, delete-orphan")
    stage_history = relationship(
        "ApplicationStageHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="(ApplicationStageHistory.created_at, ApplicationStageHistory.id)",
    )
    opinions = relationship(
        "ApplicationOpinion",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationOpinion.version",
    )
    ai_summaries = relationship(
        "ApplicationAISummary",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationAISummary.version",
    )
    ai_resumes = relationship(
        "ApplicationAIResume",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationAIResume.version",
    )
    notes = relationship(
        "ApplicationNote",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="(ApplicationNote.created_at, ApplicationNote.id)",
    )

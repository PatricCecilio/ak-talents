from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class ApplicationStageHistory(Base):
    """One row per stage change: who moved it (null user = system), from/to and an optional note."""

    __tablename__ = "application_stage_history"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    from_stage: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Role snapshot at the time of the change (admin, recruiter, company or system).
    changed_by_role: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    application = relationship("Application", back_populates="stage_history")
    changed_by = relationship("User")


class ApplicationNote(Base):
    """Internal recruiter note about a candidate. Visible to the AK team only."""

    __tablename__ = "application_notes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    author_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # anotacao, triagem, entrevista, parecer or retorno_cliente (app/core/pipeline.py NOTE_KINDS). Migration 0015.
    kind: Mapped[str] = mapped_column(String(20), default="anotacao", server_default="anotacao", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    application = relationship("Application", back_populates="notes")
    author = relationship("User")


class ApplicationOpinion(Base):
    """AK opinion after the interview, one row per version (editing adds a version; the last one is current).

    Shown to the client together with the candidate. Version 1 of older applications came from the free-text
    "parecer" (applications.finalist_summary, migration 0019): only `comment` is filled and `recommendation` is NULL.
    """

    __tablename__ = "application_opinions"
    __table_args__ = (UniqueConstraint("application_id", "version", name="uq_application_opinions_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    strengths: Mapped[str | None] = mapped_column(Text, nullable=True)
    concerns: Mapped[str | None] = mapped_column(Text, nullable=True)
    availability: Mapped[str | None] = mapped_column(String(120), nullable=True)
    salary_expectation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # recommend, recommend_with_reservations or not_recommend (app/core/pipeline.py RECOMMENDATIONS).
    recommendation: Mapped[str | None] = mapped_column(String(30), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    author_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    application = relationship("Application", back_populates="opinions")
    author = relationship("User")

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false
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


class ApplicationAISummary(Base):
    """Summary of the candidate for the client, drafted by AI and reviewed by the AK team (migration 0020).

    One row per version. A draft can be edited in place; once approved a row no longer changes (editing it starts a
    new draft), so the client always sees exactly what someone approved. The latest approved row goes to the client.
    """

    __tablename__ = "application_ai_summaries"
    __table_args__ = (UniqueConstraint("application_id", "version", name="uq_application_ai_summaries_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # draft or approved.
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    # ai (generated) or edit (a new draft written from an approved version).
    origin: Mapped[str] = mapped_column(String(10), default="ai", nullable=False)
    # What the AI received: the opinion version and how the résumé was used (text, image, scanned, unsupported,
    # unreadable or none; app/services/resume_text.py).
    opinion_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resume_use: Mapped[str | None] = mapped_column(String(20), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    edited_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    application = relationship("Application", back_populates="ai_summaries")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    edited_by = relationship("User", foreign_keys=[edited_by_user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_user_id])


class ApplicationAIResume(Base):
    """"Versão AK Talent" of the résumé, without contact or personal data (migration 0023).

    Drafted by AI from the résumé text (already cleaned) or, when the team chooses, from the full image of a photo or
    scanned PDF; edited and approved by the team. One row per version: a draft is edited in place, an approved version
    never changes. Approving it renders the PDF that the client sees on the presentation link.
    """

    __tablename__ = "application_ai_resumes"
    __table_args__ = (UniqueConstraint("application_id", "version", name="uq_application_ai_resumes_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # JSON of app/schemas/ai_resume.py ResumeContent (summary, experiences, education, courses, skills, languages).
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # draft or approved.
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    # text (cleaned résumé text), image (full image sent, the team confirmed) or edit (new draft from an approved one).
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    image_sent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    edited_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The approved PDF in the bucket (under the candidate's prefix: deleted with the LGPD erasure).
    pdf_key: Mapped[str | None] = mapped_column(String(255), nullable=True)

    application = relationship("Application", back_populates="ai_resumes")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    edited_by = relationship("User", foreign_keys=[edited_by_user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_user_id])

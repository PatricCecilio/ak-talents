from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class ResumeUpload(Base):
    """One résumé upload attempt (migration 0017).

    The browser sends the file straight to the bucket, under pending/ (Vercel accepts at most 4.5 MB per request).
    The API then checks the real file type and moves it to resumes/ (status "confirmed") or deletes it ("rejected").
    Rows also count towards the per-hour limit, so the limit holds across serverless instances. A bucket rule deletes
    whatever is left in pending/ after one day.
    """

    __tablename__ = "resume_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True, nullable=False)
    # Migration 0018: the AK team member who started it (None: the candidate, on the site or in the public form).
    uploaded_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Migration 0021: set when the team uploads the version without contacts for the client link of this application
    # (the candidate's own file is not touched).
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    declared_size: Mapped[int] = mapped_column(Integer, nullable=False)
    # pending -> confirmed | rejected
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )

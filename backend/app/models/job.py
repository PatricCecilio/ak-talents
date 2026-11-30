from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    # Optional AK recruiter responsible for this job (label/filter only; every recruiter can operate it).
    recruiter_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    location: Mapped[str | None] = mapped_column(String(180), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # What candidates ask first (migration 0011). All optional.
    schedule: Mapped[str | None] = mapped_column(String(180), nullable=True)
    benefits: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    openings: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Filters on /vagas and Google Jobs (migration 0022). location ("Campinas - SP") follows city and state when set.
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(2), nullable=True)
    area: Mapped[str | None] = mapped_column(String(40), nullable=True)
    level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    workload: Mapped[str | None] = mapped_column(String(30), nullable=True)
    pcd: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    valid_through: Mapped[date | None] = mapped_column(Date, nullable=True)
    # draft (Rascunho), approved (Publicada: the only status shown on the site), closed (Encerrada) or archived
    # (Arquivada: out of every list; applications and history kept; unarchiving brings it back as closed).
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Off by default: AK recruits on behalf of the client, so candidates do not see the company name.
    show_company_to_candidates: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    # Last time it went to "Publicada" / "Encerrada" (migration 0015): "publicada há X dias", activity, monthly numbers.
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company = relationship("Company", back_populates="jobs")
    recruiter = relationship("User", foreign_keys=[recruiter_id])
    applications = relationship("Application", back_populates="job")
    screening_questions = relationship(
        "ScreeningQuestion",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="ScreeningQuestion.sort_order",
    )

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ClientShareLink(Base):
    """Presentation link of a job's finalists for the client company, without login (migration 0021).

    Only the SHA-256 of the token is stored: the full link is shown once, when it is created. A job has at most one
    active link; generating a new one revokes the previous one.
    """

    __tablename__ = "client_share_links"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    job = relationship("Job")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    revoked_by = relationship("User", foreign_keys=[revoked_by_user_id])
    events = relationship("ClientLinkEvent", back_populates="link", cascade="all, delete-orphan", order_by="ClientLinkEvent.id")


class ClientLinkEvent(Base):
    """What happened on presentation links: views, résumé openings, decisions and invalid attempts.

    The IP is never stored: only a keyed hash of it (counts attempts per visitor without keeping the address).
    """

    __tablename__ = "client_link_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # NULL for an attempt with an unknown token.
    link_id: Mapped[int | None] = mapped_column(ForeignKey("client_share_links.id", ondelete="CASCADE"), index=True, nullable=True)
    # view, resume, decision, invalid (unknown token), expired (expired or revoked link).
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    ip_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Link-preview robots (WhatsApp, Facebook...): logged, not counted as views.
    is_bot: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True, nullable=False)

    link = relationship("ClientShareLink", back_populates="events")


class PanelNotification(Base):
    """A notice for the AK team in the panel (e.g. the client decided on the link). Read by anyone in the team."""

    __tablename__ = "panel_notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # client_approved or client_rejected.
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    job = relationship("Job")
    application = relationship("Application")

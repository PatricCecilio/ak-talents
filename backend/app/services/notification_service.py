"""Notices for the AK team in the panel (e.g. the client decided on the presentation link).

A notice belongs to a job: a recruiter sees the ones of their jobs, the admin sees all. Reading it marks it as read
for the whole team.
"""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.client_link import PanelNotification
from app.models.user import User
from app.schemas.client_link import NotificationRead, NotificationsResponse
from app.services.access import visible_job_ids

LIST_LIMIT = 20


def notify(db: Session, kind: str, message: str, job_id: int | None, application_id: int | None = None) -> None:
    """Adds a notice (the caller commits)."""
    db.add(PanelNotification(kind=kind, message=message, job_id=job_id, application_id=application_id))


def _scoped(db: Session, actor: User):
    query = db.query(PanelNotification)
    job_ids = visible_job_ids(db, actor)
    if job_ids is not None:
        query = query.filter(PanelNotification.job_id.in_(job_ids or [-1]))
    return query


def list_notifications(db: Session, actor: User) -> NotificationsResponse:
    query = _scoped(db, actor)
    unread = query.filter(PanelNotification.read_at.is_(None)).count()
    items = query.order_by(PanelNotification.created_at.desc(), PanelNotification.id.desc()).limit(LIST_LIMIT).all()
    return NotificationsResponse(
        unread=unread,
        items=[
            NotificationRead(
                id=item.id,
                kind=item.kind,
                message=item.message,
                job_id=item.job_id,
                application_id=item.application_id,
                created_at=item.created_at,
                read=item.read_at is not None,
            )
            for item in items
        ],
    )


def mark_read(db: Session, actor: User, notification_id: int | None = None) -> NotificationsResponse:
    """One notice (by id) or every unread notice the actor can see."""
    query = _scoped(db, actor).filter(PanelNotification.read_at.is_(None))
    if notification_id is not None:
        item = _scoped(db, actor).filter(PanelNotification.id == notification_id).first()
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Aviso não encontrado.")
        query = query.filter(PanelNotification.id == notification_id)
    now = datetime.now(timezone.utc)
    for item in query.all():
        item.read_at = now
        item.read_by_user_id = actor.id
    db.commit()
    return list_notifications(db, actor)

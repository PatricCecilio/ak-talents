"""Presentation link of a job's finalists for the client company: no login, sent by WhatsApp.

Security:
- the token has 256 bits (secrets.token_urlsafe(32)) and only its SHA-256 is stored; the full link is shown once;
- each link expires (CLIENT_LINK_DEFAULT_DAYS, 15 by default), can be turned off, and a new one revokes the old one;
- unknown, expired or revoked tokens are logged; too many failed attempts from one visitor are refused (counted in
  the database, so the limit holds across serverless instances); the IP is kept only as a keyed hash;
- the client sees the name, the approved summary, the AK opinion and the résumé chosen by the team: never phone,
  e-mail, address or city;
- a decision moves the application, goes to the history and becomes a notice in the panel. It is final on the link:
  only the team changes it, in the panel.
"""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.pipeline import CLIENT_LINK_ROLE, RECOMMENDATIONS, STAGE_LABELS, Stage
from app.core.rate_limit import client_ip
from app.models.application import Application
from app.models.client_link import ClientLinkEvent, ClientShareLink
from app.models.job import Job
from app.models.pipeline import ApplicationStageHistory
from app.models.user import User
from app.schemas.candidate import ResumeLink
from app.schemas.client_link import (
    ClientLinkCreated,
    ClientLinkInfo,
    ClientLinkState,
    DecisionRequest,
    FinalistReadiness,
    LinkEventRead,
    Presentation,
    PresentationCandidate,
    PresentationOpinion,
    PresentationResume,
)
from app.services.ai_summary_service import approved_summary
from app.services.notification_service import notify
from app.services.opinion_service import current_opinion, opinion_is_complete
from app.services.pipeline_service import record_client_decision
from app.services.resume_service import client_resume_link, client_resume_valid

logger = logging.getLogger(__name__)

PRESENTED_STAGES = (Stage.finalist.value, Stage.client_approved.value, Stage.client_rejected.value)
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{30,100}$")
BOT_AGENTS = re.compile(r"bot|crawler|spider|preview|facebookexternalhit|whatsapp|telegram|slack|discord|skype", re.IGNORECASE)

APPROVE_REASONS = [
    "Perfil aderente à vaga",
    "Experiência relevante",
    "Boa impressão pelo resumo e pelo parecer",
    "Disponibilidade adequada",
    "Outro motivo",
]
REJECT_REASONS = [
    "Perfil não aderente à vaga",
    "Pretensão salarial acima do previsto",
    "Disponibilidade ou horário incompatível",
    "Experiência insuficiente",
    "Vaga já preenchida",
    "Outro motivo",
]
OTHER_REASON = "Outro motivo"

LINK_NOT_FOUND = "Link não encontrado. Confira o endereço ou peça um novo link à AK Talent."
LINK_EXPIRED = "Este link expirou. Peça um novo link à AK Talent."
LINK_REVOKED = "Este link foi desativado. Peça um novo link à AK Talent."
TOO_MANY_ATTEMPTS = "Muitas tentativas com links inválidos. Aguarde uma hora e tente de novo."
CANDIDATE_NOT_FOUND = "Candidato não encontrado neste link."
ALREADY_DECIDED = "Este candidato já tem uma decisão registrada. Para mudar, fale com a AK Talent."
REASON_REQUIRED = "Escolha o motivo da recusa."
COMMENT_REQUIRED = "Escreva o motivo."
INVALID_REASON = "Motivo inválido."
NO_FINALISTS = "Esta vaga ainda não tem candidatos enviados ao cliente."

EVENT_LABELS = {
    "view": "Abriu o link",
    "resume": "Abriu o currículo",
    "decision": "Registrou uma decisão",
    "expired": "Tentou abrir um link vencido ou desativado",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _ip_hash(request: Request) -> str:
    """Keyed hash of the visitor's IP: counts attempts without keeping the address."""
    return hmac.new(settings.JWT_SECRET_KEY.encode(), client_ip(request).encode(), hashlib.sha256).hexdigest()


def _user_agent(request: Request) -> str:
    return (request.headers.get("user-agent") or "")[:200]


def _candidate_name(application: Application) -> str:
    candidate = application.candidate
    return candidate.full_name or (candidate.user.name if candidate.user else None) or "Candidato"


def _presented(db: Session, job_id: int) -> list[Application]:
    return (
        db.query(Application)
        .filter(Application.job_id == job_id, Application.is_hidden.is_(False), Application.stage.in_(PRESENTED_STAGES))
        .order_by(Application.id.asc())
        .all()
    )


# --- the AK team, in the panel ---------------------------------------------------------------------------------------


def _active_link(db: Session, job_id: int) -> ClientShareLink | None:
    now = _now()
    links = (
        db.query(ClientShareLink)
        .filter(ClientShareLink.job_id == job_id, ClientShareLink.revoked_at.is_(None))
        .order_by(ClientShareLink.id.desc())
        .all()
    )
    return next((link for link in links if _as_utc(link.expires_at) > now), None)


def _client_resume_status(application: Application) -> str:
    if not application.client_resume_mode:
        return "none"
    return application.client_resume_mode if client_resume_valid(application) else "outdated"


def link_state(db: Session, job: Job) -> ClientLinkState:
    active = _active_link(db, job.id)
    applications = _presented(db, job.id)
    names = {application.id: _candidate_name(application) for application in applications}
    events = (
        db.query(ClientLinkEvent)
        .join(ClientShareLink, ClientLinkEvent.link_id == ClientShareLink.id)
        .filter(ClientShareLink.job_id == job.id)
        .order_by(ClientLinkEvent.id.desc())
        .limit(30)
        .all()
    )
    return ClientLinkState(
        active=ClientLinkInfo(
            created_at=active.created_at,
            expires_at=active.expires_at,
            created_by_name=active.created_by.name if active.created_by else None,
            view_count=active.view_count,
            last_viewed_at=active.last_viewed_at,
        )
        if active
        else None,
        default_days=settings.CLIENT_LINK_DEFAULT_DAYS,
        finalists=[
            FinalistReadiness(
                application_id=application.id,
                name=names[application.id],
                stage=application.stage,
                stage_label=STAGE_LABELS[Stage(application.stage)],
                opinion_ready=opinion_is_complete(current_opinion(application)),
                summary_approved=approved_summary(application) is not None,
                resume=_client_resume_status(application),
            )
            for application in applications
        ],
        events=[
            LinkEventRead(
                kind=event.kind,
                label=EVENT_LABELS.get(event.kind, event.kind),
                candidate_name=names.get(event.application_id) if event.application_id else None,
                detail=event.detail,
                is_bot=event.is_bot,
                at=event.created_at,
            )
            for event in events
        ],
    )


def _revoke_active(db: Session, job_id: int, user: User) -> None:
    now = _now()
    for link in db.query(ClientShareLink).filter(ClientShareLink.job_id == job_id, ClientShareLink.revoked_at.is_(None)).all():
        link.revoked_at = now
        link.revoked_by_user_id = user.id


def create_link(db: Session, job: Job, user: User, days: int | None) -> ClientLinkCreated:
    if not _presented(db, job.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NO_FINALISTS)
    _revoke_active(db, job.id, user)
    token = secrets.token_urlsafe(32)
    valid_days = days or settings.CLIENT_LINK_DEFAULT_DAYS
    db.add(
        ClientShareLink(
            job_id=job.id,
            token_hash=hash_token(token),
            created_by_user_id=user.id,
            expires_at=_now() + timedelta(days=valid_days),
        )
    )
    db.commit()
    logger.info("Client link created: job=%s user=%s days=%s", job.id, user.id, valid_days)
    url = f"{settings.FRONTEND_URL.rstrip('/')}/apresentacao/{token}"
    return ClientLinkCreated(url=url, state=link_state(db, job))


def revoke_link(db: Session, job: Job, user: User) -> ClientLinkState:
    _revoke_active(db, job.id, user)
    db.commit()
    logger.info("Client link revoked: job=%s user=%s", job.id, user.id)
    return link_state(db, job)


# --- the client, on the link (no login) ------------------------------------------------------------------------------


def _event(db: Session, request: Request, kind: str, link: ClientShareLink | None = None, application_id: int | None = None, detail: str | None = None) -> bool:
    agent = _user_agent(request)
    is_bot = bool(BOT_AGENTS.search(agent))
    db.add(
        ClientLinkEvent(
            link_id=link.id if link else None,
            kind=kind,
            application_id=application_id,
            ip_hash=_ip_hash(request),
            user_agent=agent or None,
            is_bot=is_bot,
            detail=detail,
        )
    )
    return is_bot


def resolve_link(db: Session, token: str, request: Request) -> ClientShareLink:
    """The active link for this token, or an error (every failure is logged and counts towards the limit)."""
    ip = _ip_hash(request)
    since = _now() - timedelta(hours=1)
    failures = (
        db.query(ClientLinkEvent)
        .filter(ClientLinkEvent.ip_hash == ip, ClientLinkEvent.kind.in_(("invalid", "expired")), ClientLinkEvent.created_at >= since)
        .count()
    )
    if failures >= settings.CLIENT_LINK_FAILED_PER_HOUR:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY_ATTEMPTS)

    link = None
    if TOKEN_PATTERN.match(token or ""):
        link = db.query(ClientShareLink).filter(ClientShareLink.token_hash == hash_token(token)).first()
    if link is None:
        _event(db, request, "invalid")
        db.commit()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LINK_NOT_FOUND)
    if link.revoked_at is not None or _as_utc(link.expires_at) <= _now():
        _event(db, request, "expired", link)
        db.commit()
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=LINK_REVOKED if link.revoked_at else LINK_EXPIRED)
    return link


def _last_decision(application: Application) -> ApplicationStageHistory | None:
    for entry in reversed(application.stage_history):
        if entry.to_stage in (Stage.client_approved.value, Stage.client_rejected.value):
            return entry
    return None


def _presentation_candidate(application: Application) -> PresentationCandidate:
    opinion = current_opinion(application)
    summary = approved_summary(application)
    status_by_stage = {Stage.client_approved.value: "approved", Stage.client_rejected.value: "rejected"}
    decision = _last_decision(application) if application.stage in status_by_stage else None
    on_link = bool(decision and decision.changed_by_role == CLIENT_LINK_ROLE)
    return PresentationCandidate(
        application_id=application.id,
        name=_candidate_name(application),
        summary=summary.body if summary else None,
        opinion=PresentationOpinion(
            recommendation_label=RECOMMENDATIONS.get(opinion.recommendation or ""),
            strengths=opinion.strengths,
            concerns=opinion.concerns,
            availability=opinion.availability,
            salary_expectation=opinion.salary_expectation,
            comment=opinion.comment,
        )
        if opinion and opinion_is_complete(opinion)
        else None,
        resume=PresentationResume(type=application.client_resume_type or "", name=application.client_resume_name or "Currículo")
        if client_resume_valid(application)
        else None,
        status=status_by_stage.get(application.stage, "pending"),
        decided_at=decision.created_at if decision else None,
        # The reason is shown back only for decisions made on the link (AK's own notes stay internal).
        decision_reason=decision.note if on_link else None,
        decided_on_link=on_link,
    )


def presentation(db: Session, token: str, request: Request) -> Presentation:
    link = resolve_link(db, token, request)
    if not _event(db, request, "view", link):
        link.view_count += 1
        link.last_viewed_at = _now()
    db.commit()
    job = link.job
    return Presentation(
        job_title=job.title,
        company_name=job.company.company_name,
        expires_at=link.expires_at,
        # Waiting for a decision first, then the ones already decided (each group in the order they were sent).
        candidates=sorted((_presentation_candidate(application) for application in _presented(db, job.id)), key=lambda item: item.status != "pending"),
        approve_reasons=APPROVE_REASONS,
        reject_reasons=REJECT_REASONS,
    )


def _application_on_link(db: Session, link: ClientShareLink, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None or application.job_id != link.job_id or application.is_hidden or application.stage not in PRESENTED_STAGES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CANDIDATE_NOT_FOUND)
    return application


def presentation_resume(db: Session, token: str, application_id: int, request: Request) -> ResumeLink:
    link = resolve_link(db, token, request)
    application = _application_on_link(db, link, application_id)
    result = client_resume_link(application)
    _event(db, request, "resume", link, application.id)
    db.commit()
    return result


def _decision_note(approved: bool, reason: str | None, comment: str | None) -> str:
    parts = [f"Pelo link do cliente: {'aprovou' if approved else 'recusou'}."]
    if reason and reason != OTHER_REASON:
        parts.append(f"Motivo: {reason}.")
    if comment:
        parts.append(comment if reason != OTHER_REASON else f"Motivo: {comment}")
    return " ".join(parts)


def decide(db: Session, token: str, application_id: int, payload: DecisionRequest, request: Request) -> PresentationCandidate:
    link = resolve_link(db, token, request)
    application = _application_on_link(db, link, application_id)
    if application.stage != Stage.finalist.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_DECIDED)

    approved = payload.decision == "approve"
    reasons = APPROVE_REASONS if approved else REJECT_REASONS
    reason = (payload.reason or "").strip() or None
    comment = (payload.comment or "").strip() or None
    if reason is not None and reason not in reasons:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=INVALID_REASON)
    if not approved and reason is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=REASON_REQUIRED)
    if reason == OTHER_REASON and not comment:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=COMMENT_REQUIRED)

    note = _decision_note(approved, reason, comment)
    to_stage = Stage.client_approved if approved else Stage.client_rejected
    record_client_decision(db, application, to_stage, note)
    _event(db, request, "decision", link, application.id, detail=note[:300])
    name = _candidate_name(application)
    notify(
        db,
        "client_approved" if approved else "client_rejected",
        f"{name} · {application.job.title}: o cliente {'aprovou' if approved else 'recusou'} pelo link." + (f" {reason}." if reason and reason != OTHER_REASON else ""),
        job_id=application.job_id,
        application_id=application.id,
    )
    db.commit()
    db.refresh(application)
    logger.info("Client decision on link: application=%s link=%s decision=%s", application.id, link.id, payload.decision)
    return _presentation_candidate(application)

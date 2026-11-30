"""Read models for the recruiter area (/recrutador). Callers must already be AK staff."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.pipeline import ACTIVE_STAGES, NOTE_KINDS, Stage
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.company import Company
from app.models.job import Job
from app.models.screening import ScreeningAnswer, ScreeningQuestion
from app.models.user import User, UserRole
from app.schemas.pipeline import (
    ApplicationCard,
    ApplicationDetail,
    CandidateContact,
    JobPipelineResponse,
    NoteRead,
    RecruiterJobsResponse,
    RecruiterJobSummary,
    ScreeningAnswerView,
    ScreeningView,
    StageHistoryRead,
    stage_label,
    stage_options,
)
from app.services.identity_service import normalize_email, normalize_phone
from app.services.access import application_for, job_for, scope_jobs
from app.services.ai_resume_service import resume_state
from app.services.ai_summary_service import summary_state
from app.services.opinion_service import opinion_state
from app.services.resume_service import client_resume_state, resume_file_read
from app.services.pipeline_service import allowed_next_stages

ACTIVE_STAGE_VALUES = [stage.value for stage in ACTIVE_STAGES]


def _alert_days() -> int:
    return max(settings.FINALIST_ALERT_DAYS, 0)


def _as_utc(value: datetime) -> datetime:
    # SQLite gives naive datetimes back; everything is stored in UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _waiting_too_long(application: Application, now: datetime) -> bool:
    if application.stage != Stage.finalist.value:
        return False
    return now - _as_utc(application.stage_updated_at) > timedelta(days=_alert_days())


def _candidate_name(candidate: Candidate) -> str:
    return candidate.full_name or (candidate.user.name if candidate.user else None) or "Candidato"


def _visible_applications(db: Session):
    return db.query(Application).filter(Application.is_hidden.is_(False))


def _summaries(db: Session, jobs: list[Job]) -> list[RecruiterJobSummary]:
    job_ids = [job.id for job in jobs]
    counts: dict[int, dict[str, int]] = defaultdict(lambda: {stage.value: 0 for stage in Stage})
    if job_ids:
        rows = (
            db.query(Application.job_id, Application.stage, func.count(Application.id))
            .filter(Application.job_id.in_(job_ids), Application.is_hidden.is_(False))
            .group_by(Application.job_id, Application.stage)
            .all()
        )
        for job_id, stage, total in rows:
            counts[job_id][stage] = total

    now = datetime.now(timezone.utc)
    waiting: dict[int, int] = defaultdict(int)
    if job_ids:
        finalists = _visible_applications(db).filter(Application.job_id.in_(job_ids), Application.stage == Stage.finalist.value).all()
        for application in finalists:
            if _waiting_too_long(application, now):
                waiting[application.job_id] += 1

    return [
        RecruiterJobSummary(
            id=job.id,
            title=job.title,
            company_name=job.company.company_name,
            location=job.location,
            status=job.status,
            is_active=job.is_active,
            recruiter_id=job.recruiter_id,
            recruiter_name=job.recruiter.name if job.recruiter else None,
            stage_counts=counts[job.id],
            active_count=sum(counts[job.id][stage] for stage in ACTIVE_STAGE_VALUES),
            finalists_waiting=waiting[job.id],
            openings=job.openings,
        )
        for job in jobs
    ]


def list_recruiter_jobs(db: Session, actor: User) -> RecruiterJobsResponse:
    jobs = (
        scope_jobs(db.query(Job), actor)
        .join(Company, Job.company_id == Company.id)
        .filter(Company.is_active.is_(True))  # deactivated (test) companies drop out of the AK lists
        .filter(Job.status != "archived")  # archived jobs (admin) too; their applications stay in the database
        .order_by(Job.created_at.desc(), Job.id.desc())
        .all()
    )
    return RecruiterJobsResponse(finalist_alert_days=_alert_days(), jobs=_summaries(db, jobs))


def _contact_keys(candidate) -> set[str]:
    keys = set()
    email = candidate.email or (candidate.user.email if candidate.user else None)
    if email and email.strip():
        keys.add("email:" + normalize_email(email))
    digits = normalize_phone(candidate.phone or "")
    if len(digits) >= 8:
        # Last 10 digits = DDD + number, so "+55 (41) 98888-7777" and "41988887777" match.
        keys.add("phone:" + digits[-10:])
    return keys


def _possible_duplicates(db: Session, job_id: int) -> set[int]:
    """Ids of the job's visible applications that share a phone or e-mail with another one."""
    owners: dict[str, set[int]] = defaultdict(set)
    for application in _visible_applications(db).filter(Application.job_id == job_id).all():
        for key in _contact_keys(application.candidate):
            owners[key].add(application.id)
    return {application_id for ids in owners.values() if len(ids) > 1 for application_id in ids}


def get_job_pipeline(
    db: Session, job_id: int, actor: User, stage: str | None = None, include_hidden: bool = False
) -> JobPipelineResponse:
    job = job_for(db, actor, job_id)

    # Hidden applications: only the admin can list them (to show them again).
    with_hidden = include_hidden and actor.role == UserRole.admin.value
    query = (db.query(Application) if with_hidden else _visible_applications(db)).filter(Application.job_id == job.id)
    if stage:
        query = query.filter(Application.stage == stage)
    applications = query.order_by(Application.stage_updated_at.desc(), Application.id.desc()).all()

    now = datetime.now(timezone.utc)
    duplicates = _possible_duplicates(db, job.id)
    hidden_count = 0
    if actor.role == UserRole.admin.value:
        hidden_count = db.query(Application).filter(Application.job_id == job.id, Application.is_hidden.is_(True)).count()
    return JobPipelineResponse(
        finalist_alert_days=_alert_days(),
        hidden_count=hidden_count,
        job=_summaries(db, [job])[0],
        applications=[
            ApplicationCard(
                id=application.id,
                candidate_name=_candidate_name(application.candidate),
                city=application.candidate.city,
                neighborhood=application.candidate.neighborhood,
                experience_years=application.candidate.experience_years,
                stage=application.stage,
                stage_label=stage_label(application.stage),
                stage_updated_at=application.stage_updated_at,
                screening_status=application.screening_status,
                screening_score=application.screening_score,
                created_at=application.created_at,
                waiting_client_too_long=_waiting_too_long(application, now),
                possible_duplicate=application.id in duplicates,
                is_hidden=application.is_hidden,
                allowed_next_stages=stage_options(allowed_next_stages(application, actor.role)),
            )
            for application in applications
        ],
    )


def _format_answer(question: ScreeningQuestion, answer: ScreeningAnswer) -> str:
    if question.question_type == "YES_NO":
        return "Sim" if answer.value_bool else "Não" if answer.value_bool is not None else ""
    if question.question_type == "SINGLE_SELECT":
        labels = {option.get("value"): option.get("label") for option in (question.options or [])}
        return labels.get(answer.value_select) or answer.value_select or ""
    return answer.value_text or ""


def get_application_detail(db: Session, application_id: int, actor: User) -> ApplicationDetail:
    application = application_for(db, actor, application_id)
    candidate = application.candidate

    answers = (
        db.query(ScreeningAnswer, ScreeningQuestion)
        .join(ScreeningQuestion, ScreeningAnswer.question_id == ScreeningQuestion.id)
        .filter(ScreeningAnswer.application_id == application.id)
        .order_by(ScreeningQuestion.sort_order, ScreeningQuestion.id)
        .all()
    )
    other_active = (
        _visible_applications(db)
        .filter(
            Application.job_id == application.job_id,
            Application.id != application.id,
            Application.stage.in_(ACTIVE_STAGE_VALUES),
        )
        .count()
    )

    return ApplicationDetail(
        id=application.id,
        job_id=application.job_id,
        job_title=application.job.title,
        company_name=application.job.company.company_name,
        created_at=application.created_at,
        stage=application.stage,
        stage_label=stage_label(application.stage),
        stage_updated_at=application.stage_updated_at,
        finalist_summary=application.finalist_summary,
        opinion=opinion_state(application),
        ai_summary=summary_state(application),
        client_resume=client_resume_state(application),
        ai_resume=resume_state(application),
        cover_letter=application.cover_letter,
        is_hidden=application.is_hidden,
        candidate=CandidateContact(
            name=_candidate_name(candidate),
            email=candidate.email or (candidate.user.email if candidate.user else None),
            phone=candidate.phone,
            city=candidate.city,
            neighborhood=candidate.neighborhood,
            desired_role=candidate.desired_role,
            experience_years=candidate.experience_years,
            salary_expectation=candidate.salary_expectation,
            skills=candidate.skills,
            linkedin_url=candidate.linkedin_url,
            portfolio_url=candidate.portfolio_url,
            resume_url=candidate.resume_url,
            resume_file=resume_file_read(candidate, for_staff=True),
            has_account=candidate.user_id is not None,
        ),
        screening=ScreeningView(
            status=application.screening_status,
            score=application.screening_score,
            summary=application.screening_summary,
            completed_at=application.screening_completed_at,
            answers=[ScreeningAnswerView(question=question.label, answer=_format_answer(question, answer)) for answer, question in answers],
        ),
        history=[
            StageHistoryRead(
                from_stage=entry.from_stage,
                from_stage_label=stage_label(entry.from_stage) if entry.from_stage else None,
                to_stage=entry.to_stage,
                to_stage_label=stage_label(entry.to_stage),
                changed_by_name=entry.changed_by.name if entry.changed_by else None,
                changed_by_role=entry.changed_by_role,
                note=entry.note,
                created_at=entry.created_at,
            )
            for entry in application.stage_history
        ],
        notes=[
            NoteRead(
                id=note.id,
                body=note.body,
                author_name=note.author.name if note.author else None,
                created_at=note.created_at,
                kind=note.kind,
                kind_label=NOTE_KINDS.get(note.kind, NOTE_KINDS["anotacao"]),
            )
            for note in reversed(application.notes)
        ],
        allowed_next_stages=stage_options(allowed_next_stages(application, actor.role)),
        other_active_count=other_active,
        job_openings=application.job.openings,
        possible_duplicate=application.id in _possible_duplicates(db, application.job_id),
    )

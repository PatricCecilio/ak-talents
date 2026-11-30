from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.pipeline import NOTE_KINDS
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.admin import AdminJobRead, JobResponsibleUpdate, StaffMemberRead
from app.core.rate_limit import AI_SUMMARY_LIMIT, PANEL_PREVIEW_LIMIT, STAFF_RESUME_UPLOAD_LIMIT, limiter
from app.schemas.candidate import ResumeUploadConfirm, ResumeUploadStart, ResumeUploadTicket
from app.schemas.client_link import ClientLinkCreate, ClientLinkCreated, ClientLinkState, ClientResumeCheck, ClientResumeState
from app.services import ai_resume_service, client_link_service, resume_service
from app.schemas.ai_resume import AIResumeApprove, AIResumeEdit, AIResumeGenerate, AIResumePreview, AIResumeState
from app.schemas.pipeline import AISummaryGenerate
from app.schemas.pipeline import (
    AISummaryApprove,
    AISummaryEdit,
    AISummaryState,
    ApplicationDetail,
    JobPipelineResponse,
    NoteCreate,
    NoteRead,
    OpinionState,
    OpinionWrite,
    RecruiterJobsResponse,
    StageMoveRequest,
    StageMoveResponse,
    stage_label,
    stage_options,
)
from app.services.admin_service import job_to_admin_read
from app.services.access import application_for, job_for
from app.services.ai_summary_service import approve_summary, edit_summary, generate_summary
from app.services.opinion_service import save_opinion
from app.services.pipeline_service import add_note, allowed_next_stages, move_application
from app.services.recruiter_read_service import get_application_detail, get_job_pipeline, list_recruiter_jobs
from app.schemas.candidate_pipeline import CompanyVisibilityUpdate
from app.services.recruiter_service import set_company_visibility, set_job_responsible
from app.services.staff_service import list_staff

router = APIRouter()

# The whole internal AK team (admin and recruiters) works in this area; a recruiter only on the jobs they are
# responsible for (app.services.access: other jobs, their applications and candidates answer 404).
staff = require_role(UserRole.admin, UserRole.recruiter)
admin_only = require_role(UserRole.admin)


@router.get("/team", response_model=list[StaffMemberRead])
def get_team(db: Session = Depends(get_db), current_user: User = Depends(staff)):
    return list_staff(db, only_active=True)


@router.put("/jobs/{job_id}/responsible", response_model=AdminJobRead)
def update_job_responsible(
    job_id: int,
    payload: JobResponsibleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only),
):
    """Only the admin assigns (or changes) the recruiter responsible for a job."""
    return job_to_admin_read(set_job_responsible(db, job_id, payload.recruiter_id))


@router.post("/applications/{application_id}/stage", response_model=StageMoveResponse)
def move_application_stage(
    application_id: int,
    payload: StageMoveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    application = application_for(db, current_user, application_id)
    closed = move_application(
        db,
        application,
        payload.to_stage,
        current_user,
        note=payload.note,
        confirm_not_recommended=payload.confirm_not_recommended,
        close_other_active=payload.close_other_active,
        close_job=payload.close_job,
    )
    return StageMoveResponse(
        application_id=application.id,
        stage=application.stage,
        stage_label=stage_label(application.stage),
        stage_updated_at=application.stage_updated_at,
        allowed_next_stages=stage_options(allowed_next_stages(application, current_user.role)),
        closed_others_count=closed,
        job_closed=payload.close_job,
    )


@router.post("/applications/{application_id}/notes", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
def create_application_note(
    application_id: int,
    payload: NoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    note = add_note(db, application_for(db, current_user, application_id), current_user, payload.body, payload.kind)
    return NoteRead(
        id=note.id, body=note.body, author_name=current_user.name, created_at=note.created_at, kind=note.kind, kind_label=NOTE_KINDS[note.kind]
    )


@router.post("/applications/{application_id}/opinion", response_model=OpinionState)
def save_application_opinion(
    application_id: int,
    payload: OpinionWrite,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    """Write the opinion, or edit it: every save is a new version (the earlier ones stay in the history)."""
    return save_opinion(db, application_for(db, current_user, application_id), current_user, payload)


@router.post("/applications/{application_id}/ai-summary/generate", response_model=AISummaryState)
@limiter.limit(AI_SUMMARY_LIMIT)
def generate_application_ai_summary(
    request: Request,
    application_id: int,
    payload: AISummaryGenerate | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    """A new draft written by AI from the opinion, the profile and (unless turned off) the résumé text without contacts."""
    use_resume = payload.use_resume if payload else True
    return generate_summary(db, application_for(db, current_user, application_id), current_user, use_resume=use_resume)


@router.post("/applications/{application_id}/ai-resume/generate", response_model=AIResumeState)
@limiter.limit(AI_SUMMARY_LIMIT)
def generate_application_ai_resume(
    request: Request, application_id: int, payload: AIResumeGenerate, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    """"Versão AK Talent": from the cleaned text, or from the full image when the team confirms sending it."""
    application = application_for(db, current_user, application_id)
    return ai_resume_service.generate(db, application, current_user, payload.source, payload.confirm_image_upload)


@router.put("/applications/{application_id}/ai-resume", response_model=AIResumeState)
def edit_application_ai_resume(
    application_id: int, payload: AIResumeEdit, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    return ai_resume_service.edit(db, application_for(db, current_user, application_id), current_user, payload.content, payload.based_on_version)


@router.post("/applications/{application_id}/ai-resume/preview")
@limiter.limit(PANEL_PREVIEW_LIMIT)
def preview_application_ai_resume(
    request: Request, application_id: int, payload: AIResumePreview, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    """The PDF of the content being edited, as it would be approved (no AI, nothing saved)."""
    pdf, pages = ai_resume_service.preview(application_for(db, current_user, application_id), payload.content)
    return Response(content=pdf, media_type="application/pdf", headers={"X-Page-Count": str(pages), "Cache-Control": "no-store"})


@router.post("/applications/{application_id}/ai-resume/approve", response_model=AIResumeState)
def approve_application_ai_resume(
    application_id: int, payload: AIResumeApprove, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    """Checks the text for contact data, renders the PDF and makes it the résumé the client sees."""
    return ai_resume_service.approve(db, application_for(db, current_user, application_id), current_user, payload.based_on_version)


@router.put("/applications/{application_id}/ai-summary", response_model=AISummaryState)
def edit_application_ai_summary(
    application_id: int, payload: AISummaryEdit, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    return edit_summary(db, application_for(db, current_user, application_id), current_user, payload.body, payload.based_on_version)


@router.post("/applications/{application_id}/ai-summary/approve", response_model=AISummaryState)
def approve_application_ai_summary(
    application_id: int, payload: AISummaryApprove, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    """Records who approved it: only an approved summary can go to the client."""
    return approve_summary(db, application_for(db, current_user, application_id), current_user, payload.based_on_version)


@router.get("/jobs/{job_id}/client-link", response_model=ClientLinkState)
def get_client_link(job_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    """The job's presentation link (no token: it is shown only when created), finalists' readiness and the access log."""
    return client_link_service.link_state(db, job_for(db, current_user, job_id))


@router.post("/jobs/{job_id}/client-link", response_model=ClientLinkCreated)
def create_client_link(job_id: int, payload: ClientLinkCreate, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    """A new link (the previous one stops working). The full address comes only in this answer."""
    return client_link_service.create_link(db, job_for(db, current_user, job_id), current_user, payload.days)


@router.delete("/jobs/{job_id}/client-link", response_model=ClientLinkState)
def revoke_client_link(job_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    return client_link_service.revoke_link(db, job_for(db, current_user, job_id), current_user)


@router.get("/applications/{application_id}/client-resume/check", response_model=ClientResumeCheck)
@limiter.limit(STAFF_RESUME_UPLOAD_LIMIT)
def check_resume_for_client(request: Request, application_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    """Contact data found in the candidate's own file (PDF/DOCX with text); photos and scans need a person's check."""
    return resume_service.check_original_for_client(application_for(db, current_user, application_id))


@router.post("/applications/{application_id}/client-resume/original", response_model=ClientResumeState)
def show_original_resume_to_client(application_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    """Someone checked the candidate's file has no phone, e-mail or address: the client may see it as it is."""
    return resume_service.use_original_for_client(db, current_user, application_for(db, current_user, application_id))


@router.delete("/applications/{application_id}/client-resume", response_model=ClientResumeState)
def hide_resume_from_client(application_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    return resume_service.stop_showing_to_client(db, application_for(db, current_user, application_id))


@router.post("/applications/{application_id}/client-resume/upload", response_model=ResumeUploadTicket)
@limiter.limit(STAFF_RESUME_UPLOAD_LIMIT)
def start_client_resume_upload(
    request: Request, application_id: int, payload: ResumeUploadStart, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    """A version without contacts, only for the client (the candidate's own file is not touched)."""
    return resume_service.start_client_upload(db, current_user, application_for(db, current_user, application_id), payload)


@router.post("/applications/{application_id}/client-resume/confirm", response_model=ClientResumeState)
@limiter.limit(STAFF_RESUME_UPLOAD_LIMIT)
def confirm_client_resume_upload(
    request: Request, application_id: int, payload: ResumeUploadConfirm, db: Session = Depends(get_db), current_user: User = Depends(staff)
):
    return resume_service.confirm_client_upload(db, current_user, application_for(db, current_user, application_id), payload.upload_id)


@router.get("/jobs", response_model=RecruiterJobsResponse)
def get_recruiter_jobs(db: Session = Depends(get_db), current_user: User = Depends(staff)):
    return list_recruiter_jobs(db, current_user)


@router.get("/jobs/{job_id}/applications", response_model=JobPipelineResponse)
def get_recruiter_job_pipeline(
    job_id: int,
    stage: str | None = Query(default=None, max_length=30),
    include_hidden: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    """include_hidden: the admin also gets the applications they hid (ignored for recruiters)."""
    return get_job_pipeline(db, job_id, current_user, stage, include_hidden)


@router.get("/applications/{application_id}", response_model=ApplicationDetail)
def get_recruiter_application(application_id: int, db: Session = Depends(get_db), current_user: User = Depends(staff)):
    return get_application_detail(db, application_id, current_user)


@router.put("/jobs/{job_id}/candidate-visibility", response_model=AdminJobRead)
def update_job_company_visibility(
    job_id: int,
    payload: CompanyVisibilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff),
):
    """Show (or hide) the client company name to candidates in "Minhas candidaturas". Off by default."""
    job_for(db, current_user, job_id)
    return job_to_admin_read(set_company_visibility(db, job_id, payload.show_company_to_candidates))

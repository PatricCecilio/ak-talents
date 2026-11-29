from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import PUBLIC_SCREENING_LIMIT, RESUME_UPLOAD_LIMIT, limiter
from app.schemas.candidate import ResumeFileRead, ResumeUploadConfirm, ResumeUploadStart, ResumeUploadTicket
from app.services.resume_service import confirm_public_upload, start_public_upload
from app.database.session import get_db
from app.schemas.screening import PublicScreeningRead, ScreeningSubmitRequest, ScreeningSubmitResponse
from app.services.screening_service import get_public_screening, submit_screening_answers_by_token

router = APIRouter()


class PublicFeatures(BaseModel):
    """Optional features that depend on outside services. Off until their variables exist, so the code can go to
    production first: the site hides the "Esqueci minha senha" link and the résumé file field while they are off."""

    password_reset: bool
    resume_upload: bool
    screening: bool


@router.get("/features", response_model=PublicFeatures)
def get_public_features(response: Response):
    response.headers["Cache-Control"] = "public, max-age=60"
    return PublicFeatures(
        password_reset=settings.password_reset_enabled,
        resume_upload=settings.resume_storage_enabled,
        screening=settings.SCREENING_QUESTIONS_ENABLED,
    )


@router.get("/applications/{token}/screening", response_model=PublicScreeningRead)
@limiter.limit(PUBLIC_SCREENING_LIMIT)
def get_public_application_screening(request: Request, token: str, db: Session = Depends(get_db)):
    return get_public_screening(db, token)


@router.post("/applications/{token}/screening", response_model=ScreeningSubmitResponse)
@limiter.limit(PUBLIC_SCREENING_LIMIT)
def submit_public_application_screening(
    request: Request,
    token: str,
    payload: ScreeningSubmitRequest,
    db: Session = Depends(get_db),
):
    return submit_screening_answers_by_token(db, token, payload)


# Optional résumé file of a public application (token from the form's answer; one file, within one hour).


@router.post("/applications/{token}/resume/upload", response_model=ResumeUploadTicket)
@limiter.limit(RESUME_UPLOAD_LIMIT)
def start_public_resume_upload(request: Request, token: str, payload: ResumeUploadStart, db: Session = Depends(get_db)):
    return start_public_upload(db, token, payload)


@router.post("/applications/{token}/resume/confirm", response_model=ResumeFileRead)
@limiter.limit(RESUME_UPLOAD_LIMIT)
def confirm_public_resume_upload(request: Request, token: str, payload: ResumeUploadConfirm, db: Session = Depends(get_db)):
    return confirm_public_upload(db, token, payload.upload_id)

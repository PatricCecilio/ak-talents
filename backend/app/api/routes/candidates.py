from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.candidate_pipeline import CandidateApplicationsResponse
from app.services.candidate_pipeline_service import list_my_applications
from app.core.rate_limit import RESUME_LINK_LIMIT, RESUME_UPLOAD_LIMIT, limiter
from app.schemas.candidate import (
    CandidateProfileRead,
    CandidateProfileUpdate,
    ResumeFileRead,
    ResumeLink,
    ResumeUploadConfirm,
    ResumeUploadStart,
    ResumeUploadTicket,
)
from app.services.profile_service import get_candidate_profile, update_candidate_profile
from app.services.resume_service import confirm_upload, own_resume_link, remove_own_resume, start_upload

router = APIRouter()


@router.get("/me", response_model=CandidateProfileRead)
def get_my_candidate_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_candidate_profile(db, current_user)


@router.put("/me", response_model=CandidateProfileRead)
def update_my_candidate_profile(
    payload: CandidateProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_candidate_profile(db, current_user, payload)


@router.get("/me/applications", response_model=CandidateApplicationsResponse)
def list_my_candidate_applications(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.candidate)),
):
    return list_my_applications(db, current_user)


# --- résumé file (the browser uploads straight to the private bucket; see resume_service) ---------------------------


@router.post("/me/resume/upload", response_model=ResumeUploadTicket)
@limiter.limit(RESUME_UPLOAD_LIMIT)
def start_my_resume_upload(
    request: Request,
    payload: ResumeUploadStart,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.candidate)),
):
    return start_upload(db, current_user, payload)


@router.post("/me/resume/confirm", response_model=ResumeFileRead)
@limiter.limit(RESUME_UPLOAD_LIMIT)
def confirm_my_resume_upload(
    request: Request,
    payload: ResumeUploadConfirm,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.candidate)),
):
    return confirm_upload(db, current_user, payload.upload_id)


@router.delete("/me/resume", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_resume(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.candidate)),
):
    remove_own_resume(db, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/resume/link", response_model=ResumeLink)
@limiter.limit(RESUME_LINK_LIMIT)
def my_resume_link(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.candidate)),
):
    # The link is personal and short-lived: never cache the answer.
    response.headers["Cache-Control"] = "no-store"
    return own_resume_link(db, current_user)

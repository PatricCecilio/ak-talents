from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# --- what the client sees on the presentation link (no login) -------------------------------------------------------


class PresentationOpinion(BaseModel):
    recommendation_label: str | None
    strengths: str | None
    concerns: str | None
    availability: str | None
    salary_expectation: str | None
    comment: str | None


class PresentationResume(BaseModel):
    # pdf, docx, doc, jpg or png: PDFs and photos open in the page, Word files download.
    type: str
    name: str


class PresentationCandidate(BaseModel):
    application_id: int
    # Name only: never phone, e-mail, address or city.
    name: str
    summary: str | None
    opinion: PresentationOpinion | None
    resume: PresentationResume | None
    # pending (waiting for the client), approved or rejected.
    status: Literal["pending", "approved", "rejected"]
    decided_at: datetime | None = None
    decision_reason: str | None = None
    # True when the decision was made on this link (not recorded by AK in the panel).
    decided_on_link: bool = False


class Presentation(BaseModel):
    job_title: str
    company_name: str
    expires_at: datetime
    candidates: list[PresentationCandidate]
    approve_reasons: list[str]
    reject_reasons: list[str]


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=120)
    comment: str | None = Field(default=None, max_length=500)


# --- the AK team, in the panel ----------------------------------------------------------------------------------------


class ClientLinkCreate(BaseModel):
    # Days until the link stops working (default CLIENT_LINK_DEFAULT_DAYS).
    days: int | None = Field(default=None, ge=1, le=90)


class ClientLinkInfo(BaseModel):
    created_at: datetime
    expires_at: datetime
    created_by_name: str | None
    view_count: int
    last_viewed_at: datetime | None


class FinalistReadiness(BaseModel):
    application_id: int
    name: str
    stage: str
    stage_label: str
    opinion_ready: bool
    summary_approved: bool
    # original, redacted, none or outdated (the candidate sent a new file after the check).
    resume: str


class LinkEventRead(BaseModel):
    kind: str
    label: str
    candidate_name: str | None
    detail: str | None
    is_bot: bool
    at: datetime


class ClientLinkState(BaseModel):
    active: ClientLinkInfo | None
    default_days: int
    finalists: list[FinalistReadiness]
    events: list[LinkEventRead]


class ClientLinkCreated(BaseModel):
    # The full link: shown only now (the API keeps just a hash of the token).
    url: str
    state: ClientLinkState


class ClientResumeRead(BaseModel):
    # original (checked candidate file), redacted (version without contacts attached) or ak ("versão AK Talent").
    mode: Literal["original", "redacted", "ak"]
    name: str | None
    type: str | None
    size: int | None
    set_by_name: str | None
    set_at: datetime | None
    # False when the candidate's file changed after it was checked: the client sees no résumé until it is checked again.
    valid: bool


class ClientResumeCheck(BaseModel):
    """Automatic check of the candidate's own file before it can be shown to the client as it is."""

    # clean (no contact found), contacts (found: cannot be shown as it is), unverifiable (photo, scan, .doc, damaged
    # or unreachable file: a person checks it) or none (no file).
    status: Literal["clean", "contacts", "unverifiable", "none"]
    # Kinds found: telefone, e-mail, CPF, endereço (never the values).
    found: list[str]
    message: str | None


class ClientResumeState(BaseModel):
    current: ClientResumeRead | None
    # Whether the candidate has a file that can be checked and shown as it is.
    original_available: bool


# --- notices in the panel ---------------------------------------------------------------------------------------------


class NotificationRead(BaseModel):
    id: int
    kind: str
    message: str
    job_id: int | None
    application_id: int | None
    created_at: datetime
    read: bool


class NotificationsResponse(BaseModel):
    unread: int
    items: list[NotificationRead]

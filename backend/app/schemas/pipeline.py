from datetime import datetime

from pydantic import BaseModel, Field

from app.core.pipeline import STAGE_LABELS, Stage
from app.schemas.candidate import ResumeFileRead
from app.schemas.ai_resume import AIResumeState
from app.schemas.client_link import ClientResumeState


class StageOption(BaseModel):
    value: str
    label: str


def stage_options(stages: list[Stage]) -> list[StageOption]:
    return [StageOption(value=stage.value, label=STAGE_LABELS[stage]) for stage in stages]


def stage_label(value: str) -> str:
    try:
        return STAGE_LABELS[Stage(value)]
    except ValueError:
        return value


class StageMoveRequest(BaseModel):
    to_stage: str = Field(max_length=30)
    note: str | None = Field(default=None, max_length=4000)
    # Moving to "finalist" (Enviado ao cliente) needs a complete opinion; with "Não recomendo", also this confirmation.
    confirm_not_recommended: bool = False
    # Only with to_stage="hired": move every other active candidate of the job to "rejected" ("Vaga preenchida").
    close_other_active: bool = False
    # Only with to_stage="hired": close the job (it leaves the site). Keep it open when there are more openings.
    close_job: bool = False


class StageMoveResponse(BaseModel):
    application_id: int
    stage: str
    stage_label: str
    stage_updated_at: datetime
    allowed_next_stages: list[StageOption]
    closed_others_count: int = 0
    job_closed: bool = False


class NoteCreate(BaseModel):
    body: str = Field(max_length=4000)
    # anotacao (default), triagem, entrevista, parecer or retorno_cliente.
    kind: str = Field(default="anotacao", max_length=20)


class NoteRead(BaseModel):
    id: int
    body: str
    author_name: str | None
    created_at: datetime
    kind: str = "anotacao"
    kind_label: str = "Anotação"


class OpinionWrite(BaseModel):
    strengths: str = Field(max_length=4000)
    concerns: str | None = Field(default=None, max_length=4000)
    availability: str | None = Field(default=None, max_length=120)
    salary_expectation: str | None = Field(default=None, max_length=120)
    recommendation: str = Field(max_length=30)
    comment: str | None = Field(default=None, max_length=4000)
    # Version the form was opened on (None for the first one): refuses to overwrite someone else's newer edit.
    based_on_version: int | None = None


class OpinionRead(BaseModel):
    version: int
    strengths: str | None
    concerns: str | None
    availability: str | None
    salary_expectation: str | None
    recommendation: str | None
    recommendation_label: str | None
    comment: str | None
    author_name: str | None
    created_at: datetime
    # Version 1 brought from the old free-text opinion: no recommendation yet.
    imported: bool


class OpinionState(BaseModel):
    # Current version (None when there is none yet) and the earlier ones, newest first.
    opinion: OpinionRead | None
    history: list[OpinionRead]
    # Whether the team can write or edit it now (from "Entrevista AK" on, or any stage once one exists).
    can_edit: bool


class AISummaryRead(BaseModel):
    version: int
    body: str
    # draft or approved.
    status: str
    # ai (generated) or edit (written from an approved version).
    origin: str
    opinion_version: int | None
    resume_use: str | None
    # Why the résumé was not sent to the AI (None when its text was used).
    resume_note: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    created_by_name: str | None
    created_at: datetime
    edited_by_name: str | None
    edited_at: datetime | None
    approved_by_name: str | None
    approved_at: datetime | None


class AISummaryState(BaseModel):
    # Latest version (draft or approved) and the latest approved one, which is what the client sees.
    current: AISummaryRead | None
    approved: AISummaryRead | None
    # OPENAI_API_KEY configured.
    available: bool
    can_generate: bool
    # Why "Gerar resumo com IA" is off (no key, no complete opinion).
    blocker: str | None
    # The opinion changed after the approved summary was written.
    opinion_changed: bool
    versions: int


class AISummaryGenerate(BaseModel):
    # False: the AI gets only the opinion, the profile and the job (the résumé is not downloaded nor sent).
    use_resume: bool = True


class AISummaryEdit(BaseModel):
    body: str = Field(max_length=8000)
    based_on_version: int


class AISummaryApprove(BaseModel):
    based_on_version: int


class StageHistoryRead(BaseModel):
    from_stage: str | None
    from_stage_label: str | None
    to_stage: str
    to_stage_label: str
    changed_by_name: str | None
    changed_by_role: str
    note: str | None
    created_at: datetime


class RecruiterJobSummary(BaseModel):
    id: int
    title: str
    company_name: str
    location: str | None
    status: str
    is_active: bool
    recruiter_id: int | None
    recruiter_name: str | None
    # Visible (not hidden) applications per stage value; every stage is present, zero included.
    stage_counts: dict[str, int]
    active_count: int
    finalists_waiting: int
    # Positions the company wants to fill (optional); drives the defaults when hiring.
    openings: int | None = None


class RecruiterJobsResponse(BaseModel):
    finalist_alert_days: int
    jobs: list[RecruiterJobSummary]


class ApplicationCard(BaseModel):
    id: int
    candidate_name: str
    city: str | None
    neighborhood: str | None
    experience_years: float | None = None
    stage: str
    stage_label: str
    stage_updated_at: datetime
    screening_status: str
    screening_score: int | None
    created_at: datetime
    waiting_client_too_long: bool
    # Another visible application of the same job has the same phone or e-mail (warning only, nothing is blocked).
    possible_duplicate: bool = False
    # Hidden by the admin (test data, mistakes): only listed for the admin when asked for.
    is_hidden: bool = False
    allowed_next_stages: list[StageOption]


class JobPipelineResponse(BaseModel):
    finalist_alert_days: int
    # Admin only: how many applications of this job are hidden (0 for recruiters).
    hidden_count: int = 0
    job: RecruiterJobSummary
    applications: list[ApplicationCard]


class CandidateContact(BaseModel):
    name: str
    email: str | None
    phone: str | None
    city: str | None
    neighborhood: str | None
    desired_role: str | None
    experience_years: float | None
    # What the candidate wrote in the profile; suggested in the opinion form.
    salary_expectation: float | None = None
    skills: str | None
    linkedin_url: str | None
    portfolio_url: str | None
    resume_url: str | None = None
    # Uploaded résumé file; open it with GET /panel/applications/{id}/resume/link.
    resume_file: ResumeFileRead | None = None
    has_account: bool


class ScreeningAnswerView(BaseModel):
    question: str
    answer: str


class ScreeningView(BaseModel):
    status: str
    score: int | None
    summary: str | None
    completed_at: datetime | None
    answers: list[ScreeningAnswerView]


class ApplicationDetail(BaseModel):
    id: int
    job_id: int
    job_title: str
    company_name: str
    created_at: datetime
    stage: str
    stage_label: str
    stage_updated_at: datetime
    finalist_summary: str | None
    opinion: OpinionState
    ai_summary: AISummaryState
    # What the client sees of the résumé on the presentation link.
    client_resume: ClientResumeState
    # "Versão AK Talent" of the résumé (AI draft, edited and approved by the team).
    ai_resume: AIResumeState
    cover_letter: str | None
    is_hidden: bool
    candidate: CandidateContact
    screening: ScreeningView
    history: list[StageHistoryRead]
    notes: list[NoteRead]
    allowed_next_stages: list[StageOption]
    # Other active, visible applications of the same job (for the "vaga preenchida" prompt on hire).
    other_active_count: int
    job_openings: int | None = None
    possible_duplicate: bool = False

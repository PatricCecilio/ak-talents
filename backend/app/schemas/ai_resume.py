from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# --- content of the "versão AK Talent" (edited by the team; also the AI answer) --------------------------------------


class ResumeExperience(BaseModel):
    role: str = Field(default="", max_length=160)
    company: str = Field(default="", max_length=160)
    period: str = Field(default="", max_length=80)
    location: str = Field(default="", max_length=120)
    highlights: list[str] = Field(default_factory=list, max_length=12)


class ResumeEducation(BaseModel):
    course: str = Field(default="", max_length=200)
    institution: str = Field(default="", max_length=200)
    period: str = Field(default="", max_length=80)


class ResumeLanguage(BaseModel):
    language: str = Field(default="", max_length=60)
    level: str = Field(default="", max_length=60)


class ResumeContent(BaseModel):
    summary: str = Field(default="", max_length=1500)
    experiences: list[ResumeExperience] = Field(default_factory=list, max_length=15)
    education: list[ResumeEducation] = Field(default_factory=list, max_length=10)
    courses: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=30)
    languages: list[ResumeLanguage] = Field(default_factory=list, max_length=8)


# The same structure for the AI (structured output: every field required, no defaults).
class AIExperience(BaseModel):
    role: str
    company: str
    period: str
    location: str
    highlights: list[str]


class AIEducation(BaseModel):
    course: str
    institution: str
    period: str


class AILanguage(BaseModel):
    language: str
    level: str


class AIResumeContent(BaseModel):
    summary: str
    experiences: list[AIExperience]
    education: list[AIEducation]
    courses: list[str]
    skills: list[str]
    languages: list[AILanguage]


# --- API ---------------------------------------------------------------------------------------------------------------


class AIResumeRead(BaseModel):
    version: int
    content: ResumeContent
    status: str
    source: str
    image_sent: bool
    page_count: int | None
    # Kinds of contact data found in the content (telefone, e-mail, CPF, endereço): approval is blocked while any.
    contacts_found: list[str]
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    created_by_name: str | None
    created_at: datetime
    edited_by_name: str | None
    edited_at: datetime | None
    approved_by_name: str | None
    approved_at: datetime | None


class AIResumeState(BaseModel):
    current: AIResumeRead | None
    approved: AIResumeRead | None
    available: bool
    # text (PDF/DOCX: from the cleaned text), image (photo: only "Ler a imagem com IA"), doc (old .doc) or none.
    resume_kind: Literal["text", "image", "doc", "none"]
    blocker: str | None
    max_pages: int


class AIResumeGenerate(BaseModel):
    source: Literal["text", "image"] = "text"
    # Required for "image": the team was told the full image (with any contacts in it) goes to OpenAI.
    confirm_image_upload: bool = False


class AIResumeEdit(BaseModel):
    content: ResumeContent
    based_on_version: int


class AIResumeApprove(BaseModel):
    based_on_version: int


class AIResumePreview(BaseModel):
    content: ResumeContent

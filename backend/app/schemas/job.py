from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.screening import PublicScreeningQuestionRead


from app.core.job_options import BRAZIL_STATES, ContractType, JobArea, JobLevel, JobWorkload


class JobBase(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=10)
    requirements: str | None = Field(default=None, max_length=5000)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    location: str | None = Field(default=None, max_length=180)
    work_mode: str | None = Field(default=None, max_length=80)
    schedule: str | None = Field(default=None, max_length=180)
    benefits: str | None = Field(default=None, max_length=2000)
    contract_type: ContractType | None = None
    openings: int | None = Field(default=None, ge=1, le=999)
    # Filters on /vagas and Google Jobs (migration 0022). All optional.
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=2)
    area: JobArea | None = None
    level: JobLevel | None = None
    workload: JobWorkload | None = None
    # Job for people with disabilities (exclusive or affirmative).
    pcd: bool = False
    # Last day applications are accepted; after it the job leaves the site by itself.
    valid_through: date | None = None


class JobCreate(JobBase):
    @field_validator("schedule", "benefits", "contract_type", "city", "state", "area", "level", "workload", mode="before")
    @classmethod
    def _blank_is_none(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("state")
    @classmethod
    def _known_state(cls, value):
        if value is None:
            return None
        value = value.upper()
        if value not in BRAZIL_STATES:
            raise ValueError("UF inválida.")
        return value

    @model_validator(mode="after")
    def _location_from_city(self) -> "JobCreate":
        # The location shown everywhere ("Campinas - SP") follows the structured city and state when they are filled.
        if self.city:
            self.city = " ".join(self.city.split())
            self.location = f"{self.city} - {self.state}" if self.state else self.city
        return self

    @model_validator(mode="after")
    def _salary_range_is_ordered(self) -> "JobCreate":
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("O salário mínimo não pode ser maior que o salário máximo.")
        return self


class JobRead(JobBase):
    id: int
    company_id: int
    slug: str
    status: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PublicJobRead(JobBase):
    id: int
    slug: str
    created_at: datetime
    # When it went public (Google Jobs "datePosted"); falls back to created_at.
    published_at: datetime | None = None
    # Only when the job shows the client company to candidates (otherwise AK recruits confidentially).
    company_name: str | None = None
    screening_questions: list[PublicScreeningQuestionRead] = []

    model_config = {"from_attributes": True}

import os
from functools import cached_property
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET_KEY = "change-this-secret-in-production"
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    PROJECT_NAME: str = "AK Talent API"
    API_V1_PREFIX: str = ""
    DATABASE_URL: str = "postgresql+psycopg2://aktalent:aktalent@localhost:5432/aktalent"
    JWT_SECRET_KEY: str = DEFAULT_JWT_SECRET_KEY
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    # Comma-separated list of exact origins, e.g. "https://aktalent.com.br,https://www.aktalent.com.br".
    BACKEND_CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Optional regex for extra origins (e.g. Vercel previews). Empty = disabled.
    BACKEND_CORS_ORIGIN_REGEX: str = ""
    AUTO_CREATE_TABLES_ON_STARTUP: bool = True
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-5.5"
    # "Gerar resumo com IA" in the panel (counted in the database): per team member per hour, per application per day.
    AI_SUMMARIES_PER_HOUR: int = 30
    AI_SUMMARIES_PER_APPLICATION_PER_DAY: int = 10
    # Presentation link for the client (no login): days until it expires, and failed attempts (unknown, expired or
    # revoked links) per visitor per hour before refusing (counted in the database).
    CLIENT_LINK_DEFAULT_DAYS: int = 15
    CLIENT_LINK_FAILED_PER_HOUR: int = 20
    APPINTELLI_INTEGRATION_SECRET: str = ""
    RATE_LIMIT_ENABLED: bool = True
    # True only when running behind Vercel: take the client IP from Vercel's (non-spoofable) headers.
    TRUST_PROXY_HEADERS: bool = False
    # Candidates "Enviado ao cliente" for longer than this are highlighted ("cobrar retorno").
    FINALIST_ALERT_DAYS: int = 5
    # Off until e-mail verification exists: typing someone's e-mail (or phone) in the public job form
    # must not attach the application to, or change, that person's account.
    LINK_PUBLIC_APPLICATIONS_BY_EMAIL: bool = False
    # Sign in with Google (ID token flow): the OAuth "Web application" Client ID. Public value, no secret needed.
    # Empty = the feature is off (POST /auth/google answers 503 and the site hides the button).
    GOOGLE_CLIENT_ID: str = ""
    # Where the Google redirect flow sends people back (the site). Locally: http://localhost:5173.
    FRONTEND_URL: str = "https://www.aktalent.com.br"
    # Client companies no longer use the system: AK operates everything and sends the results by WhatsApp.
    # Off = no company sign-up, login (password or Google), session or job posting. Code and data are kept.
    COMPANY_PORTAL_ENABLED: bool = False
    # Account e-mails ("Esqueci minha senha") through Resend. Empty key = nothing is sent (the API still answers).
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "AK Talent <nao-responda@aktalent.com.br>"
    # Replies go to AK's contact address (empty = no Reply-To).
    EMAIL_REPLY_TO: str = ""
    # Résumé files (PDF, DOC, DOCX, JPG, PNG) in a private S3-compatible bucket (Cloudflare R2). Empty keys = upload
    # off (the API answers 503 and the site hides the button); the résumé link field keeps working.
    STORAGE_ENDPOINT_URL: str = ""
    STORAGE_BUCKET: str = ""
    STORAGE_REGION: str = "auto"
    STORAGE_ACCESS_KEY_ID: str = ""
    STORAGE_SECRET_ACCESS_KEY: str = ""
    # Upload requests per candidate per hour (counted in the database, so it holds across serverless instances).
    RESUME_UPLOADS_PER_HOUR: int = 10
    # Résumés attached by the AK team in the panel: per team member, per hour.
    STAFF_RESUME_UPLOADS_PER_HOUR: int = 40
    # Screening questions (job tab, questions in the public form, answers in the panel). Off for now: the tables
    # and the data stay, turn it back on with SCREENING_QUESTIONS_ENABLED=true.
    SCREENING_QUESTIONS_ENABLED: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_postgres_scheme(cls, value: str) -> str:
        # Hosting panels often hand out "postgres://", which SQLAlchemy 2 no longer accepts.
        value = value.strip()
        if value.startswith("postgres://"):
            return "postgresql://" + value.removeprefix("postgres://")
        return value

    @model_validator(mode="after")
    def _require_strong_jwt_secret_in_production(self) -> "Settings":
        # Refuse to boot production with a missing, short or default signing key: every token
        # would be forgeable. Development and tests keep the convenient default.
        if self.ENVIRONMENT == "production":
            secret = self.JWT_SECRET_KEY.strip()
            if not secret or secret == DEFAULT_JWT_SECRET_KEY or len(secret) < MIN_JWT_SECRET_LENGTH:
                raise ValueError(
                    "JWT_SECRET_KEY inválido para produção: defina um segredo aleatório com pelo menos "
                    f"{MIN_JWT_SECRET_LENGTH} caracteres (ex.: python -c \"import secrets; "
                    "print(secrets.token_urlsafe(48))\")."
                )
        return self

    @model_validator(mode="after")
    def _reject_wildcard_cors(self) -> "Settings":
        # Browsers ignore "*" on credentialed requests, so it would silently break the frontend.
        if "*" in self.cors_origins:
            raise ValueError("BACKEND_CORS_ORIGINS não aceita '*': liste os domínios exatos separados por vírgula.")
        return self

    @cached_property
    def cors_origins(self) -> list[str]:
        # Origins never carry a path; tolerate "https://site.com/" and stray spaces from the env var.
        origins = (origin.strip().rstrip("/") for origin in self.BACKEND_CORS_ORIGINS.split(","))
        return list(dict.fromkeys(origin for origin in origins if origin))

    @cached_property
    def cors_origin_regex(self) -> str | None:
        return self.BACKEND_CORS_ORIGIN_REGEX.strip() or None

    @property
    def password_reset_enabled(self) -> bool:
        """"Esqueci minha senha" only works when e-mails can actually be sent."""
        return bool(self.RESEND_API_KEY.strip())

    @property
    def resume_storage_enabled(self) -> bool:
        return all(
            value.strip()
            for value in (
                self.STORAGE_ENDPOINT_URL,
                self.STORAGE_BUCKET,
                self.STORAGE_ACCESS_KEY_ID,
                self.STORAGE_SECRET_ACCESS_KEY,
            )
        )

    @cached_property
    def should_create_tables_on_startup(self) -> bool:
        return self.ENVIRONMENT != "production" and self.AUTO_CREATE_TABLES_ON_STARTUP


settings = Settings(_env_file=os.environ.get("AKTALENT_ENV_FILE", ".env") or None)

""""Esqueci minha senha": one-time link by e-mail, valid for 30 minutes, then a new password.

- The answer to a request is always the same, whether the account exists or not.
- Limits: per IP in the route (slowapi) and per account here (a few e-mails per hour, counted in the database, so
  the limit holds across serverless instances).
- A new request invalidates the earlier links; a link works once.
- Accounts that sign in only with Google get an e-mail telling them to use the Google button (no link).
- A new password closes every session opened before it (users.sessions_valid_after) and sends a notice e-mail.
"""

from datetime import datetime, timedelta, timezone
from html import escape

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core import messages
from app.core.config import settings
from app.core.security import get_password_hash
from app.models.password_reset import PasswordResetToken
from app.models.user import STAFF_ROLES, User, UserRole
from app.services.email_service import send_email
from app.services.identity_service import normalize_email
from app.services.staff_service import MIN_STAFF_PASSWORD_LENGTH
from app.services.token_service import generate_public_token, hash_public_token

RESET_MINUTES = 30
MAX_EMAILS_PER_HOUR = 3
MIN_PASSWORD_LENGTH = 8
RESET_PAGE_PATH = "/redefinir-senha"
LOGIN_PATHS = {
    UserRole.candidate.value: "/entrar/candidato",
    UserRole.company.value: "/entrar/empresa",
    UserRole.recruiter.value: "/recrutamento",
    UserRole.admin.value: "/equipe",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)  # SQLite returns naive UTC


def login_path(role: str) -> str:
    return LOGIN_PATHS.get(role, "/entrar")


def _first_name(user: User) -> str:
    return (user.name or "").strip().split(" ")[0] or "olá"


def _html(paragraphs: list[str], link: tuple[str, str] | None = None) -> str:
    body = "".join(f'<p style="margin:0 0 14px">{escape(text)}</p>' for text in paragraphs)
    if link:
        label, url = link
        body += (
            f'<p style="margin:22px 0"><a href="{escape(url)}" style="background:#061424;color:#ffffff;padding:12px 20px;'
            f'border-radius:8px;text-decoration:none;font-weight:600">{escape(label)}</a></p>'
            f'<p style="margin:0 0 14px;font-size:13px;color:#52637a">Se o botão não abrir, copie este endereço: {escape(url)}</p>'
        )
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.5;color:#061424;max-width:520px">'
        f'<p style="margin:0 0 18px;font-weight:700;font-size:18px">AK Talent</p>{body}</div>'
    )


def _send_reset_link(user: User, token: str) -> None:
    url = f"{settings.FRONTEND_URL.rstrip('/')}{RESET_PAGE_PATH}#token={token}"
    lines = [
        f"Olá, {_first_name(user)}.",
        "Recebemos um pedido para criar uma nova senha na sua conta da AK Talent.",
        f"O link abaixo vale por {RESET_MINUTES} minutos e só pode ser usado uma vez.",
        "Se não foi você, ignore este e-mail: sua senha atual continua valendo.",
    ]
    text = "\n\n".join(lines[:3] + [f"Criar nova senha: {url}", lines[3]])
    send_email(user.email, "Crie uma nova senha · AK Talent", text, _html(lines[:3] + [lines[3]], ("Criar nova senha", url)))


def _send_google_notice(user: User) -> None:
    url = f"{settings.FRONTEND_URL.rstrip('/')}{login_path(user.role)}"
    lines = [
        f"Olá, {_first_name(user)}.",
        "Recebemos um pedido para criar uma nova senha, mas a sua conta da AK Talent entra com o Google e não tem senha.",
        "Para entrar, use o botão \"Continuar com Google\" com este mesmo e-mail.",
        "Se não foi você, pode ignorar este e-mail.",
    ]
    text = "\n\n".join(lines[:3] + [f"Entrar: {url}", lines[3]])
    send_email(user.email, "Sua conta AK Talent entra com o Google", text, _html(lines, ("Entrar na AK Talent", url)))


def _send_changed_notice(user: User) -> None:
    lines = [
        f"Olá, {_first_name(user)}.",
        "A senha da sua conta da AK Talent foi alterada agora. Por segurança, as sessões abertas foram encerradas.",
        "Se não foi você, responda este e-mail para falar com a AK Talent.",
    ]
    send_email(user.email, "Sua senha foi alterada · AK Talent", "\n\n".join(lines), _html(lines))


def _may_use_password_login(user: User) -> bool:
    if not user.is_active:
        return False  # deactivated accounts (including LGPD-erased ones) get nothing
    if user.role == UserRole.company.value and not settings.COMPANY_PORTAL_ENABLED:
        return False
    return True


def request_password_reset(db: Session, email: str) -> None:
    """Sends the e-mail when it applies. Returns nothing: the caller always answers the same message."""
    normalized = normalize_email(email)
    user = db.query(User).filter(func.lower(User.email) == normalized).first()
    if user is None or not _may_use_password_login(user):
        return
    now = _now()
    sent_last_hour = (
        db.query(func.count(PasswordResetToken.id))
        .filter(PasswordResetToken.user_id == user.id, PasswordResetToken.created_at >= now - timedelta(hours=1))
        .scalar()
        or 0
    )
    if sent_last_hour >= MAX_EMAILS_PER_HOUR:
        return

    if user.hashed_password is None:
        db.add(PasswordResetToken(user_id=user.id, kind="google_notice", token_hash=None, expires_at=now, created_at=now))
        db.commit()
        _send_google_notice(user)
        return

    # Only the newest link works.
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id, PasswordResetToken.kind == "reset", PasswordResetToken.used_at.is_(None)
    ).update({PasswordResetToken.used_at: now}, synchronize_session=False)
    token = generate_public_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            kind="reset",
            token_hash=hash_public_token(token),
            expires_at=now + timedelta(minutes=RESET_MINUTES),
            created_at=now,
        )
    )
    db.commit()
    _send_reset_link(user, token)


def _min_length(user: User) -> int:
    return MIN_STAFF_PASSWORD_LENGTH if user.role in STAFF_ROLES else MIN_PASSWORD_LENGTH


def reset_password(db: Session, token: str, new_password: str) -> str:
    """Sets the new password and returns the login page of the account (/entrar/candidato, /recrutamento, /equipe)."""
    invalid = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=messages.PASSWORD_RESET_LINK_INVALID)
    if not token:
        raise invalid
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == hash_public_token(token), PasswordResetToken.kind == "reset")
        .first()
    )
    now = _now()
    if row is None or row.used_at is not None or _as_utc(row.expires_at) <= now:
        raise invalid
    user = db.get(User, row.user_id)
    if user is None or not _may_use_password_login(user):
        raise invalid
    minimum = _min_length(user)
    if len(new_password) < minimum:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=messages.PASSWORD_TOO_SHORT.format(minimum=minimum),
        )

    user.hashed_password = get_password_hash(new_password)
    # Every session opened before now stops working (JWT "iat" has whole seconds: round up).
    user.sessions_valid_after = now.replace(microsecond=0) + timedelta(seconds=1)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id, PasswordResetToken.kind == "reset", PasswordResetToken.used_at.is_(None)
    ).update({PasswordResetToken.used_at: now}, synchronize_session=False)
    db.commit()
    _send_changed_notice(user)
    return login_path(user.role)

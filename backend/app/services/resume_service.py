"""Résumé as a file: upload (straight to the private bucket), check, replace, remove, open and erase.

Flow (Vercel takes at most 4.5 MB per request, so the file never passes through the API):
1. start_upload: checks the extension, the size (up to 5 MB) and the per-hour limit, records the attempt and answers
   with a signed upload link valid for 5 minutes, bound to that exact size and Content-Type, under pending/.
2. The browser sends the file to the bucket.
3. confirm_upload: reads what arrived, checks the REAL type by its bytes, removes the metadata of photos and stores
   it under resumes/<candidate>/. The previous file is deleted. A rejected file is deleted at once.

The AK team (admin, or the recruiter of a job the candidate applied to) can do the same from the panel; the file then
records who attached it (resume_uploaded_by_user_id).

Files are opened only through a link signed on the spot, valid for 5 minutes. It downloads the file, except in the
panel, where PDF and photos are shown in the page (inline). The bucket
keys always start with pending/<candidate id>/ or resumes/<candidate id>/, so erasing a candidate deletes both
prefixes whole (including any file a failed replacement may have left behind).
"""

import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core import messages
from app.core.config import settings
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.resume_upload import ResumeUpload
from app.models.user import User, UserRole
from app.schemas.candidate import ResumeFileRead, ResumeLink, ResumeUploadStart, ResumeUploadTicket
from app.schemas.client_link import ClientResumeCheck, ClientResumeRead, ClientResumeState
from app.services import resume_storage
from app.services.resume_files import (
    IMAGE_TYPES,
    KINDS,
    MAX_RESUME_BYTES,
    InvalidResumeFile,
    detect_kind,
    kind_for_file_name,
    safe_file_name,
    strip_image_metadata,
)
from app.services.resume_storage import ObjectTooLarge, ResumeStorage, StorageError
from app.services.resume_text import extract_resume_text, find_contacts

logger = logging.getLogger(__name__)

UPLOAD_LINK_SECONDS = 5 * 60
DOWNLOAD_LINK_SECONDS = 5 * 60
# After this, an upload that was never confirmed cannot be confirmed any more (the bucket rule deletes it later).
CONFIRM_WINDOW = timedelta(minutes=30)
FILE_COLUMNS = (
    "resume_file_key",
    "resume_file_name",
    "resume_file_type",
    "resume_file_size",
    "resume_file_uploaded_at",
    "resume_uploaded_by_user_id",
)
# Shown in the page by the browser itself (PDF viewer, image). DOC/DOCX are always downloaded.
INLINE_TYPES = ("pdf", "jpg", "png")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)  # SQLite returns naive UTC


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _storage() -> ResumeStorage:
    storage = resume_storage.get_resume_storage()
    if storage is None:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_UPLOAD_UNAVAILABLE)
    return storage


def _own_candidate(db: Session, user: User) -> Candidate:
    if user.role != UserRole.candidate.value:
        raise _error(status.HTTP_403_FORBIDDEN, messages.CANDIDATES_ONLY)
    candidate = db.query(Candidate).filter(Candidate.user_id == user.id).first()
    if candidate is None:
        candidate = Candidate(user_id=user.id, full_name=user.name, source="conta")
        db.add(candidate)
        db.flush()
    return candidate


def _token() -> str:
    return secrets.token_urlsafe(18)


def resume_file_read(candidate: Candidate, *, for_staff: bool = False) -> ResumeFileRead | None:
    """for_staff: also the name of the team member who attached it (the candidate only sees "by the AK team")."""
    if not candidate.resume_file_key or candidate.resume_file_type not in KINDS:
        return None
    by_team = candidate.resume_uploaded_by_user_id is not None
    uploader = candidate.resume_uploaded_by if for_staff and by_team else None
    return ResumeFileRead(
        name=candidate.resume_file_name or f"curriculo.{KINDS[candidate.resume_file_type].extension}",
        type=candidate.resume_file_type,
        size=candidate.resume_file_size or 0,
        uploaded_at=candidate.resume_file_uploaded_at,
        uploaded_by_team=by_team,
        uploaded_by_name=uploader.name if uploader else None,
    )


def _clear_file(candidate: Candidate) -> None:
    for column in FILE_COLUMNS:
        setattr(candidate, column, None)


def _delete_quietly(storage: ResumeStorage, key: str | None) -> None:
    """Best effort: a key left behind is removed with the candidate's prefix on erasure (or by the pending/ rule)."""
    if not key:
        return
    try:
        storage.delete(key)
    except StorageError:
        logger.warning("Résumé file could not be deleted now (it will go with the candidate's prefix on erasure).")


# --- candidate -------------------------------------------------------------------------------------------------------


def start_upload(db: Session, user: User, payload: ResumeUploadStart) -> ResumeUploadTicket:
    storage = _storage()
    kind = _checked_kind(payload)
    return _start_for(db, storage, _own_candidate(db, user), payload, kind)


def _checked_kind(payload: ResumeUploadStart):
    kind = kind_for_file_name(payload.file_name)
    if kind is None:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_INVALID_EXTENSION)
    if payload.size <= 0:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_EMPTY)
    if payload.size > MAX_RESUME_BYTES:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_TOO_LARGE)
    return kind


def _start_for(
    db: Session,
    storage: ResumeStorage,
    candidate: Candidate,
    payload: ResumeUploadStart,
    kind,
    staff: User | None = None,
    application_id: int | None = None,
) -> ResumeUploadTicket:
    """staff: the AK team member attaching it in the panel (None: the candidate). Each has its own per-hour limit."""
    since = _now() - timedelta(hours=1)
    if staff is None:
        recent = (
            db.query(func.count(ResumeUpload.id))
            .filter(
                ResumeUpload.candidate_id == candidate.id,
                ResumeUpload.uploaded_by_user_id.is_(None),
                ResumeUpload.created_at >= since,
            )
            .scalar()
        )
        if recent >= settings.RESUME_UPLOADS_PER_HOUR:
            raise _error(status.HTTP_429_TOO_MANY_REQUESTS, messages.RESUME_UPLOAD_LIMIT)
    else:
        recent = (
            db.query(func.count(ResumeUpload.id))
            .filter(ResumeUpload.uploaded_by_user_id == staff.id, ResumeUpload.created_at >= since)
            .scalar()
        )
        if recent >= settings.STAFF_RESUME_UPLOADS_PER_HOUR:
            raise _error(status.HTTP_429_TOO_MANY_REQUESTS, messages.RESUME_STAFF_UPLOAD_LIMIT)

    upload = ResumeUpload(
        candidate_id=candidate.id,
        uploaded_by_user_id=staff.id if staff else None,
        application_id=application_id,
        storage_key=f"pending/{candidate.id}/{_token()}.{kind.extension}",
        file_name=safe_file_name(payload.file_name, kind),
        declared_size=payload.size,
        status="pending",
    )
    db.add(upload)
    db.commit()
    signed = storage.signed_upload(upload.storage_key, kind.content_type, payload.size, UPLOAD_LINK_SECONDS)
    return ResumeUploadTicket(
        upload_id=upload.id,
        upload_url=signed.url,
        headers=signed.headers,
        expires_in=UPLOAD_LINK_SECONDS,
        max_bytes=MAX_RESUME_BYTES,
    )


def _reject(db: Session, storage: ResumeStorage, upload: ResumeUpload, detail: str) -> HTTPException:
    _delete_quietly(storage, upload.storage_key)
    upload.status = "rejected"
    db.commit()
    return _error(status.HTTP_422_UNPROCESSABLE_ENTITY, detail)


def confirm_upload(db: Session, user: User, upload_id: int) -> ResumeFileRead:
    storage = _storage()
    return _confirm_for(db, storage, _own_candidate(db, user), upload_id)


def _confirm_for(
    db: Session, storage: ResumeStorage, candidate: Candidate, upload_id: int, staff: User | None = None
) -> ResumeFileRead:
    # Only who started an upload confirms it (the candidate, or that same team member).
    started_by = ResumeUpload.uploaded_by_user_id == staff.id if staff else ResumeUpload.uploaded_by_user_id.is_(None)
    upload = (
        db.query(ResumeUpload)
        .filter(
            ResumeUpload.id == upload_id,
            ResumeUpload.candidate_id == candidate.id,
            ResumeUpload.status == "pending",
            ResumeUpload.application_id.is_(None),
            started_by,
        )
        .first()
    )
    data, kind = _received(db, storage, upload)

    final_key = f"resumes/{candidate.id}/{_token()}.{kind.extension}"
    try:
        storage.write(final_key, data, kind.content_type)
    except StorageError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_STORAGE_ERROR) from None

    previous_key = candidate.resume_file_key
    candidate.resume_file_key = final_key
    candidate.resume_file_name = safe_file_name(upload.file_name, kind)
    candidate.resume_file_type = kind.type
    candidate.resume_file_size = len(data)
    candidate.resume_file_uploaded_at = _now()
    candidate.resume_uploaded_by_user_id = staff.id if staff else None
    upload.status = "confirmed"
    db.commit()

    _delete_quietly(storage, upload.storage_key)
    if previous_key and previous_key != final_key:
        _delete_quietly(storage, previous_key)
    db.refresh(candidate)
    return resume_file_read(candidate, for_staff=staff is not None)


def _received(db: Session, storage: ResumeStorage, upload: ResumeUpload | None):
    """The uploaded bytes and their real type, or an error (the attempt is marked rejected when the file is bad)."""
    if upload is None or _now() - _as_utc(upload.created_at) > CONFIRM_WINDOW:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_UPLOAD_EXPIRED)

    try:
        data = storage.read(upload.storage_key, MAX_RESUME_BYTES)
    except ObjectTooLarge:
        raise _reject(db, storage, upload, messages.RESUME_TOO_LARGE) from None
    except StorageError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_STORAGE_ERROR) from None
    if data is None:
        # Not there (yet): the attempt stays pending, so the candidate can send it again within the window.
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_NOT_RECEIVED)
    if not data:
        raise _reject(db, storage, upload, messages.RESUME_EMPTY)

    kind = detect_kind(data)
    if kind is None:
        raise _reject(db, storage, upload, messages.RESUME_INVALID_FILE)
    if kind.type in IMAGE_TYPES:
        try:
            data = strip_image_metadata(data, kind)
        except InvalidResumeFile:
            raise _reject(db, storage, upload, messages.RESUME_INVALID_FILE) from None
    return data, kind


def remove_own_resume(db: Session, user: User) -> None:
    remove_file(db, _own_candidate(db, user))


def remove_file(db: Session, candidate: Candidate) -> None:
    """Deletes the current file (the résumé link, if any, stays). Callers check who may do it."""
    if not candidate.resume_file_key:
        raise _error(status.HTTP_404_NOT_FOUND, messages.RESUME_FILE_MISSING)
    storage = _storage()
    try:
        storage.delete(candidate.resume_file_key)
    except StorageError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_STORAGE_ERROR) from None
    _clear_file(candidate)
    db.commit()


def signed_link_for(candidate: Candidate, inline: bool = False) -> ResumeLink:
    """A 5-minute link to the candidate's file. Callers check who may open it before calling this.

    inline (panel): PDF and photos open in the page, with the Content-Type of the type detected from the file's
    bytes when it was received (never the one the browser declared). DOC/DOCX always download."""
    file = resume_file_read(candidate)
    if file is None:
        raise _error(status.HTTP_404_NOT_FOUND, messages.RESUME_FILE_MISSING)
    storage = _storage()
    show_inline = inline and file.type in INLINE_TYPES
    url = storage.signed_download(
        candidate.resume_file_key, file.name, KINDS[file.type].content_type, DOWNLOAD_LINK_SECONDS, inline=show_inline
    )
    return ResumeLink(url=url, expires_in=DOWNLOAD_LINK_SECONDS, file_name=file.name, inline=show_inline)


def own_resume_link(db: Session, user: User) -> ResumeLink:
    return signed_link_for(_own_candidate(db, user))


# --- AK team, in the panel (callers check that the team member may reach this candidate) ---------------------------


def start_staff_upload(db: Session, staff: User, candidate: Candidate, payload: ResumeUploadStart) -> ResumeUploadTicket:
    storage = _storage()
    kind = _checked_kind(payload)
    return _start_for(db, storage, candidate, payload, kind, staff=staff)


def confirm_staff_upload(db: Session, staff: User, candidate: Candidate, upload_id: int) -> ResumeFileRead:
    storage = _storage()
    return _confirm_for(db, storage, candidate, upload_id, staff=staff)


# --- public application form (no account) ---------------------------------------------------------------------------
#
# The public form answers with a 256-bit token (the same one used for the screening questions). With it, and only
# within PUBLIC_UPLOAD_WINDOW of the application, the person may attach ONE file to the candidate record of that
# application. Like the rest of the public form, it never overwrites existing data: a record that already has a file
# keeps it, and records tied to an account are never touched (account holders use "Meu perfil").


PUBLIC_UPLOAD_WINDOW = timedelta(hours=1)


def public_upload_state(candidate: Candidate) -> tuple[bool, bool]:
    """(upload_available, already_on_file) for the answer of the public form."""
    if candidate.user_id is not None or candidate.anonymized_at is not None:
        return False, False
    if candidate.resume_file_key:
        return False, True
    return resume_storage.upload_enabled(), False


def _public_candidate(db: Session, token: str) -> Candidate:
    from app.services.screening_service import get_application_by_public_token

    application = get_application_by_public_token(db, token)
    candidate = application.candidate
    if _now() - _as_utc(application.created_at) > PUBLIC_UPLOAD_WINDOW:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, messages.RESUME_PUBLIC_WINDOW_CLOSED)
    if candidate.user_id is not None or candidate.anonymized_at is not None:
        raise _error(status.HTTP_403_FORBIDDEN, messages.RESUME_PUBLIC_USE_PROFILE)
    if candidate.resume_file_key:
        raise _error(status.HTTP_409_CONFLICT, messages.RESUME_PUBLIC_ALREADY_ON_FILE)
    return candidate


def start_public_upload(db: Session, token: str, payload: ResumeUploadStart) -> ResumeUploadTicket:
    storage = _storage()
    kind = _checked_kind(payload)
    return _start_for(db, storage, _public_candidate(db, token), payload, kind)


def confirm_public_upload(db: Session, token: str, upload_id: int) -> ResumeFileRead:
    storage = _storage()
    return _confirm_for(db, storage, _public_candidate(db, token), upload_id)


# --- LGPD erasure ----------------------------------------------------------------------------------------------------


def erase_candidate_files(db: Session, candidate: Candidate) -> int:
    """Deletes every file of the candidate in the bucket (current, replaced and pending) and the upload records
    (they hold file names). Returns how many files were deleted. Raises 503 and changes nothing in the database if
    the bucket cannot be reached, so the erasure is never reported as done while a file is still stored."""
    storage = resume_storage.get_resume_storage()
    deleted = 0
    if storage is None:
        if candidate.resume_file_key:
            raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.ERASURE_FILES_FAILED)
    else:
        try:
            for prefix in (f"resumes/{candidate.id}/", f"pending/{candidate.id}/"):
                deleted += storage.delete_prefix(prefix)
        except StorageError:
            raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.ERASURE_FILES_FAILED) from None
    db.query(ResumeUpload).filter(ResumeUpload.candidate_id == candidate.id).delete(synchronize_session=False)
    _clear_file(candidate)
    return deleted


# --- résumé shown to the client on the presentation link ------------------------------------------------------------
#
# Nothing is shown unless the team chose: the candidate's own file, after someone checked that it has no phone, e-mail
# or address (the check is tied to that exact file), or a version without contacts attached in the panel.


def client_resume_valid(application: Application) -> bool:
    if application.client_resume_mode == "original":
        return bool(application.client_resume_key and application.client_resume_key == application.candidate.resume_file_key)
    # redacted: a version without contacts attached by the team; ak: the "versão AK Talent" PDF approved in the panel.
    return application.client_resume_mode in ("redacted", "ak") and bool(application.client_resume_key)


def client_resume_state(application: Application) -> ClientResumeState:
    current = None
    if application.client_resume_mode:
        set_by = application.client_resume_set_by
        current = ClientResumeRead(
            mode=application.client_resume_mode,
            name=application.client_resume_name,
            type=application.client_resume_type,
            size=application.client_resume_size,
            set_by_name=set_by.name if set_by else None,
            set_at=application.client_resume_set_at,
            valid=client_resume_valid(application),
        )
    return ClientResumeState(current=current, original_available=bool(application.candidate.resume_file_key))


def _clear_client_resume(application: Application, storage: ResumeStorage | None) -> None:
    if application.client_resume_mode in ("redacted", "ak") and application.client_resume_key and storage is not None:
        _delete_quietly(storage, application.client_resume_key)
    application.client_resume_mode = None
    application.client_resume_key = None
    application.client_resume_name = None
    application.client_resume_type = None
    application.client_resume_size = None
    application.client_resume_set_by_user_id = None
    application.client_resume_set_at = None


CONTACTS_FOUND = "Encontramos possíveis contatos neste arquivo: {found}. Anexe uma versão sem contatos."
CANNOT_VERIFY = "Não conseguimos verificar este arquivo automaticamente; confira com atenção."
NOTHING_FOUND = "Verificação automática: não encontramos telefone, e-mail, CPF nem endereço. Confira mesmo assim."


def check_original_for_client(application: Application) -> ClientResumeCheck:
    """Looks for contact data in the candidate's own file (PDF or DOCX with text), with the same patterns that clean
    the résumé for the AI. Photos, scans, .doc files and files that cannot be read are left to a person."""
    candidate = application.candidate
    if not candidate.resume_file_key:
        return ClientResumeCheck(status="none", found=[], message=None)
    if candidate.resume_file_type not in ("pdf", "docx"):
        return ClientResumeCheck(status="unverifiable", found=[], message=CANNOT_VERIFY)
    storage = resume_storage.get_resume_storage()
    try:
        data = storage.read(candidate.resume_file_key, MAX_RESUME_BYTES) if storage else None
    except Exception:  # noqa: BLE001 - an unreachable file is checked by a person
        logger.warning("Could not download the résumé to check it (application %s)", application.id)
        data = None
    text = extract_resume_text(data, candidate.resume_file_type)
    if text.status != "text":
        return ClientResumeCheck(status="unverifiable", found=[], message=CANNOT_VERIFY)
    known = (candidate.phone, candidate.email, candidate.user.email if candidate.user else None)
    found = find_contacts(text.text, known)
    if found:
        return ClientResumeCheck(status="contacts", found=found, message=CONTACTS_FOUND.format(found=", ".join(found)))
    return ClientResumeCheck(status="clean", found=[], message=NOTHING_FOUND)


def use_original_for_client(db: Session, staff: User, application: Application) -> ClientResumeState:
    """The team checked the candidate's file has no phone, e-mail or address: the client may see it as it is.
    Refused when the automatic check finds contact data (the team attaches a version without contacts instead)."""
    candidate = application.candidate
    if not candidate.resume_file_key:
        raise _error(status.HTTP_404_NOT_FOUND, messages.RESUME_FILE_MISSING)
    check = check_original_for_client(application)
    if check.status == "contacts":
        raise _error(status.HTTP_409_CONFLICT, check.message or CONTACTS_FOUND)
    _clear_client_resume(application, resume_storage.get_resume_storage())
    application.client_resume_mode = "original"
    application.client_resume_key = candidate.resume_file_key
    application.client_resume_name = candidate.resume_file_name
    application.client_resume_type = candidate.resume_file_type
    application.client_resume_size = candidate.resume_file_size
    application.client_resume_set_by_user_id = staff.id
    application.client_resume_set_at = _now()
    db.commit()
    db.refresh(application)
    return client_resume_state(application)


def stop_showing_to_client(db: Session, application: Application) -> ClientResumeState:
    _clear_client_resume(application, resume_storage.get_resume_storage())
    db.commit()
    db.refresh(application)
    return client_resume_state(application)


def start_client_upload(db: Session, staff: User, application: Application, payload: ResumeUploadStart) -> ResumeUploadTicket:
    storage = _storage()
    kind = _checked_kind(payload)
    return _start_for(db, storage, application.candidate, payload, kind, staff=staff, application_id=application.id)


def confirm_client_upload(db: Session, staff: User, application: Application, upload_id: int) -> ClientResumeState:
    """The version without contacts: its own file (the candidate's file is not touched), shown to the client."""
    storage = _storage()
    upload = (
        db.query(ResumeUpload)
        .filter(
            ResumeUpload.id == upload_id,
            ResumeUpload.application_id == application.id,
            ResumeUpload.uploaded_by_user_id == staff.id,
            ResumeUpload.status == "pending",
        )
        .first()
    )
    data, kind = _received(db, storage, upload)
    # Under the candidate's prefix, so the LGPD erasure deletes it with the rest.
    final_key = f"resumes/{application.candidate_id}/client-{_token()}.{kind.extension}"
    try:
        storage.write(final_key, data, kind.content_type)
    except StorageError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_STORAGE_ERROR) from None
    _clear_client_resume(application, storage)
    application.client_resume_mode = "redacted"
    application.client_resume_key = final_key
    application.client_resume_name = safe_file_name(upload.file_name, kind)
    application.client_resume_type = kind.type
    application.client_resume_size = len(data)
    application.client_resume_set_by_user_id = staff.id
    application.client_resume_set_at = _now()
    upload.status = "confirmed"
    db.commit()
    _delete_quietly(storage, upload.storage_key)
    db.refresh(application)
    return client_resume_state(application)


def use_ak_version_for_client(db: Session, staff: User, application: Application, pdf: bytes, file_name: str) -> str:
    """Stores the approved "versão AK Talent" PDF and makes it the résumé the client sees. Returns its key (no commit)."""
    storage = _storage()
    key = f"resumes/{application.candidate_id}/client-ak-{_token()}.pdf"
    try:
        storage.write(key, pdf, KINDS["pdf"].content_type)
    except StorageError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, messages.RESUME_STORAGE_ERROR) from None
    _clear_client_resume(application, storage)
    application.client_resume_mode = "ak"
    application.client_resume_key = key
    application.client_resume_name = file_name
    application.client_resume_type = "pdf"
    application.client_resume_size = len(pdf)
    application.client_resume_set_by_user_id = staff.id
    application.client_resume_set_at = _now()
    return key


def client_resume_link(application: Application) -> ResumeLink:
    """A 5-minute link to what the client may see (callers check the presentation link first)."""
    if not client_resume_valid(application) or application.client_resume_type not in KINDS:
        raise _error(status.HTTP_404_NOT_FOUND, messages.RESUME_FILE_MISSING)
    storage = _storage()
    file_type = application.client_resume_type
    show_inline = file_type in INLINE_TYPES
    name = application.client_resume_name or f"curriculo.{KINDS[file_type].extension}"
    url = storage.signed_download(application.client_resume_key, name, KINDS[file_type].content_type, DOWNLOAD_LINK_SECONDS, inline=show_inline)
    return ResumeLink(url=url, expires_in=DOWNLOAD_LINK_SECONDS, file_name=name, inline=show_inline)

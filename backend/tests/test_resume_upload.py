import io
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import candidates, jobs, panel, public, recruiter
from app.core import messages
from app.core.config import settings
from app.core.errors import install_error_handlers
from app.core.rate_limit import limiter
from app.core.security import create_access_token, get_password_hash
from app.database.base import Base
from app.database.session import get_db
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.company import Company
from app.models.job import Job
from app.models.data_deletion import DataDeletionLog
from app.models.resume_upload import ResumeUpload
from app.models.user import User
from app.services import resume_files, resume_storage
from app.services.resume_storage import ObjectTooLarge, S3ResumeStorage, SignedUpload, StorageError

MB = 1024 * 1024


# --- sample files ---------------------------------------------------------------------------------------------------


def pdf_bytes() -> bytes:
    return b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


def docx_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def doc_bytes() -> bytes:
    # OLE compound file header + a directory entry named "WordDocument" (UTF-16LE), as in Word 97-2003 files.
    return bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 504 + "WordDocument".encode("utf-16-le") + b"\x00" * 64


def jpeg_with_gps() -> bytes:
    image = Image.new("RGB", (40, 20), (200, 30, 30))
    exif = Image.Exif()
    exif[0x010F] = "CameraMaker"  # Make
    exif[0x0112] = 6  # Orientation: rotate 90° to show upright
    exif[0x8825] = {1: "S", 2: (23.0, 33.0, 1.0)}  # GPSInfo
    output = io.BytesIO()
    image.save(output, format="JPEG", exif=exif)
    return output.getvalue()


def png_with_text() -> bytes:
    from PIL import PngImagePlugin

    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "Ana Souza")
    output = io.BytesIO()
    Image.new("RGB", (10, 10), (0, 120, 200)).save(output, format="PNG", pnginfo=info)
    return output.getvalue()


class FakeStorage:
    """In-memory bucket. Uploads land only when a test calls put_from_browser (like the real browser PUT)."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.signed_uploads: list[tuple[str, str, int, int]] = []
        self.fail = False

    def _check(self) -> None:
        if self.fail:
            raise StorageError("bucket offline")

    def signed_upload(self, key, content_type, size, expires_in):
        self.signed_uploads.append((key, content_type, size, expires_in))
        return SignedUpload(url=f"https://bucket.test/{key}?signed=1", headers={"Content-Type": content_type})

    def signed_download(self, key, file_name, content_type, expires_in, inline=False):
        mode = "inline" if inline else "download"
        return f"https://bucket.test/{key}?{mode}={file_name}&type={content_type}&expires={expires_in}"

    def read(self, key, max_bytes):
        self._check()
        if key not in self.objects:
            return None
        data = self.objects[key][0]
        if len(data) > max_bytes:
            raise ObjectTooLarge(key)
        return data

    def write(self, key, data, content_type):
        self._check()
        self.objects[key] = (data, content_type)

    def delete(self, key):
        self._check()
        self.objects.pop(key, None)

    def delete_prefix(self, prefix):
        self._check()
        keys = [key for key in self.objects if key.startswith(prefix)]
        for key in keys:
            del self.objects[key]
        return len(keys)

    def put_from_browser(self, ticket: dict, data: bytes) -> None:
        key = urlparse(ticket["upload_url"]).path.lstrip("/")
        self.objects[key] = (data, ticket["headers"]["Content-Type"])


class ResumeTestBase(unittest.TestCase):
    def setUp(self) -> None:
        limiter.reset()
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        with self.SessionLocal() as db:
            self.users = {}
            for key, role in (("ana", "candidate"), ("bia", "candidate"), ("admin", "admin"), ("rita", "recruiter"), ("lia", "recruiter")):
                user = User(name=f"{key.title()} Souza", email=f"{key}@example.com", hashed_password=get_password_hash("senha-123456789"), role=role, is_active=True)
                db.add(user)
                self.users[key] = user
            db.flush()
            self.ana = Candidate(user_id=self.users["ana"].id, full_name="Ana Souza", source="conta", resume_url="https://drive.google.com/cv-ana")
            self.bia = Candidate(user_id=self.users["bia"].id, full_name="Bia Souza", source="conta")
            db.add_all([self.ana, self.bia])
            company = Company(company_name="Cliente", status="approved")
            db.add(company)
            db.flush()
            for slug in ("atendente", "caixa"):
                db.add(Job(company_id=company.id, title=slug.title(), slug=slug, description="Vaga.", status="approved", is_active=True))
            db.commit()

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        api = FastAPI()
        install_error_handlers(api)
        api.include_router(candidates.router, prefix="/candidates")
        api.include_router(panel.router, prefix="/panel")
        api.include_router(jobs.router, prefix="/jobs")
        api.include_router(public.router, prefix="/public")
        api.include_router(recruiter.router, prefix="/recruiter")
        api.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(api)

        self.storage = FakeStorage()
        for name, value in (("get_resume_storage", self.storage), ("upload_enabled", True)):
            patcher = mock.patch.object(resume_storage, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, method: str, path: str, who: str = "ana", **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(self.users[who].id)}"}
        return self.client.request(method, path, headers=headers, **kwargs)

    def start(self, file_name: str, size: int, who: str = "ana"):
        return self.call("POST", "/candidates/me/resume/upload", who=who, json={"file_name": file_name, "size": size})

    def upload(self, file_name: str, data: bytes, who: str = "ana"):
        ticket = self.start(file_name, len(data), who=who)
        self.assertEqual(ticket.status_code, 200, ticket.text)
        self.storage.put_from_browser(ticket.json(), data)
        return self.call("POST", "/candidates/me/resume/confirm", who=who, json={"upload_id": ticket.json()["upload_id"]})

    def candidate(self, candidate_id: int) -> Candidate:
        with self.SessionLocal() as db:
            return db.get(Candidate, candidate_id)

    def stored_resumes(self) -> list[str]:
        return sorted(key for key in self.storage.objects if key.startswith("resumes/"))


class ResumeUploadTestCase(ResumeTestBase):
    def test_upload_ticket_is_bound_to_type_size_and_pending_folder(self) -> None:
        response = self.start("Currículo Ana.PDF", 12345)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["method"], "PUT")
        self.assertEqual(body["headers"], {"Content-Type": "application/pdf"})
        self.assertEqual(body["expires_in"], 300)
        self.assertEqual(body["max_bytes"], 5 * MB)
        key, content_type, size, expires = self.storage.signed_uploads[0]
        self.assertTrue(key.startswith(f"pending/{self.ana.id}/") and key.endswith(".pdf"))
        self.assertEqual((content_type, size, expires), ("application/pdf", 12345, 300))
        with self.SessionLocal() as db:
            upload = db.query(ResumeUpload).one()
            self.assertEqual((upload.status, upload.file_name, upload.declared_size), ("pending", "Currículo Ana.pdf", 12345))

    def test_pdf_doc_docx_are_accepted_and_shown_on_the_profile(self) -> None:
        for name, data, kind in (("cv.pdf", pdf_bytes(), "pdf"), ("cv.doc", doc_bytes(), "doc"), ("cv.docx", docx_bytes(), "docx")):
            response = self.upload(name, data)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["type"], kind)
            self.assertEqual(response.json()["name"], name)
            self.assertEqual(response.json()["size"], len(data))
        profile = self.call("GET", "/candidates/me").json()
        self.assertEqual(profile["resume_file"]["type"], "docx")
        self.assertTrue(profile["resume_upload_enabled"])
        # The link stays as an option, side by side with the file.
        self.assertEqual(profile["resume_url"], "https://drive.google.com/cv-ana")
        # The storage key is never exposed.
        self.assertNotIn("resumes/", str(profile))

    def test_replacing_deletes_the_previous_file_and_the_pending_copy(self) -> None:
        self.upload("cv.pdf", pdf_bytes())
        first = self.candidate(self.ana.id).resume_file_key
        self.upload("novo.docx", docx_bytes())
        candidate = self.candidate(self.ana.id)
        self.assertNotEqual(candidate.resume_file_key, first)
        self.assertEqual(self.stored_resumes(), [candidate.resume_file_key])
        self.assertFalse([key for key in self.storage.objects if key.startswith("pending/")])
        self.assertEqual(self.storage.objects[candidate.resume_file_key][1], resume_files.KINDS["docx"].content_type)

    def test_real_type_wins_over_the_extension(self) -> None:
        # A PDF named .doc is stored and offered as a PDF.
        response = self.upload("cv.doc", pdf_bytes())
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["type"], response.json()["name"]), ("pdf", "cv.pdf"))

    def test_fake_files_are_rejected_and_deleted(self) -> None:
        cases = (
            ("cv.pdf", b"MZ\x90\x00 an executable renamed to pdf"),
            ("cv.docx", b"PK\x03\x04 not really a zip"),
            ("cv.docx", self._zip_without_word()),
            ("cv.doc", bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 600),  # OLE without a Word stream (e.g. .xls)
            ("cv.png", b"<html><script>alert(1)</script></html>"),
            ("cv.jpg", b"\xff\xd8\xff\xe0 truncated jpeg"),
        )
        for name, data in cases:
            response = self.upload(name, data)
            self.assertEqual(response.status_code, 422, name)
            self.assertEqual(response.json()["detail"], messages.RESUME_INVALID_FILE)
        self.assertEqual(self.storage.objects, {})
        self.assertIsNone(self.candidate(self.ana.id).resume_file_key)
        with self.SessionLocal() as db:
            self.assertEqual({row.status for row in db.query(ResumeUpload)}, {"rejected"})

    @staticmethod
    def _zip_without_word() -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("xl/workbook.xml", "<workbook/>")
        return buffer.getvalue()

    def test_extension_and_size_are_checked_before_signing(self) -> None:
        for name, size, detail in (
            ("cv.exe", 100, messages.RESUME_INVALID_EXTENSION),
            ("cv.html", 100, messages.RESUME_INVALID_EXTENSION),
            ("curriculo", 100, messages.RESUME_INVALID_EXTENSION),
            ("cv.pdf", 0, messages.RESUME_EMPTY),
            ("cv.pdf", 5 * MB + 1, messages.RESUME_TOO_LARGE),
        ):
            response = self.start(name, size)
            self.assertEqual(response.status_code, 422, name)
            self.assertEqual(response.json()["detail"], detail)
        self.assertEqual(self.storage.signed_uploads, [])
        self.assertEqual(self.start("cv.pdf", 5 * MB).status_code, 200)

    def test_file_larger_than_declared_limit_in_the_bucket_is_rejected(self) -> None:
        ticket = self.start("cv.pdf", 100).json()
        self.storage.put_from_browser(ticket, pdf_bytes() + b"0" * (5 * MB))
        response = self.call("POST", "/candidates/me/resume/confirm", json={"upload_id": ticket["upload_id"]})
        self.assertEqual((response.status_code, response.json()["detail"]), (422, messages.RESUME_TOO_LARGE))
        self.assertEqual(self.storage.objects, {})

    def test_photo_metadata_is_removed_and_photo_stays_upright(self) -> None:
        original = jpeg_with_gps()
        with Image.open(io.BytesIO(original)) as image:
            self.assertIn(0x8825, image.getexif())
        response = self.upload("foto do cv.jpeg", original)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["type"], response.json()["name"]), ("jpg", "foto do cv.jpg"))
        stored, content_type = self.storage.objects[self.candidate(self.ana.id).resume_file_key]
        self.assertEqual(content_type, "image/jpeg")
        with Image.open(io.BytesIO(stored)) as image:
            self.assertEqual(len(image.getexif()), 0)
            self.assertEqual(image.size, (20, 40))  # rotated as the camera meant
        self.assertNotIn(b"CameraMaker", stored)

        response = self.upload("cv.png", png_with_text())
        self.assertEqual(response.json()["type"], "png")
        stored, _ = self.storage.objects[self.candidate(self.ana.id).resume_file_key]
        self.assertNotIn(b"Ana Souza", stored)

    def test_hourly_limit_per_candidate(self) -> None:
        with mock.patch.object(settings, "RESUME_UPLOADS_PER_HOUR", 3):
            for _ in range(3):
                self.assertEqual(self.start("cv.pdf", 100).status_code, 200)
            blocked = self.start("cv.pdf", 100)
            self.assertEqual((blocked.status_code, blocked.json()["detail"]), (429, messages.RESUME_UPLOAD_LIMIT))
            # Another candidate is not affected.
            self.assertEqual(self.start("cv.pdf", 100, who="bia").status_code, 200)
            # Attempts older than one hour no longer count.
            with self.SessionLocal() as db:
                for upload in db.query(ResumeUpload).filter(ResumeUpload.candidate_id == self.ana.id):
                    upload.created_at = datetime.now(timezone.utc) - timedelta(hours=1, minutes=1)
                db.commit()
            self.assertEqual(self.start("cv.pdf", 100).status_code, 200)

    def test_confirm_only_own_pending_upload_within_the_window(self) -> None:
        ticket = self.start("cv.pdf", len(pdf_bytes())).json()
        self.storage.put_from_browser(ticket, pdf_bytes())
        other = self.call("POST", "/candidates/me/resume/confirm", who="bia", json={"upload_id": ticket["upload_id"]})
        self.assertEqual((other.status_code, other.json()["detail"]), (422, messages.RESUME_UPLOAD_EXPIRED))
        self.assertIsNone(self.candidate(self.bia.id).resume_file_key)

        with self.SessionLocal() as db:
            db.get(ResumeUpload, ticket["upload_id"]).created_at = datetime.now(timezone.utc) - timedelta(minutes=31)
            db.commit()
        late = self.call("POST", "/candidates/me/resume/confirm", json={"upload_id": ticket["upload_id"]})
        self.assertEqual(late.status_code, 422)

    def test_confirm_before_the_file_arrives_can_be_retried(self) -> None:
        ticket = self.start("cv.pdf", len(pdf_bytes())).json()
        early = self.call("POST", "/candidates/me/resume/confirm", json={"upload_id": ticket["upload_id"]})
        self.assertEqual((early.status_code, early.json()["detail"]), (422, messages.RESUME_NOT_RECEIVED))
        self.storage.put_from_browser(ticket, pdf_bytes())
        self.assertEqual(self.call("POST", "/candidates/me/resume/confirm", json={"upload_id": ticket["upload_id"]}).status_code, 200)
        # A confirmed upload cannot be confirmed again.
        self.assertEqual(self.call("POST", "/candidates/me/resume/confirm", json={"upload_id": ticket["upload_id"]}).status_code, 422)

    def test_link_is_short_lived_and_only_for_the_owner(self) -> None:
        self.upload("Currículo.pdf", pdf_bytes())
        response = self.call("GET", "/candidates/me/resume/link")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        self.assertEqual((body["expires_in"], body["file_name"]), (300, "Currículo.pdf"))
        self.assertIn(self.candidate(self.ana.id).resume_file_key, body["url"])
        # Bia has no file: her link request never reaches Ana's file.
        self.assertEqual(self.call("GET", "/candidates/me/resume/link", who="bia").status_code, 404)

    def test_remove_deletes_the_file_and_keeps_the_link(self) -> None:
        self.upload("cv.pdf", pdf_bytes())
        self.assertEqual(self.call("DELETE", "/candidates/me/resume").status_code, 204)
        self.assertEqual(self.stored_resumes(), [])
        candidate = self.candidate(self.ana.id)
        self.assertIsNone(candidate.resume_file_key)
        self.assertIsNone(candidate.resume_file_name)
        self.assertEqual(candidate.resume_url, "https://drive.google.com/cv-ana")
        self.assertIsNone(self.call("GET", "/candidates/me").json()["resume_file"])
        self.assertEqual(self.call("DELETE", "/candidates/me/resume").status_code, 404)

    def test_remove_keeps_the_record_when_the_bucket_fails(self) -> None:
        self.upload("cv.pdf", pdf_bytes())
        self.storage.fail = True
        response = self.call("DELETE", "/candidates/me/resume")
        self.assertEqual((response.status_code, response.json()["detail"]), (503, messages.RESUME_STORAGE_ERROR))
        self.assertIsNotNone(self.candidate(self.ana.id).resume_file_key)

    def test_only_candidates_use_these_routes(self) -> None:
        for who in ("admin", "rita"):
            self.assertEqual(self.start("cv.pdf", 100, who=who).status_code, 403)
            self.assertEqual(self.call("GET", "/candidates/me/resume/link", who=who).status_code, 403)
        self.assertEqual(self.client.post("/candidates/me/resume/upload", json={"file_name": "cv.pdf", "size": 1}).status_code, 401)

    def test_upload_is_off_without_bucket_settings(self) -> None:
        self.assertFalse(settings.resume_storage_enabled)  # tests run without STORAGE_* variables
        with mock.patch.object(resume_storage, "get_resume_storage", return_value=None), mock.patch.object(
            resume_storage, "upload_enabled", wraps=lambda: settings.resume_storage_enabled
        ):
            response = self.start("cv.pdf", 100)
            self.assertEqual((response.status_code, response.json()["detail"]), (503, messages.RESUME_UPLOAD_UNAVAILABLE))
            self.assertFalse(self.call("GET", "/candidates/me").json()["resume_upload_enabled"])


class ResumeErasureTestCase(ResumeTestBase):
    def erase(self, candidate: Candidate, name: str):
        return self.call("POST", f"/panel/candidates/{candidate.id}/erase", who="admin", json={"confirmation": name})

    def test_lgpd_erasure_deletes_every_file_and_upload_record(self) -> None:
        self.upload("cv.pdf", pdf_bytes())
        self.start("outro.pdf", 100)  # left pending
        self.storage.objects[f"pending/{self.ana.id}/sobra.pdf"] = (pdf_bytes(), "application/pdf")
        self.storage.objects[f"resumes/{self.ana.id}/antigo.pdf"] = (pdf_bytes(), "application/pdf")  # failed replacement
        self.upload("bia.pdf", pdf_bytes(), who="bia")

        response = self.erase(self.ana, "Ana Souza")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["files_deleted"], 3)
        self.assertFalse([key for key in self.storage.objects if f"/{self.ana.id}/" in key])
        # Other candidates' files stay.
        self.assertEqual(len([key for key in self.storage.objects if key.startswith(f"resumes/{self.bia.id}/")]), 1)
        candidate = self.candidate(self.ana.id)
        for column in ("resume_file_key", "resume_file_name", "resume_file_type", "resume_file_size", "resume_file_uploaded_at", "resume_url"):
            self.assertIsNone(getattr(candidate, column), column)
        with self.SessionLocal() as db:
            self.assertEqual(db.query(ResumeUpload).filter(ResumeUpload.candidate_id == self.ana.id).count(), 0)
            self.assertEqual(db.query(DataDeletionLog).one().files_deleted, 3)

    def test_erasure_stops_without_changes_when_the_bucket_fails(self) -> None:
        self.upload("cv.pdf", pdf_bytes())
        self.storage.fail = True
        response = self.erase(self.ana, "Ana Souza")
        self.assertEqual((response.status_code, response.json()["detail"]), (503, messages.ERASURE_FILES_FAILED))
        candidate = self.candidate(self.ana.id)
        self.assertEqual(candidate.full_name, "Ana Souza")
        self.assertIsNone(candidate.anonymized_at)
        self.assertIsNotNone(candidate.resume_file_key)
        with self.SessionLocal() as db:
            self.assertEqual(db.query(DataDeletionLog).count(), 0)

    def test_erasure_without_bucket_refuses_only_when_there_is_a_file(self) -> None:
        with mock.patch.object(resume_storage, "get_resume_storage", return_value=None):
            self.assertEqual(self.erase(self.bia, "Bia Souza").status_code, 200)
            with self.SessionLocal() as db:
                db.get(Candidate, self.ana.id).resume_file_key = f"resumes/{self.ana.id}/x.pdf"
                db.get(Candidate, self.ana.id).resume_file_type = "pdf"
                db.commit()
            self.assertEqual(self.erase(self.ana, "Ana Souza").status_code, 503)


APPLICANT = {"full_name": "Júlia Lima", "email": "julia@example.com", "phone": "41988887777", "city": "Curitiba", "privacy_accepted": True}


class PublicFormResumeTestCase(ResumeTestBase):
    def apply(self, slug: str = "atendente", **changes) -> dict:
        response = self.client.post(f"/jobs/{slug}/applications", json={**APPLICANT, **changes})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def public_upload(self, token: str, file_name: str, data: bytes):
        ticket = self.client.post(f"/public/applications/{token}/resume/upload", json={"file_name": file_name, "size": len(data)})
        if ticket.status_code != 200:
            return ticket
        self.storage.put_from_browser(ticket.json(), data)
        return self.client.post(f"/public/applications/{token}/resume/confirm", json={"upload_id": ticket.json()["upload_id"]})

    def julia(self) -> Candidate:
        with self.SessionLocal() as db:
            return db.query(Candidate).filter(Candidate.email == "julia@example.com").one()

    def test_public_form_attaches_one_file_to_its_candidate(self) -> None:
        answer = self.apply()
        self.assertEqual((answer["resume_upload_available"], answer["resume_already_on_file"]), (True, False))
        response = self.public_upload(answer["public_screening_token"], "cv.docx", docx_bytes())
        self.assertEqual(response.status_code, 200, response.text)
        julia = self.julia()
        self.assertEqual(julia.resume_file_type, "docx")
        self.assertTrue(julia.resume_file_key.startswith(f"resumes/{julia.id}/"))
        # No second file through the public form: the one on file stays (it never overwrites data).
        again = self.public_upload(answer["public_screening_token"], "outro.pdf", pdf_bytes())
        self.assertEqual((again.status_code, again.json()["detail"]), (409, messages.RESUME_PUBLIC_ALREADY_ON_FILE))
        self.assertEqual(self.julia().resume_file_key, julia.resume_file_key)
        # A new application by the same person says the file on record counts.
        other = self.apply("caixa")
        self.assertEqual((other["resume_upload_available"], other["resume_already_on_file"]), (False, True))

    def test_public_upload_checks_the_file_like_the_profile(self) -> None:
        token = self.apply()["public_screening_token"]
        fake = self.public_upload(token, "cv.pdf", b"<html>nada</html>")
        self.assertEqual((fake.status_code, fake.json()["detail"]), (422, messages.RESUME_INVALID_FILE))
        big = self.client.post(f"/public/applications/{token}/resume/upload", json={"file_name": "cv.pdf", "size": 5 * MB + 1})
        self.assertEqual(big.status_code, 422)
        self.assertIsNone(self.julia().resume_file_key)

    def test_token_window_and_unknown_token(self) -> None:
        token = self.apply()["public_screening_token"]
        self.assertEqual(self.public_upload("token-que-nao-existe-" + "x" * 30, "cv.pdf", pdf_bytes()).status_code, 404)
        with self.SessionLocal() as db:
            db.query(Application).one().created_at = datetime.now(timezone.utc) - timedelta(hours=1, minutes=1)
            db.commit()
        late = self.public_upload(token, "cv.pdf", pdf_bytes())
        self.assertEqual((late.status_code, late.json()["detail"]), (422, messages.RESUME_PUBLIC_WINDOW_CLOSED))

    def test_public_token_never_reaches_an_account_holder(self) -> None:
        token = self.apply()["public_screening_token"]
        with self.SessionLocal() as db:
            db.delete(db.get(Candidate, self.bia.id))
            db.flush()
            db.query(Candidate).filter(Candidate.email == "julia@example.com").one().user_id = self.users["bia"].id
            db.commit()
        response = self.public_upload(token, "cv.pdf", pdf_bytes())
        self.assertEqual((response.status_code, response.json()["detail"]), (403, messages.RESUME_PUBLIC_USE_PROFILE))

    def test_public_form_without_bucket_offers_no_upload(self) -> None:
        with mock.patch.object(resume_storage, "upload_enabled", return_value=False):
            answer = self.apply()
        self.assertEqual((answer["resume_upload_available"], answer["resume_already_on_file"]), (False, False))


class PanelResumeTestCase(ResumeTestBase):
    """ "Ver currículo": admin, the recruiter responsible for a job the person applied to, nobody else."""

    def setUp(self) -> None:
        super().setUp()
        self.upload("Currículo Ana.pdf", pdf_bytes())
        with self.SessionLocal() as db:
            atendente = db.query(Job).filter(Job.slug == "atendente").one()
            caixa = db.query(Job).filter(Job.slug == "caixa").one()
            atendente.recruiter_id = self.users["rita"].id
            caixa.recruiter_id = self.users["lia"].id
            self.ana_atendente = Application(candidate_id=self.ana.id, job_id=atendente.id)
            self.bia_caixa = Application(candidate_id=self.bia.id, job_id=caixa.id)
            db.add_all([self.ana_atendente, self.bia_caixa])
            db.commit()

    def test_admin_and_responsible_recruiter_open_it_from_both_pages(self) -> None:
        for who in ("admin", "rita"):
            for path in (f"/panel/candidates/{self.ana.id}/resume/link", f"/panel/applications/{self.ana_atendente.id}/resume/link"):
                response = self.call("GET", path, who=who)
                self.assertEqual(response.status_code, 200, (who, path))
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertEqual((response.json()["file_name"], response.json()["expires_in"]), ("Currículo Ana.pdf", 300))
        # The pages say there is a file (never the key).
        detail = self.call("GET", f"/panel/candidates/{self.ana.id}", who="rita").json()
        self.assertEqual(detail["resume_file"]["name"], "Currículo Ana.pdf")
        application = self.call("GET", f"/recruiter/applications/{self.ana_atendente.id}", who="rita").json()
        self.assertEqual(application["candidate"]["resume_file"]["type"], "pdf")
        self.assertNotIn("resumes/", str(detail) + str(application))

    def test_other_recruiters_and_candidates_cannot(self) -> None:
        self.assertEqual(self.call("GET", f"/panel/candidates/{self.ana.id}/resume/link", who="lia").status_code, 404)
        self.assertEqual(self.call("GET", f"/panel/applications/{self.ana_atendente.id}/resume/link", who="lia").status_code, 404)
        for who in ("ana", "bia"):
            self.assertEqual(self.call("GET", f"/panel/candidates/{self.ana.id}/resume/link", who=who).status_code, 403)
        self.assertEqual(self.client.get(f"/panel/candidates/{self.ana.id}/resume/link").status_code, 401)

    def test_hidden_application_takes_the_candidate_out_of_the_recruiters_reach(self) -> None:
        with self.SessionLocal() as db:
            db.get(Application, self.ana_atendente.id).is_hidden = True
            db.commit()
        self.assertEqual(self.call("GET", f"/panel/candidates/{self.ana.id}/resume/link", who="rita").status_code, 404)
        self.assertEqual(self.call("GET", f"/panel/candidates/{self.ana.id}/resume/link", who="admin").status_code, 200)

    def test_no_file_or_erased_answers_404(self) -> None:
        response = self.call("GET", f"/panel/applications/{self.bia_caixa.id}/resume/link", who="admin")
        self.assertEqual((response.status_code, response.json()["detail"]), (404, messages.RESUME_FILE_MISSING))
        self.assertIsNone(self.call("GET", f"/panel/candidates/{self.bia.id}", who="admin").json()["resume_file"])
        self.assertEqual(self.call("POST", f"/panel/candidates/{self.ana.id}/erase", who="admin", json={"confirmation": "Ana Souza"}).status_code, 200)
        self.assertEqual(self.call("GET", f"/panel/applications/{self.ana_atendente.id}/resume/link", who="admin").status_code, 404)


class StaffResumeTestCase(PanelResumeTestCase):
    """The AK team attaches, replaces and removes the file from the panel; the file records who did it."""

    def staff_upload(self, base: str, file_name: str, data: bytes, who: str = "rita"):
        ticket = self.call("POST", f"{base}/resume/upload", who=who, json={"file_name": file_name, "size": len(data)})
        if ticket.status_code != 200:
            return ticket
        self.storage.put_from_browser(ticket.json(), data)
        return self.call("POST", f"{base}/resume/confirm", who=who, json={"upload_id": ticket.json()["upload_id"]})

    def test_responsible_recruiter_replaces_from_both_pages_and_it_records_who(self) -> None:
        candidate_page = f"/panel/candidates/{self.ana.id}"
        application_page = f"/panel/applications/{self.ana_atendente.id}"
        replaced = self.staff_upload(application_page, "Foto CV.jpg", jpeg_with_gps())
        self.assertEqual(replaced.status_code, 200, replaced.text)
        self.assertEqual(
            (replaced.json()["type"], replaced.json()["uploaded_by_team"], replaced.json()["uploaded_by_name"]),
            ("jpg", True, "Rita Souza"),
        )
        candidate = self.candidate(self.ana.id)
        self.assertEqual(candidate.resume_uploaded_by_user_id, self.users["rita"].id)
        # Same checks as the candidate's own upload: EXIF removed, previous file and pending copy deleted.
        stored = self.storage.objects[candidate.resume_file_key][0]
        with Image.open(io.BytesIO(stored)) as image:
            self.assertEqual(len(image.getexif()), 0)
        self.assertNotIn(b"CameraMaker", stored)
        self.assertEqual(self.stored_resumes(), [candidate.resume_file_key])
        self.assertFalse([key for key in self.storage.objects if key.startswith("pending/")])
        # The panel shows who; the candidate only sees that the AK team attached it.
        detail = self.call("GET", candidate_page, who="admin").json()["resume_file"]
        self.assertEqual((detail["uploaded_by_team"], detail["uploaded_by_name"]), (True, "Rita Souza"))
        application = self.call("GET", f"/recruiter/applications/{self.ana_atendente.id}", who="admin").json()
        self.assertEqual(application["candidate"]["resume_file"]["uploaded_by_name"], "Rita Souza")
        own = self.call("GET", "/candidates/me", who="ana").json()["resume_file"]
        self.assertEqual((own["uploaded_by_team"], own["uploaded_by_name"]), (True, None))
        # The admin replaces from the candidate page; the candidate's own upload clears the "by the team" mark.
        self.assertEqual(self.staff_upload(candidate_page, "cv.docx", docx_bytes(), who="admin").json()["uploaded_by_name"], "Admin Souza")
        self.assertEqual(self.candidate(self.ana.id).resume_uploaded_by_user_id, self.users["admin"].id)
        self.assertFalse(self.upload("meu.pdf", pdf_bytes()).json()["uploaded_by_team"])
        self.assertIsNone(self.candidate(self.ana.id).resume_uploaded_by_user_id)
        with self.SessionLocal() as db:
            started_by = [row.uploaded_by_user_id for row in db.query(ResumeUpload).order_by(ResumeUpload.id)]
        self.assertEqual(started_by, [None, self.users["rita"].id, self.users["admin"].id, None])

    def test_team_upload_checks_the_file_like_the_candidates(self) -> None:
        base = f"/panel/candidates/{self.ana.id}"
        too_big = self.call("POST", f"{base}/resume/upload", who="rita", json={"file_name": "cv.pdf", "size": 5 * MB + 1})
        self.assertEqual((too_big.status_code, too_big.json()["detail"]), (422, messages.RESUME_TOO_LARGE))
        wrong = self.call("POST", f"{base}/resume/upload", who="rita", json={"file_name": "cv.exe", "size": 10})
        self.assertEqual((wrong.status_code, wrong.json()["detail"]), (422, messages.RESUME_INVALID_EXTENSION))
        fake = self.staff_upload(base, "cv.pdf", b"MZ not a pdf at all")
        self.assertEqual((fake.status_code, fake.json()["detail"]), (422, messages.RESUME_INVALID_FILE))
        # The candidate's file is untouched by a rejected upload.
        self.assertEqual(self.candidate(self.ana.id).resume_file_type, "pdf")
        self.assertIsNone(self.candidate(self.ana.id).resume_uploaded_by_user_id)

    def test_same_access_rule_as_viewing(self) -> None:
        for base in (f"/panel/candidates/{self.ana.id}", f"/panel/applications/{self.ana_atendente.id}"):
            self.assertEqual(self.call("POST", f"{base}/resume/upload", who="lia", json={"file_name": "cv.pdf", "size": 10}).status_code, 404)
            self.assertEqual(self.call("DELETE", f"{base}/resume", who="lia").status_code, 404)
            for who in ("ana", "bia"):
                self.assertEqual(self.call("POST", f"{base}/resume/upload", who=who, json={"file_name": "cv.pdf", "size": 10}).status_code, 403)
                self.assertEqual(self.call("DELETE", f"{base}/resume", who=who).status_code, 403)
        self.assertEqual(self.candidate(self.ana.id).resume_file_type, "pdf")

    def test_only_who_started_it_confirms_it(self) -> None:
        base = f"/panel/candidates/{self.ana.id}"
        data = pdf_bytes()
        ticket = self.call("POST", f"{base}/resume/upload", who="rita", json={"file_name": "cv.pdf", "size": len(data)}).json()
        self.storage.put_from_browser(ticket, data)
        for who, path in (("admin", f"{base}/resume/confirm"), ("ana", "/candidates/me/resume/confirm")):
            response = self.call("POST", path, who=who, json={"upload_id": ticket["upload_id"]})
            self.assertEqual((response.status_code, response.json()["detail"]), (422, messages.RESUME_UPLOAD_EXPIRED), who)
        self.assertEqual(self.call("POST", f"{base}/resume/confirm", who="rita", json={"upload_id": ticket["upload_id"]}).status_code, 200)

    def test_remove_from_the_panel_keeps_the_link(self) -> None:
        key = self.candidate(self.ana.id).resume_file_key
        response = self.call("DELETE", f"/panel/applications/{self.ana_atendente.id}/resume", who="rita")
        self.assertEqual(response.status_code, 204)
        candidate = self.candidate(self.ana.id)
        self.assertIsNone(candidate.resume_file_key)
        self.assertNotIn(key, self.storage.objects)
        self.assertEqual(candidate.resume_url, "https://drive.google.com/cv-ana")
        self.assertEqual(self.call("DELETE", f"/panel/candidates/{self.ana.id}/resume", who="admin").status_code, 404)

    def test_team_hourly_limit_is_per_team_member(self) -> None:
        base = f"/panel/candidates/{self.ana.id}"
        with mock.patch.object(settings, "STAFF_RESUME_UPLOADS_PER_HOUR", 2):
            for _ in range(2):
                self.assertEqual(self.call("POST", f"{base}/resume/upload", who="rita", json={"file_name": "cv.pdf", "size": 10}).status_code, 200)
            blocked = self.call("POST", f"{base}/resume/upload", who="rita", json={"file_name": "cv.pdf", "size": 10})
            self.assertEqual((blocked.status_code, blocked.json()["detail"]), (429, messages.RESUME_STAFF_UPLOAD_LIMIT))
            self.assertEqual(self.call("POST", f"{base}/resume/upload", who="admin", json={"file_name": "cv.pdf", "size": 10}).status_code, 200)
        # The team's attempts do not use up the candidate's own limit.
        with mock.patch.object(settings, "RESUME_UPLOADS_PER_HOUR", 2):
            self.assertEqual(self.start("cv.pdf", 10).status_code, 200)

    def test_inline_link_only_in_the_panel_and_only_for_pdf_and_photos(self) -> None:
        for path in (f"/panel/candidates/{self.ana.id}/resume/link", f"/panel/applications/{self.ana_atendente.id}/resume/link"):
            inline = self.call("GET", f"{path}?view=inline", who="rita").json()
            self.assertTrue(inline["inline"])
            self.assertIn("?inline=", inline["url"])
            self.assertIn("type=application/pdf", inline["url"])
            download = self.call("GET", path, who="rita").json()
            self.assertEqual((download["inline"], "?download=" in download["url"]), (False, True))
            self.assertEqual(self.call("GET", f"{path}?view=outro", who="rita").status_code, 422)
        # The candidate's own link always downloads.
        own = self.call("GET", "/candidates/me/resume/link", who="ana").json()
        self.assertEqual((own["inline"], "?download=" in own["url"]), (False, True))
        # DOC/DOCX are never shown in the page.
        self.upload("cv.docx", docx_bytes())
        docx = self.call("GET", f"/panel/candidates/{self.ana.id}/resume/link?view=inline", who="rita").json()
        self.assertEqual((docx["inline"], "?download=" in docx["url"]), (False, True))


class FileRulesTestCase(unittest.TestCase):
    def test_extensions(self) -> None:
        self.assertEqual(resume_files.kind_for_file_name("CV.JPEG").type, "jpg")
        self.assertEqual(resume_files.kind_for_file_name("a.b.docx").type, "docx")
        for name in ("cv", "cv.", "cv.svg", "cv.pdf.exe", "cv.rtf", "cv.odt", "cv.gif"):
            self.assertIsNone(resume_files.kind_for_file_name(name), name)

    def test_safe_file_name(self) -> None:
        pdf = resume_files.KINDS["pdf"]
        self.assertEqual(resume_files.safe_file_name("C:\\Users\\ana\\Meu CV.pdf", pdf), "Meu CV.pdf")
        self.assertEqual(resume_files.safe_file_name("../../etc/passwd", pdf), "passwd.pdf")
        self.assertEqual(resume_files.safe_file_name("cv\u0000\u202e.pdf", pdf), "cv.pdf")
        self.assertEqual(resume_files.safe_file_name("   .pdf", pdf), "curriculo.pdf")
        self.assertEqual(len(resume_files.safe_file_name("a" * 300 + ".pdf", pdf)), 124)

    def test_decompression_bomb_is_refused(self) -> None:
        output = io.BytesIO()
        Image.new("1", (8000, 8000)).save(output, format="PNG")  # 64 million pixels, tiny file
        with self.assertRaises(resume_files.InvalidResumeFile):
            resume_files.strip_image_metadata(output.getvalue(), resume_files.KINDS["png"])


class S3StorageTestCase(unittest.TestCase):
    """Real boto3 signing (no network): what the links allow."""

    def setUp(self) -> None:
        self.storage = S3ResumeStorage("https://conta.r2.cloudflarestorage.com", "aktalent-curriculos", "auto", "chave", "segredo")

    def test_upload_link_signs_type_and_exact_size(self) -> None:
        signed = self.storage.signed_upload("pending/1/abc.pdf", "application/pdf", 1234, 300)
        query = parse_qs(urlparse(signed.url).query)
        self.assertEqual(query["X-Amz-SignedHeaders"], ["content-length;content-type;host"])
        self.assertEqual(query["X-Amz-Expires"], ["300"])
        self.assertTrue(urlparse(signed.url).path.endswith("/aktalent-curriculos/pending/1/abc.pdf"))
        self.assertEqual(signed.headers, {"Content-Type": "application/pdf"})

    def test_download_link_forces_download_and_expires(self) -> None:
        url = self.storage.signed_download("resumes/1/abc.pdf", "Currículo Ana.pdf", "application/pdf", 300)
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query["X-Amz-Expires"], ["300"])
        disposition = query["response-content-disposition"][0]
        self.assertTrue(disposition.startswith('attachment; filename="Curriculo Ana.pdf"'), disposition)
        self.assertIn("filename*=UTF-8''Curr%C3%ADculo%20Ana.pdf", disposition)
        self.assertEqual(query["response-content-type"], ["application/pdf"])

    def test_inline_link_shows_the_file_with_its_type(self) -> None:
        url = self.storage.signed_download("resumes/1/abc.pdf", "Currículo Ana.pdf", "application/pdf", 300, inline=True)
        query = parse_qs(urlparse(url).query)
        self.assertTrue(query["response-content-disposition"][0].startswith('inline; filename="Curriculo Ana.pdf"'))
        self.assertEqual(query["response-content-type"], ["application/pdf"])

    def test_storage_is_off_without_all_settings(self) -> None:
        with mock.patch.multiple(settings, STORAGE_ENDPOINT_URL="https://x.r2.cloudflarestorage.com", STORAGE_BUCKET="b", STORAGE_ACCESS_KEY_ID="k", STORAGE_SECRET_ACCESS_KEY=""):
            self.assertIsNone(resume_storage.get_resume_storage())
        with mock.patch.multiple(settings, STORAGE_ENDPOINT_URL="https://x.r2.cloudflarestorage.com", STORAGE_BUCKET="b", STORAGE_ACCESS_KEY_ID="k", STORAGE_SECRET_ACCESS_KEY="s"):
            self.assertIsInstance(resume_storage.get_resume_storage(), S3ResumeStorage)


if __name__ == "__main__":
    unittest.main()

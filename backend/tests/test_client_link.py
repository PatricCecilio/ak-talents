import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import panel, public, recruiter
from app.core.config import settings
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.client_link import ClientLinkEvent, ClientShareLink, PanelNotification
from app.models.company import Company
from app.models.job import Job
from app.models.pipeline import ApplicationAISummary, ApplicationOpinion, ApplicationStageHistory
from app.models.user import User
from app.models.resume_upload import ResumeUpload
from app.services import resume_storage
from app.services.resume_storage import SignedUpload


class FakeStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def signed_upload(self, key, content_type, size, expires_in):
        return SignedUpload(url=f"https://bucket.example/{key}", headers={})

    def signed_download(self, key, file_name, content_type, expires_in, inline=False):
        return f"https://bucket.example/{key}?inline={inline}"

    def read(self, key, max_bytes):
        return self.files.get(key)

    def write(self, key, data, content_type):
        self.files[key] = data

    def delete(self, key):
        self.deleted.append(key)
        self.files.pop(key, None)


class ClientLinkTestCase(unittest.TestCase):
    def setUp(self) -> None:
        limiter.reset()
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        with self.SessionLocal() as db:
            self.users = {
                name: User(name=f"Pessoa {name}", email=f"{name}@example.com", hashed_password="x", role=role, is_active=True)
                for name, role in (("admin", "admin"), ("rita", "recruiter"), ("caio", "recruiter"))
            }
            db.add_all(self.users.values())
            db.flush()
            company = Company(company_name="Padaria Pão Dourado", status="approved")
            db.add(company)
            db.flush()
            self.job = Job(company_id=company.id, recruiter_id=self.users["rita"].id, title="Atendente", slug="atendente", description="x", status="approved", is_active=True)
            self.other_job = Job(company_id=company.id, recruiter_id=self.users["caio"].id, title="Caixa", slug="caixa", description="x", status="approved", is_active=True)
            db.add_all([self.job, self.other_job])
            db.flush()
            self.apps = {}
            for name, job, stage, hidden in (
                ("Carla Mendes", self.job, "finalist", False),
                ("Diego Rocha", self.job, "finalist", False),
                ("Eva Lima", self.job, "screening", False),
                ("Hugo Teste", self.job, "finalist", True),
                ("Iara Souza", self.other_job, "finalist", False),
            ):
                first = name.split()[0].lower()
                candidate = Candidate(
                    full_name=name, email=f"{first}@example.com", phone="19988887777", city="Campinas", neighborhood="Cambuí",
                    resume_file_key=f"resumes/{first}/cv.pdf", resume_file_name=f"cv-{first}.pdf", resume_file_type="pdf", resume_file_size=1000,
                )
                db.add(candidate)
                db.flush()
                application = Application(candidate_id=candidate.id, job_id=job.id, stage=stage, is_hidden=hidden)
                db.add(application)
                db.flush()
                self.apps[first] = application.id
            carla = self.apps["carla"]
            db.add(ApplicationOpinion(application_id=carla, version=1, strengths="Comunicação clara.", concerns="Mora longe.", recommendation="recommend_with_reservations", availability="15 dias", salary_expectation="R$ 2.300", comment="Boa entrevista."))
            db.add(ApplicationAISummary(application_id=carla, version=1, body="Rascunho antigo.", status="approved", origin="ai"))
            db.add(ApplicationAISummary(application_id=carla, version=2, body="Rascunho novo, ainda não aprovado.", status="draft", origin="ai"))
            db.commit()

        self.storage = FakeStorage()
        storage = mock.patch.object(resume_storage, "get_resume_storage", return_value=self.storage)
        storage.start()
        self.addCleanup(storage.stop)

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        app = FastAPI()
        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
        app.include_router(recruiter.router, prefix="/recruiter")
        app.include_router(public.router, prefix="/public")
        app.include_router(panel.router, prefix="/panel")
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        limiter.reset()

    def staff(self, method: str, path: str, who: str = "rita", **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(self.users[who].id)}"}
        return self.client.request(method, path, headers=headers, **kwargs)

    def create_link(self, who: str = "rita", **body) -> str:
        response = self.staff("POST", f"/recruiter/jobs/{self.job.id}/client-link", who=who, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["url"].rsplit("/", 1)[1]

    def view(self, token: str, agent: str = "Mozilla/5.0 (iPhone)"):
        return self.client.get(f"/public/presentations/{token}", headers={"User-Agent": agent})

    def shown(self, token: str, name: str) -> dict:
        return next(item for item in self.view(token).json()["candidates"] if item["name"] == name)

    def decide(self, token: str, application_id: int, **body):
        return self.client.post(f"/public/presentations/{token}/applications/{application_id}/decision", json=body)

    # --- creating, replacing and turning off -------------------------------------------------------------------------

    def test_link_has_a_long_token_stored_only_as_a_hash_with_15_days_by_default(self) -> None:
        response = self.staff("POST", f"/recruiter/jobs/{self.job.id}/client-link", json={})
        body = response.json()
        self.assertTrue(body["url"].startswith(f"{settings.FRONTEND_URL.rstrip('/')}/apresentacao/"))
        token = body["url"].rsplit("/", 1)[1]
        self.assertGreaterEqual(len(token), 43)
        with self.SessionLocal() as db:
            link = db.query(ClientShareLink).one()
            self.assertEqual(link.token_hash, hashlib.sha256(token.encode()).hexdigest())
            self.assertNotIn(token, json.dumps([link.token_hash]))
            days = (link.expires_at - link.created_at).total_seconds() / 86400
            self.assertAlmostEqual(days, 15, delta=0.01)
        state = body["state"]
        self.assertEqual(state["active"]["created_by_name"], "Pessoa rita")
        # The panel never gets the token again.
        self.assertNotIn(token, self.staff("GET", f"/recruiter/jobs/{self.job.id}/client-link").text)
        # Who reaches the job: the responsible recruiter and the admin; another recruiter gets 404.
        self.assertEqual(self.staff("GET", f"/recruiter/jobs/{self.job.id}/client-link", who="caio").status_code, 404)
        self.assertEqual(self.staff("POST", f"/recruiter/jobs/{self.job.id}/client-link", who="admin", json={"days": 3}).status_code, 200)

    def test_a_job_without_finalists_has_no_link(self) -> None:
        with self.SessionLocal() as db:
            db.query(Application).filter(Application.job_id == self.job.id).update({Application.stage: "screening"})
            db.commit()
        response = self.staff("POST", f"/recruiter/jobs/{self.job.id}/client-link", json={})
        self.assertEqual(response.status_code, 409)

    def test_new_link_turns_off_the_old_one_and_links_can_be_turned_off_or_expire(self) -> None:
        old = self.create_link()
        new = self.create_link(days=30)
        gone = self.view(old)
        self.assertEqual(gone.status_code, 410)
        self.assertIn("desativado", gone.json()["detail"])
        self.assertEqual(self.view(new).status_code, 200)

        self.assertIsNone(self.staff("DELETE", f"/recruiter/jobs/{self.job.id}/client-link").json()["active"])
        self.assertEqual(self.view(new).status_code, 410)

        expiring = self.create_link()
        with self.SessionLocal() as db:
            link = db.query(ClientShareLink).filter(ClientShareLink.revoked_at.is_(None)).one()
            link.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        expired = self.view(expiring)
        self.assertEqual(expired.status_code, 410)
        self.assertIn("expirou", expired.json()["detail"])

    # --- what the client sees ----------------------------------------------------------------------------------------

    def test_client_sees_name_approved_summary_and_opinion_never_contacts(self) -> None:
        token = self.create_link()
        response = self.view(token)
        self.assertEqual(response.status_code, 200)
        for header, value in (("cache-control", "no-store"), ("x-robots-tag", "noindex, nofollow"), ("referrer-policy", "no-referrer")):
            self.assertEqual(response.headers[header], value)
        body = response.json()
        self.assertEqual((body["job_title"], body["company_name"]), ("Atendente", "Padaria Pão Dourado"))
        # Finalists of this job only: not the one in screening, not the hidden one, not other jobs.
        self.assertEqual([item["name"] for item in body["candidates"]], ["Carla Mendes", "Diego Rocha"])
        carla = body["candidates"][0]
        self.assertEqual(carla["summary"], "Rascunho antigo.")  # the approved version, not the newer draft
        self.assertEqual(carla["opinion"]["recommendation_label"], "Recomendo com ressalvas")
        self.assertEqual(carla["opinion"]["salary_expectation"], "R$ 2.300")
        self.assertEqual((carla["status"], carla["resume"]), ("pending", None))
        diego = body["candidates"][1]
        self.assertEqual((diego["summary"], diego["opinion"]), (None, None))
        for gone in ("19988887777", "@example.com", "Campinas", "Cambuí", "resumes/"):
            self.assertNotIn(gone, response.text, gone)
        self.assertIn("Outro motivo", body["reject_reasons"])

    def test_views_are_counted_and_logged_previews_by_robots_are_not_counted(self) -> None:
        token = self.create_link()
        self.view(token)
        self.view(token, agent="WhatsApp/2.23.20.0")
        self.view(token)
        state = self.staff("GET", f"/recruiter/jobs/{self.job.id}/client-link").json()
        self.assertEqual(state["active"]["view_count"], 2)
        self.assertIsNotNone(state["active"]["last_viewed_at"])
        self.assertEqual([(event["kind"], event["is_bot"]) for event in state["events"]], [("view", False), ("view", True), ("view", False)])
        with self.SessionLocal() as db:
            hashes = {event.ip_hash for event in db.query(ClientLinkEvent).all()}
        self.assertEqual(len(hashes), 1)
        self.assertNotIn("testclient", next(iter(hashes)))

    def test_too_many_invalid_attempts_are_refused(self) -> None:
        good = self.create_link()
        with mock.patch.object(settings, "CLIENT_LINK_FAILED_PER_HOUR", 3):
            for token in ("x" * 43, "curto", "y" * 43):
                self.assertEqual(self.view(token).status_code, 404)
            blocked = self.view(good)
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("Muitas tentativas", blocked.json()["detail"])
        with self.SessionLocal() as db:
            self.assertEqual(db.query(ClientLinkEvent).filter(ClientLinkEvent.kind == "invalid").count(), 3)

    # --- résumé chosen by the team -----------------------------------------------------------------------------------

    def test_resume_only_after_the_team_checked_it_and_only_that_exact_file(self) -> None:
        token = self.create_link()
        carla = self.apps["carla"]
        url = f"/public/presentations/{token}/applications/{carla}/resume/link"
        self.assertEqual(self.client.get(url).status_code, 404)

        state = self.staff("POST", f"/recruiter/applications/{carla}/client-resume/original").json()
        self.assertEqual((state["current"]["mode"], state["current"]["valid"], state["current"]["set_by_name"]), ("original", True, "Pessoa rita"))
        self.assertEqual(self.view(token).json()["candidates"][0]["resume"], {"type": "pdf", "name": "cv-carla.pdf"})
        link = self.client.get(url)
        self.assertEqual(link.status_code, 200)
        self.assertEqual(link.json()["inline"], True)
        self.assertIn("resumes/carla/cv.pdf", link.json()["url"])

        # The candidate sends another file: the check no longer holds.
        with self.SessionLocal() as db:
            db.get(Application, carla).candidate.resume_file_key = "resumes/carla/novo.pdf"
            db.commit()
        self.assertIsNone(self.view(token).json()["candidates"][0]["resume"])
        self.assertEqual(self.client.get(url).status_code, 404)
        detail = self.staff("GET", f"/recruiter/applications/{carla}").json()
        self.assertFalse(detail["client_resume"]["current"]["valid"])
        finalists = self.staff("GET", f"/recruiter/jobs/{self.job.id}/client-link").json()["finalists"]
        self.assertEqual(finalists[0]["resume"], "outdated")

        self.assertIsNone(self.staff("DELETE", f"/recruiter/applications/{carla}/client-resume").json()["current"])
        # Another job's application through this link: not found.
        self.assertEqual(self.client.get(f"/public/presentations/{token}/applications/{self.apps['iara']}/resume/link").status_code, 404)

    def test_team_attaches_a_version_without_contacts_only_for_the_client(self) -> None:
        token = self.create_link()
        diego = self.apps["diego"]
        ticket = self.staff("POST", f"/recruiter/applications/{diego}/client-resume/upload", json={"file_name": "cv sem contatos.pdf", "size": 30})
        self.assertEqual(ticket.status_code, 200, ticket.text)
        upload_id = ticket.json()["upload_id"]
        with self.SessionLocal() as db:
            upload = db.get(ResumeUpload, upload_id)
            self.assertEqual(upload.application_id, diego)
            self.storage.files[upload.storage_key] = b"%PDF-1.4 versao sem contatos"
        # The candidate's own upload flow cannot take this attempt.
        candidate_id = self.staff("GET", f"/recruiter/applications/{diego}").json()
        self.assertIn("client_resume", candidate_id)
        state = self.staff("POST", f"/recruiter/applications/{diego}/client-resume/confirm", json={"upload_id": upload_id}).json()
        self.assertEqual((state["current"]["mode"], state["current"]["type"], state["current"]["valid"]), ("redacted", "pdf", True))
        with self.SessionLocal() as db:
            application = db.get(Application, diego)
            self.assertTrue(application.client_resume_key.startswith(f"resumes/{application.candidate_id}/client-"))
            # The candidate's file is untouched.
            self.assertEqual(application.candidate.resume_file_key, "resumes/diego/cv.pdf")
            client_key = application.client_resume_key
        self.assertEqual(self.shown(token, "Diego Rocha")["resume"]["type"], "pdf")
        link = self.client.get(f"/public/presentations/{token}/applications/{diego}/resume/link").json()
        self.assertIn(client_key, link["url"])
        # Switching to the original deletes the attached version.
        self.staff("POST", f"/recruiter/applications/{diego}/client-resume/original")
        self.assertIn(client_key, self.storage.deleted)

    def test_automatic_check_blocks_the_original_when_it_has_contacts(self) -> None:
        from tests.test_ai_summary import RESUME, make_docx

        carla, diego = self.apps["carla"], self.apps["diego"]
        with self.SessionLocal() as db:
            for application_id, key, kind in ((carla, "resumes/carla/cv.docx", "docx"), (diego, "resumes/diego/cv.jpg", "jpg")):
                candidate = db.get(Application, application_id).candidate
                candidate.resume_file_key, candidate.resume_file_type = key, kind
            db.commit()
        self.storage.files["resumes/carla/cv.docx"] = make_docx(RESUME)

        check = self.staff("GET", f"/recruiter/applications/{carla}/client-resume/check").json()
        self.assertEqual((check["status"], check["found"]), ("contacts", ["telefone", "e-mail", "CPF", "endereço"]))
        self.assertEqual(check["message"], "Encontramos possíveis contatos neste arquivo: telefone, e-mail, CPF, endereço. Anexe uma versão sem contatos.")
        refused = self.staff("POST", f"/recruiter/applications/{carla}/client-resume/original")
        self.assertEqual(refused.status_code, 409)
        self.assertIn("Anexe uma versão sem contatos", refused.json()["detail"])
        with self.SessionLocal() as db:
            self.assertIsNone(db.get(Application, carla).client_resume_mode)

        # The same file without the contact lines passes the check (a person still confirms).
        clean = chr(10).join(line for line in RESUME.splitlines() if not any(word in line for word in ("98888", "Rua", "CPF", "3333")))
        self.storage.files["resumes/carla/cv.docx"] = make_docx(clean)
        check = self.staff("GET", f"/recruiter/applications/{carla}/client-resume/check").json()
        self.assertEqual(check["status"], "clean")
        self.assertEqual(self.staff("POST", f"/recruiter/applications/{carla}/client-resume/original").status_code, 200)

        # A photo cannot be read: a person checks it with care (allowed, with a warning).
        photo = self.staff("GET", f"/recruiter/applications/{diego}/client-resume/check").json()
        self.assertEqual(photo, {"status": "unverifiable", "found": [], "message": "Não conseguimos verificar este arquivo automaticamente; confira com atenção."})
        self.assertEqual(self.staff("POST", f"/recruiter/applications/{diego}/client-resume/original").status_code, 200)
        self.assertEqual(self.staff("GET", f"/recruiter/applications/{diego}/client-resume/check", who="caio").status_code, 404)

    # --- decisions ---------------------------------------------------------------------------------------------------

    def test_approval_moves_records_and_notifies_and_is_final_on_the_link(self) -> None:
        token = self.create_link()
        carla = self.apps["carla"]
        response = self.decide(token, carla, decision="approve", reason="Experiência relevante", comment="Queremos entrevistar na segunda.")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["status"], response.json()["decided_on_link"]), ("approved", True))
        with self.SessionLocal() as db:
            application = db.get(Application, carla)
            self.assertEqual(application.stage, "client_approved")
            entry = db.query(ApplicationStageHistory).filter(ApplicationStageHistory.application_id == carla).one()
            self.assertEqual((entry.changed_by_role, entry.changed_by_user_id), ("client_link", None))
            self.assertEqual(entry.note, "Pelo link do cliente: aprovou. Motivo: Experiência relevante. Queremos entrevistar na segunda.")
            notice = db.query(PanelNotification).one()
            self.assertEqual((notice.kind, notice.job_id, notice.application_id), ("client_approved", self.job.id, carla))
            self.assertIn("Carla Mendes", notice.message)

        again = self.decide(token, carla, decision="reject", reason="Vaga já preenchida")
        self.assertEqual(again.status_code, 409)
        self.assertIn("fale com a AK Talent", again.json()["detail"])
        shown = self.shown(token, "Carla Mendes")
        self.assertEqual((shown["status"], shown["decided_on_link"]), ("approved", True))
        self.assertIn("Experiência relevante", shown["decision_reason"])
        # Waiting for a decision comes first.
        self.assertEqual([item["name"] for item in self.view(token).json()["candidates"]], ["Diego Rocha", "Carla Mendes"])

        # The team changes it in the panel; then the reason is no longer shown back to the client.
        moved = self.staff("POST", f"/recruiter/applications/{carla}/stage", json={"to_stage": "client_rejected", "note": "Cliente mudou de ideia por telefone."})
        self.assertEqual(moved.status_code, 200, moved.text)
        shown = self.shown(token, "Carla Mendes")
        self.assertEqual((shown["status"], shown["decision_reason"]), ("rejected", None))

    def test_rejection_needs_a_reason_and_other_needs_a_text(self) -> None:
        token = self.create_link()
        diego = self.apps["diego"]
        cases = [
            ({"decision": "reject"}, 422, "Escolha o motivo"),
            ({"decision": "reject", "reason": "Não gostei"}, 422, "Motivo inválido"),
            ({"decision": "reject", "reason": "Outro motivo"}, 422, "Escreva o motivo"),
            ({"decision": "talvez", "reason": "Outro motivo"}, 422, None),
        ]
        for body, code, message in cases:
            response = self.decide(token, diego, **body)
            self.assertEqual(response.status_code, code, body)
            if message:
                self.assertIn(message, response.json()["detail"])
        ok = self.decide(token, diego, decision="reject", reason="Outro motivo", comment="Procuramos alguém com moto.")
        self.assertEqual(ok.status_code, 200, ok.text)
        with self.SessionLocal() as db:
            self.assertEqual(db.get(Application, diego).stage, "client_rejected")
            entry = db.query(ApplicationStageHistory).filter(ApplicationStageHistory.application_id == diego).one()
            self.assertEqual(entry.note, "Pelo link do cliente: recusou. Motivo: Procuramos alguém com moto.")
        # Candidates outside this link cannot be decided.
        for other in ("eva", "hugo", "iara"):
            self.assertEqual(self.decide(token, self.apps[other], decision="approve").status_code, 404, other)

    # --- notices in the panel ----------------------------------------------------------------------------------------

    def test_notices_follow_job_access_and_can_be_read(self) -> None:
        token = self.create_link()
        self.decide(token, self.apps["carla"], decision="approve")
        self.decide(token, self.apps["diego"], decision="reject", reason="Experiência insuficiente")
        rita = self.staff("GET", "/panel/notifications").json()
        self.assertEqual(rita["unread"], 2)
        self.assertEqual([item["kind"] for item in rita["items"]], ["client_rejected", "client_approved"])
        self.assertEqual(self.staff("GET", "/panel/notifications", who="caio").json(), {"unread": 0, "items": []})
        self.assertEqual(self.staff("POST", f"/panel/notifications/{rita['items'][0]['id']}/read", who="caio").status_code, 404)
        one = self.staff("POST", f"/panel/notifications/{rita['items'][0]['id']}/read").json()
        self.assertEqual(one["unread"], 1)
        self.assertEqual(self.staff("POST", "/panel/notifications/read-all", who="admin").json()["unread"], 0)
        self.assertEqual(self.staff("GET", "/panel/notifications").json()["unread"], 0)

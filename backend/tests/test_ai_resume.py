import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import recruiter
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.company import Company
from app.models.job import Job
from app.models.pipeline import ApplicationOpinion
from app.models.user import User
from app.schemas.ai_resume import AIResumeContent
from app.services import ai_resume_service, ai_summary_service, resume_storage
from tests.test_ai_summary import RESUME, make_docx, make_pdf


class MemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.reads: list[str] = []

    def read(self, key, max_bytes):
        self.reads.append(key)
        return self.files.get(key)

    def write(self, key, data, content_type):
        self.files[key] = data

    def delete(self, key):
        self.deleted.append(key)
        self.files.pop(key, None)

    def signed_download(self, key, file_name, content_type, expires_in, inline=False):
        return f"https://bucket.example/{key}"


def answer(**overrides) -> AIResumeContent:
    data = {
        "summary": "[NOME] é profissional de atendimento com experiência em padaria e supermercado.",
        "experiences": [
            {"role": "Atendente", "company": "Padaria Bom Grão", "period": "2021 – 2025", "location": "", "highlights": ["Balcão, caixa e encomendas"]},
            {"role": "Operadora de caixa", "company": "Supermercado Avenida", "period": "2018 – 2021", "location": "", "highlights": ["Fechamento de caixa"]},
        ],
        "education": [{"course": "Ensino médio completo", "institution": "", "period": "2016"}],
        "courses": ["Atendimento ao Cliente — SENAC (2019)"],
        "skills": ["Operação de caixa"],
        "languages": [],
    }
    data.update(overrides)
    return AIResumeContent.model_validate(data)


class AIResumeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        limiter.reset()
        for name, value in (("OPENAI_API_KEY", "sk-teste-nao-real"), ("OPENAI_MODEL", "gpt-teste")):
            patcher = mock.patch.object(settings, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        with self.SessionLocal() as db:
            self.user = User(name="Rita", email="rita@example.com", hashed_password="x", role="admin", is_active=True)
            db.add(self.user)
            db.flush()
            company = Company(company_name="Padaria", status="approved")
            db.add(company)
            db.flush()
            job = Job(company_id=company.id, title="Operador de Caixa", slug="caixa", description="x", status="approved", is_active=True)
            db.add(job)
            db.flush()
            candidate = Candidate(full_name="Carla Mendes", email="carla@example.com", phone="19988887777", resume_file_key="resumes/1/cv.docx", resume_file_type="docx", resume_file_name="cv.docx")
            db.add(candidate)
            db.flush()
            application = Application(candidate_id=candidate.id, job_id=job.id, stage="finalist")
            db.add(application)
            db.flush()
            db.add(ApplicationOpinion(application_id=application.id, version=1, strengths="Boa.", recommendation="recommend"))
            db.commit()
            self.application_id, self.candidate_id = application.id, candidate.id

        self.storage = MemoryStorage()
        self.storage.files["resumes/1/cv.docx"] = make_docx(RESUME)
        for module in (resume_storage, ai_resume_service, ai_summary_service):
            patcher = mock.patch.object(module, "get_resume_storage", return_value=self.storage)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.sent: list[list[dict]] = []
        self.next_answer = answer()

        def fake_ai(user_content):
            self.sent.append(user_content)
            return self.next_answer, 3100, 1400

        patcher = mock.patch.object(ai_resume_service, "_ask_ai", side_effect=fake_ai)
        patcher.start()
        self.addCleanup(patcher.stop)

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        app = FastAPI()
        app.include_router(recruiter.router, prefix="/recruiter")
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        limiter.reset()

    def call(self, method: str, path: str, **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(self.user.id)}"}
        return self.client.request(method, f"/recruiter/applications/{self.application_id}{path}", headers=headers, **kwargs)

    def set_file(self, key: str, kind: str, data: bytes) -> None:
        with self.SessionLocal() as db:
            candidate = db.get(Candidate, self.candidate_id)
            candidate.resume_file_key, candidate.resume_file_type = key, kind
            db.commit()
        self.storage.files[key] = data

    def generate(self, **body):
        return self.call("POST", "/ai-resume/generate", json=body or {"source": "text"})

    # --- generating -----------------------------------------------------------------------------------------------------

    def test_text_resume_goes_cleaned_and_the_name_never_goes(self) -> None:
        state = self.call("GET", "").json()["ai_resume"]
        self.assertEqual((state["resume_kind"], state["current"], state["blocker"], state["max_pages"]), ("text", None, None, 2))
        response = self.generate()
        self.assertEqual(response.status_code, 200, response.text)
        sent = self.sent[0][0]["text"]
        for gone in ("Carla", "Mendes", "98888", "carla@example.com", "Rua das Flores", "123.456.789", "casada", "1990"):
            self.assertNotIn(gone, sent, gone)
        self.assertIn("Padaria Bom Grão", sent)
        current = response.json()["current"]
        self.assertEqual((current["status"], current["source"], current["image_sent"], current["version"]), ("draft", "text", False, 1))
        self.assertEqual(current["content"]["summary"], "é profissional de atendimento com experiência em padaria e supermercado.")
        self.assertEqual((current["page_count"], current["contacts_found"]), (1, []))
        self.assertEqual((current["model"], current["input_tokens"], current["output_tokens"]), ("gpt-teste", 3100, 1400))

    def test_a_photo_is_sent_only_after_confirmation_and_is_recorded(self) -> None:
        self.set_file("resumes/1/cv.jpg", "jpg", b"\xff\xd8\xff-foto")
        self.assertEqual(self.call("GET", "").json()["ai_resume"]["resume_kind"], "image")
        refused = self.generate(source="text")
        self.assertEqual(refused.status_code, 409)
        self.assertIn("Ler a imagem com IA", refused.json()["detail"])
        unconfirmed = self.generate(source="image")
        self.assertEqual(unconfirmed.status_code, 422)
        self.assertEqual(self.sent, [])
        with self.assertLogs(ai_resume_service.logger, "INFO") as logs:
            ok = self.generate(source="image", confirm_image_upload=True)
        self.assertEqual(ok.status_code, 200, ok.text)
        part = self.sent[0][0]
        self.assertEqual(part["type"], "image_url")
        self.assertTrue(part["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(any("Résumé image sent to OpenAI" in line for line in logs.output))
        current = ok.json()["current"]
        self.assertEqual((current["source"], current["image_sent"]), ("image", True))

    def test_scanned_pdf_points_to_the_image_reading_and_goes_as_a_file(self) -> None:
        self.set_file("resumes/1/cv.pdf", "pdf", make_pdf(["Curriculo"]))
        refused = self.generate(source="text")
        self.assertEqual(refused.status_code, 409)
        self.assertIn("escaneado", refused.json()["detail"])
        ok = self.generate(source="image", confirm_image_upload=True)
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(self.sent[0][0]["type"], "file")
        self.assertTrue(self.sent[0][0]["file"]["file_data"].startswith("data:application/pdf;base64,"))

    def test_no_file_or_old_doc_is_blocked(self) -> None:
        self.set_file("resumes/1/cv.doc", "doc", b"x")
        self.assertIn(".doc", self.call("GET", "").json()["ai_resume"]["blocker"])
        self.assertEqual(self.generate().status_code, 409)

    # --- review and approval --------------------------------------------------------------------------------------------

    def test_contacts_block_approval_then_the_approved_pdf_goes_to_the_client(self) -> None:
        self.next_answer = answer(skills=["Operação de caixa", "Contato: (19) 98888-7777"])
        draft = self.generate().json()["current"]
        self.assertEqual(draft["contacts_found"], ["telefone"])
        refused = self.call("POST", "/ai-resume/approve", json={"based_on_version": 1})
        self.assertEqual(refused.status_code, 409)
        self.assertIn("telefone", refused.json()["detail"])

        content = draft["content"]
        content["skills"] = ["Operação de caixa"]
        edited = self.call("PUT", "/ai-resume", json={"content": content, "based_on_version": 1})
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["current"]["contacts_found"], [])
        self.assertEqual(edited.json()["current"]["edited_by_name"], "Rita")

        preview = self.call("POST", "/ai-resume/preview", json={"content": content})
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.headers["content-type"], "application/pdf")
        self.assertEqual(preview.headers["x-page-count"], "1")
        self.assertTrue(preview.content.startswith(b"%PDF"))

        approved = self.call("POST", "/ai-resume/approve", json={"based_on_version": 1})
        self.assertEqual(approved.status_code, 200, approved.text)
        state = approved.json()["approved"]
        self.assertEqual((state["status"], state["approved_by_name"]), ("approved", "Rita"))
        detail = self.call("GET", "").json()
        client = detail["client_resume"]["current"]
        self.assertEqual((client["mode"], client["type"], client["valid"], client["name"]), ("ak", "pdf", True, "Curriculo - Carla Mendes - AK Talent.pdf"))
        with self.SessionLocal() as db:
            key = db.get(Application, self.application_id).client_resume_key
        self.assertTrue(key.startswith(f"resumes/{self.candidate_id}/client-ak-"))
        self.assertTrue(self.storage.files[key].startswith(b"%PDF"))
        # The PDF has the name (from the record) and never the contacts.
        self.assertNotIn(b"98888", self.storage.files[key])

        # Editing the approved version starts a new draft; the client keeps the approved PDF.
        content["summary"] = "Outra redação."
        again = self.call("PUT", "/ai-resume", json={"content": content, "based_on_version": 1}).json()
        self.assertEqual((again["current"]["version"], again["current"]["status"], again["current"]["source"]), (2, "draft", "edit"))
        self.assertEqual(again["approved"]["version"], 1)
        self.assertEqual(self.call("GET", "").json()["client_resume"]["current"]["mode"], "ak")
        # A new approval replaces the PDF and deletes the previous one.
        self.call("POST", "/ai-resume/approve", json={"based_on_version": 2})
        self.assertIn(key, self.storage.deleted)

    def test_page_count_flags_more_than_two_pages(self) -> None:
        long = [{"role": f"Cargo {n}", "company": "Empresa", "period": "2010 – 2012", "location": "", "highlights": ["Atividade descrita com bastante detalhe para ocupar espaço"] * 5} for n in range(15)]
        self.next_answer = answer(experiences=long)
        current = self.generate().json()["current"]
        self.assertGreater(current["page_count"], 2)

    def test_stale_or_empty_edits_are_refused(self) -> None:
        self.generate()
        self.assertEqual(self.call("PUT", "/ai-resume", json={"content": {"summary": "x"}, "based_on_version": 9}).status_code, 409)
        self.assertEqual(self.call("PUT", "/ai-resume", json={"content": {}, "based_on_version": 1}).status_code, 422)

    # --- summary without the résumé ---------------------------------------------------------------------------------------

    def test_summary_can_leave_the_resume_out(self) -> None:
        prompts = []
        with mock.patch.object(ai_summary_service, "_ask_ai", side_effect=lambda prompt: prompts.append(prompt) or ("Resumo.", 10, 5)):
            response = self.call("POST", "/ai-summary/generate", json={"use_resume": False})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.storage.reads, [])
        self.assertIn("(não enviado)", prompts[0])
        self.assertNotIn("Padaria Bom Grão", prompts[0])
        current = response.json()["current"]
        self.assertEqual(current["resume_use"], "off")
        self.assertIn("sem o currículo", current["resume_note"])
        # Default (no body): the résumé is used.
        with mock.patch.object(ai_summary_service, "_ask_ai", side_effect=lambda prompt: prompts.append(prompt) or ("Resumo.", 10, 5)):
            self.call("POST", "/ai-summary/generate")
        self.assertIn("Padaria Bom Grão", prompts[1])

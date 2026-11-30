import io
import unittest
import zipfile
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
from app.models.pipeline import ApplicationAISummary
from app.models.user import User
from app.services import ai_summary_service
from app.services.resume_text import extract_resume_text, find_contacts, redact

RESUME = """Carla Mendes
Atendente de Loja
Campinas - SP | (19) 98888-7777 | carla@example.com | linkedin.com/in/carla-mendes
Rua das Flores, 123 - Cambuí - CEP 13024-000
CPF: 123.456.789-00
Estado civil: casada · 2 filhos
Data de nascimento: 12/03/1990
RESUMO
Profissional com experiência em atendimento ao público, caixa e organização de loja, de 2016 - 2025.
EXPERIÊNCIA
Atendente, Padaria Bom Grão (2021-2025): balcão, caixa e encomendas. Contato da loja 19 3333-4444.
Operadora de caixa, Supermercado Avenida (2018-2021): fechamento de caixa. Instagram @carla.m
FORMAÇÃO
Ensino médio completo (2016). Curso de Atendimento ao Cliente, SENAC (2019).
"""


def make_docx(text: str) -> bytes:
    paragraphs = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in text.splitlines())
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def make_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with real text (Helvetica, WinAnsi), built by hand."""
    escape = lambda value: value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 10 Tf 40 800 Td 12 TL " + " ".join(f"({escape(line)}) '" for line in lines) + " ET"
    content = stream.encode("cp1252")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


class FakeStorage:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.reads: list[str] = []

    def read(self, key: str, max_bytes: int) -> bytes | None:
        self.reads.append(key)
        return self.files.get(key)


class ResumeTextTestCase(unittest.TestCase):
    def test_contacts_documents_address_and_personal_details_are_removed(self) -> None:
        text = redact(RESUME, "Carla Mendes", ("carla@example.com", "19988887777"))
        for gone in ("98888", "carla@example.com", "linkedin", "Rua das Flores", "13024", "123.456.789", "casada", "filhos", "1990", "3333-4444", "@carla", "Carla", "Mendes"):
            self.assertNotIn(gone, text, gone)
        for kept in ("[NOME]", "Atendente de Loja", "2016 - 2025", "2021-2025", "2018-2021", "Padaria Bom Grão", "SENAC (2019)", "Ensino médio completo (2016)"):
            self.assertIn(kept, text, kept)

    def test_contact_detector_finds_kinds_and_ignores_years_and_money(self) -> None:
        self.assertEqual(find_contacts(RESUME), ["telefone", "e-mail", "CPF", "endereço"])
        clean = "Atendente (2016-2018) e 2019 - 2021. Supermercado Avenida (2018-2021). SENAC (2019). Pretensão R$ 2.300."
        self.assertEqual(find_contacts(clean), [])
        # The candidate's own phone and e-mail, however they were typed.
        self.assertEqual(find_contacts("Fone 19.98888.7777", ("19988887777",)), ["telefone"])
        self.assertEqual(find_contacts("Fale: CARLA@EXEMPLO.COM.BR", ("carla@exemplo.com.br",)), ["e-mail"])
        self.assertEqual(find_contacts("Endereço: Centro"), ["endereço"])

    def test_only_text_documents_are_read(self) -> None:
        docx = extract_resume_text(make_docx(RESUME), "docx")
        self.assertEqual(docx.status, "text")
        self.assertIn("Padaria Bom Grão", docx.text)
        pdf = extract_resume_text(make_pdf(RESUME.splitlines()), "pdf")
        self.assertEqual(pdf.status, "text")
        self.assertIn("Supermercado Avenida", pdf.text)
        # A scan has (almost) no text: not sent.
        self.assertEqual(extract_resume_text(make_pdf(["Curriculo"]), "pdf").status, "scanned")
        self.assertEqual(extract_resume_text(b"\xff\xd8\xff", "jpg").status, "image")
        self.assertEqual(extract_resume_text(b"x", "doc").status, "unsupported")
        self.assertEqual(extract_resume_text(b"%PDF-1.4 broken", "pdf").status, "unreadable")
        self.assertEqual(extract_resume_text(None, "pdf").status, "none")


class AISummaryTestCase(unittest.TestCase):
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
            self.users = {role: User(name=f"Pessoa {role}", email=f"{role}@example.com", hashed_password="x", role=role, is_active=True) for role in ("admin", "recruiter")}
            db.add_all(self.users.values())
            db.flush()
            company = Company(company_name="Padaria", status="approved")
            db.add(company)
            db.flush()
            job = Job(
                company_id=company.id, recruiter_id=self.users["recruiter"].id, title="Atendente de Loja", slug="atendente",
                description="Atender clientes no balcão.", requirements="Experiência com caixa.", status="approved", is_active=True,
            )
            db.add(job)
            db.flush()
            candidate = Candidate(
                full_name="Carla Mendes", email="carla@example.com", phone="19988887777", city="Campinas", neighborhood="Cambuí",
                desired_role="Atendente", experience_years=4, skills="Caixa, atendimento. WhatsApp 19 98888-7777",
                resume_file_key="resumes/1/cv.pdf", resume_file_type="pdf", resume_file_name="cv.pdf",
            )
            db.add(candidate)
            db.flush()
            application = Application(candidate_id=candidate.id, job_id=job.id, stage="ak_interview")
            db.add(application)
            db.commit()
            self.application_id = application.id
            self.candidate_id = candidate.id

        self.storage = FakeStorage({"resumes/1/cv.pdf": make_pdf(RESUME.splitlines())})
        storage = mock.patch.object(ai_summary_service, "get_resume_storage", return_value=self.storage)
        storage.start()
        self.addCleanup(storage.stop)
        self.prompts: list[str] = []

        def fake_ai(prompt: str):
            self.prompts.append(prompt)
            return "[NOME] tem 4 anos de atendimento.\nDestaques:\n- Caixa\n- Balcão", 1800, 420

        ai = mock.patch.object(ai_summary_service, "_ask_ai", side_effect=fake_ai)
        ai.start()
        self.addCleanup(ai.stop)

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        app = FastAPI()
        app.include_router(recruiter.router, prefix="/recruiter")
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        limiter.reset()

    def call(self, method: str, path: str, role: str = "recruiter", **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(self.users[role].id)}"}
        return self.client.request(method, f"/recruiter/applications/{self.application_id}{path}", headers=headers, **kwargs)

    def give_opinion(self, **extra) -> None:
        fields = {"strengths": "Comunicação clara e 4 anos de caixa.", "recommendation": "recommend", "availability": "Imediata", "salary_expectation": "R$ 2.300", **extra}
        response = self.call("POST", "/opinion", json=fields)
        self.assertEqual(response.status_code, 200, response.text)

    def generate(self, role: str = "recruiter"):
        return self.call("POST", "/ai-summary/generate", role=role)

    def test_needs_the_key_and_a_complete_opinion(self) -> None:
        detail = self.call("GET", "").json()["ai_summary"]
        self.assertEqual((detail["can_generate"], detail["current"]), (False, None))
        self.assertIn("parecer", detail["blocker"])
        self.assertEqual(self.generate().status_code, 409)
        self.give_opinion()
        with mock.patch.object(settings, "OPENAI_API_KEY", ""):
            self.assertIn("chave da OpenAI", self.call("GET", "").json()["ai_summary"]["blocker"])
            response = self.generate()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("OPENAI", response.json()["detail"])
        self.assertEqual(self.prompts, [])

    def test_only_professional_data_reaches_the_ai(self) -> None:
        self.give_opinion(concerns="Mora longe, conferir o horário das 7h.")
        response = self.generate()
        self.assertEqual(response.status_code, 200, response.text)
        prompt = self.prompts[0]
        for gone in ("Carla", "Mendes", "98888", "carla@example.com", "Cambuí", "Rua das Flores", "123.456.789", "casada", "linkedin", "1990"):
            self.assertNotIn(gone, prompt, gone)
        for kept in ("Atendente de Loja", "Experiência com caixa.", "Comunicação clara", "Mora longe", "Imediata", "R$ 2.300", "Padaria Bom Grão", "<dados>"):
            self.assertIn(kept, prompt, kept)

        state = response.json()
        current = state["current"]
        self.assertEqual((current["status"], current["version"], current["origin"]), ("draft", 1, "ai"))
        # [NOME] in the answer becomes the first name for the team.
        self.assertTrue(current["body"].startswith("Carla tem 4 anos"))
        self.assertEqual((current["model"], current["input_tokens"], current["output_tokens"]), ("gpt-teste", 1800, 420))
        self.assertEqual((current["resume_use"], current["resume_note"]), ("text", None))
        self.assertEqual(current["created_by_name"], "Pessoa recruiter")
        self.assertIsNone(state["approved"])

    def test_a_photo_is_not_downloaded_nor_sent(self) -> None:
        with self.SessionLocal() as db:
            candidate = db.get(Candidate, self.candidate_id)
            candidate.resume_file_key, candidate.resume_file_type = "resumes/1/cv.jpg", "jpg"
            db.commit()
        self.give_opinion()
        current = self.generate().json()["current"]
        self.assertEqual(self.storage.reads, [])
        self.assertIn("(não enviado)", self.prompts[0])
        self.assertEqual(current["resume_use"], "image")
        self.assertIn("não foi enviado à IA", current["resume_note"])

    def test_review_edit_and_approval_are_recorded(self) -> None:
        self.give_opinion()
        self.generate()
        edited = self.call("PUT", "/ai-summary", json={"body": "Texto revisado.", "based_on_version": 1})
        self.assertEqual(edited.status_code, 200, edited.text)
        current = edited.json()["current"]
        self.assertEqual((current["version"], current["body"], current["edited_by_name"]), (1, "Texto revisado.", "Pessoa recruiter"))

        self.assertEqual(self.call("POST", "/ai-summary/approve", json={"based_on_version": 2}).status_code, 409)
        approved = self.call("POST", "/ai-summary/approve", role="admin", json={"based_on_version": 1}).json()
        self.assertEqual((approved["approved"]["version"], approved["approved"]["approved_by_name"]), (1, "Pessoa admin"))
        self.assertIsNotNone(approved["approved"]["approved_at"])
        self.assertEqual(self.call("POST", "/ai-summary/approve", json={"based_on_version": 1}).status_code, 409)

        # An approved version never changes: editing it starts a new draft; the client keeps version 1.
        again = self.call("PUT", "/ai-summary", json={"body": "Outra redação.", "based_on_version": 1}).json()
        self.assertEqual((again["current"]["version"], again["current"]["status"], again["current"]["origin"]), (2, "draft", "edit"))
        self.assertEqual((again["approved"]["version"], again["approved"]["body"]), (1, "Texto revisado."))
        self.assertEqual(self.call("PUT", "/ai-summary", json={"body": "  ", "based_on_version": 2}).status_code, 422)

        # A new opinion version after the approval is flagged.
        self.give_opinion(strengths="Atualizado.", based_on_version=1)
        self.assertTrue(self.call("GET", "").json()["ai_summary"]["opinion_changed"])

    def test_generation_limits(self) -> None:
        self.give_opinion()
        with mock.patch.object(settings, "AI_SUMMARIES_PER_APPLICATION_PER_DAY", 2):
            self.assertEqual(self.generate().status_code, 200)
            self.assertEqual(self.generate(role="admin").status_code, 200)
            refused = self.generate()
            self.assertEqual(refused.status_code, 429)
            self.assertIn("muitas vezes hoje", refused.json()["detail"])
        with mock.patch.object(settings, "AI_SUMMARIES_PER_HOUR", 1):
            refused = self.generate()
            self.assertEqual(refused.status_code, 429)
            self.assertIn("última hora", refused.json()["detail"])
        with self.SessionLocal() as db:
            self.assertEqual(db.query(ApplicationAISummary).count(), 2)

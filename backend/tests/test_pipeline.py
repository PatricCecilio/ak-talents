import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.api.routes import applications, jobs, public, recruiter
from app.core.pipeline import AK_TRANSITIONS, CLIENT_RESPONSES, FILLED_JOB_NOTE, STAGE_LABELS, Stage
from app.core.rate_limit import limiter
from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.company import Company
from app.models.job import Job
from app.models.pipeline import ApplicationNote, ApplicationOpinion, ApplicationStageHistory
from app.models.screening import ScreeningQuestion
from app.models.user import User


class PipelineTestCase(unittest.TestCase):
    def setUp(self) -> None:
        # These tests cover the screening questions, which are off by default (SCREENING_QUESTIONS_ENABLED).
        screening_on = mock.patch.object(settings, "SCREENING_QUESTIONS_ENABLED", True)
        screening_on.start()
        self.addCleanup(screening_on.stop)
        limiter.reset()
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

        with self.SessionLocal() as db:
            self.users = {}
            for role in ("admin", "recruiter", "company", "candidate"):
                user = User(name=f"Pessoa {role}", email=f"{role}@example.com", hashed_password="x", role=role, is_active=True)
                db.add(user)
                self.users[role] = user
            db.flush()
            company = Company(user_id=self.users["company"].id, company_name="Empresa", status="approved")
            db.add(company)
            db.flush()
            self.job = Job(company_id=company.id, title="Atendente", slug="atendente", description="Atendimento ao público.", status="approved", is_active=True)
            db.add(self.job)
            db.flush()
            db.add(Candidate(user_id=self.users["candidate"].id, full_name="Pessoa candidate"))
            db.commit()

        # The recruiter here is responsible for every job (a recruiter only sees their own jobs).
        with self.SessionLocal() as db:
            db.query(Job).update({Job.recruiter_id: self.users["recruiter"].id})
            db.commit()

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        app = FastAPI()
        app.include_router(recruiter.router, prefix="/recruiter")
        app.include_router(jobs.router, prefix="/jobs")
        app.include_router(applications.router, prefix="/applications")
        app.include_router(public.router, prefix="/public")
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        limiter.reset()

    def headers(self, role: str) -> dict:
        return {"Authorization": f"Bearer {create_access_token(self.users[role].id)}"}

    def make_application(self, stage: str = "new", name: str = "Maria", hidden: bool = False) -> int:
        with self.SessionLocal() as db:
            candidate = Candidate(full_name=name, email=f"{name.lower()}@example.com", phone="41999990000")
            db.add(candidate)
            db.flush()
            application = Application(candidate_id=candidate.id, job_id=self.job.id, stage=stage, is_hidden=hidden)
            db.add(application)
            db.commit()
            return application.id

    def give_opinion(self, application_id: int, recommendation: str = "recommend") -> None:
        response = self.opine(application_id, strengths="Boa comunicação.", concerns="Pouca experiência com vendas.", recommendation=recommendation)
        self.assertEqual(response.status_code, 200, response.text)

    def opine(self, application_id: int, role: str = "recruiter", **fields):
        return self.client.post(f"/recruiter/applications/{application_id}/opinion", json=fields, headers=self.headers(role))

    def move(self, application_id: int, to_stage: str, role: str = "recruiter", **extra):
        return self.client.post(
            f"/recruiter/applications/{application_id}/stage",
            json={"to_stage": to_stage, **extra},
            headers=self.headers(role),
        )

    def history(self, application_id: int) -> list[ApplicationStageHistory]:
        with self.SessionLocal() as db:
            return (
                db.query(ApplicationStageHistory)
                .filter(ApplicationStageHistory.application_id == application_id)
                .order_by(ApplicationStageHistory.id)
                .all()
            )

    def stage_of(self, application_id: int) -> str:
        with self.SessionLocal() as db:
            return db.get(Application, application_id).stage

    # --- transitions ---

    def test_every_allowed_ak_transition_works_and_is_recorded(self) -> None:
        for from_stage, targets in AK_TRANSITIONS.items():
            for to_stage in targets:
                application_id = self.make_application(from_stage.value)
                if to_stage == Stage.finalist:
                    self.give_opinion(application_id)
                response = self.move(application_id, to_stage.value, note="ok")
                self.assertEqual(response.status_code, 200, f"{from_stage.value}->{to_stage.value}: {response.text}")
                entry = self.history(application_id)[-1]
                self.assertEqual((entry.from_stage, entry.to_stage), (from_stage.value, to_stage.value))
                self.assertEqual(entry.changed_by_user_id, self.users["recruiter"].id)
                self.assertEqual(entry.changed_by_role, "recruiter")
                if from_stage == Stage.finalist and to_stage in CLIENT_RESPONSES:
                    self.assertEqual(entry.note, f"Resposta do cliente: {CLIENT_RESPONSES[to_stage]}. ok")
                else:
                    self.assertEqual(entry.note, "ok")

    def test_forbidden_transitions_are_refused(self) -> None:
        cases = [
            ("new", "finalist"),
            ("new", "hired"),
            ("screening", "client_approved"),
            ("hired", "rejected"),
            ("ak_interview", "client_approved"),
            ("finalist", "hired"),
        ]
        for from_stage, to_stage in cases:
            application_id = self.make_application(from_stage)
            response = self.move(application_id, to_stage)
            self.assertEqual(response.status_code, 409, f"{from_stage}->{to_stage}")
            self.assertIn("Não é possível mover", response.json()["detail"])
            self.assertEqual(self.stage_of(application_id), from_stage)
            self.assertEqual(self.history(application_id), [])

    def test_invalid_stage_name(self) -> None:
        response = self.move(self.make_application(), "promovido")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Etapa inválida.")

    def test_finalist_requires_a_complete_opinion(self) -> None:
        application_id = self.make_application("ak_interview")
        response = self.move(application_id, "finalist")
        self.assertEqual(response.status_code, 422)
        self.assertIn("Preencha o parecer", response.json()["detail"])
        self.assertEqual(self.stage_of(application_id), "ak_interview")

        self.give_opinion(application_id)
        ok = self.move(application_id, "finalist")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["stage_label"], "Enviado ao cliente")
        self.assertEqual({option["value"] for option in ok.json()["allowed_next_stages"]}, {"client_approved", "client_rejected", "ak_interview", "rejected", "withdrawn"})
        with self.SessionLocal() as db:
            summary = db.get(Application, application_id).finalist_summary
        # Plain-text copy for the old company portal.
        self.assertEqual(summary, "Recomendação: Recomendo\nPontos fortes: Boa comunicação.\nPontos de atenção: Pouca experiência com vendas.")

    def test_not_recommended_goes_to_the_client_only_when_confirmed(self) -> None:
        application_id = self.make_application("ak_interview")
        self.give_opinion(application_id, "not_recommend")
        refused = self.move(application_id, "finalist")
        self.assertEqual(refused.status_code, 422)
        self.assertIn("Não recomendo", refused.json()["detail"])
        self.assertEqual(self.stage_of(application_id), "ak_interview")
        ok = self.move(application_id, "finalist", confirm_not_recommended=True)
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_imported_free_text_opinion_must_be_completed_before_sending_again(self) -> None:
        application_id = self.make_application("ak_interview")
        with self.SessionLocal() as db:
            db.add(ApplicationOpinion(application_id=application_id, version=1, comment="Parecer antigo."))
            db.commit()
        response = self.move(application_id, "finalist")
        self.assertEqual(response.status_code, 422)
        self.assertIn("Preencha o parecer", response.json()["detail"])
        detail = self.client.get(f"/recruiter/applications/{application_id}", headers=self.headers("recruiter")).json()
        self.assertTrue(detail["opinion"]["opinion"]["imported"])
        self.assertEqual(detail["opinion"]["opinion"]["comment"], "Parecer antigo.")

    def test_opinion_fields_are_validated(self) -> None:
        application_id = self.make_application("ak_interview")
        cases = [
            ({"strengths": "Boa.", "recommendation": "talvez"}, "Escolha a recomendação."),
            ({"strengths": "   ", "recommendation": "recommend"}, "Escreva os pontos fortes."),
            ({"strengths": "Boa.", "recommendation": "recommend_with_reservations"}, "Escreva os pontos de atenção"),
            ({"strengths": "Boa.", "concerns": "  ", "recommendation": "not_recommend"}, "Escreva os pontos de atenção"),
            ({"strengths": "Boa.", "recommendation": "recommend", "availability": "x" * 121}, None),
        ]
        for fields, message in cases:
            response = self.opine(application_id, **fields)
            self.assertEqual(response.status_code, 422, fields)
            if message:
                self.assertIn(message, response.json()["detail"])
        with self.SessionLocal() as db:
            self.assertEqual(db.query(ApplicationOpinion).count(), 0)

    def test_opinion_only_from_the_ak_interview_on(self) -> None:
        for stage in ("new", "screening", "rejected"):
            response = self.opine(self.make_application(stage), strengths="Boa.", recommendation="recommend")
            self.assertEqual(response.status_code, 409, stage)
            self.assertIn("Entrevista AK", response.json()["detail"])
        for stage in ("ak_interview", "finalist", "client_approved", "hired"):
            response = self.opine(self.make_application(stage), strengths="Boa.", recommendation="recommend")
            self.assertEqual(response.status_code, 200, stage)

    def test_editing_keeps_every_version_with_author(self) -> None:
        application_id = self.make_application("ak_interview")
        first = self.opine(application_id, strengths="Boa comunicação.", recommendation="recommend", availability="Imediata", salary_expectation="R$ 2.500")
        self.assertEqual(first.status_code, 200, first.text)
        state = first.json()
        self.assertEqual(state["opinion"]["version"], 1)
        self.assertEqual(state["opinion"]["recommendation_label"], "Recomendo")
        self.assertEqual(state["opinion"]["author_name"], self.users["recruiter"].name)
        self.assertEqual(state["history"], [])

        # Someone who opened the form before the first save must not overwrite it.
        stale = self.opine(application_id, strengths="Outra.", recommendation="recommend")
        self.assertEqual(stale.status_code, 409)
        self.assertIn("alterado por outra pessoa", stale.json()["detail"])

        second = self.opine(
            application_id, role="admin", strengths="Boa comunicação.", concerns="Mora longe.", recommendation="recommend_with_reservations", based_on_version=1
        )
        self.assertEqual(second.status_code, 200, second.text)
        state = second.json()
        self.assertEqual((state["opinion"]["version"], state["opinion"]["recommendation_label"]), (2, "Recomendo com ressalvas"))
        self.assertEqual(state["opinion"]["author_name"], self.users["admin"].name)
        self.assertEqual([item["version"] for item in state["history"]], [1])
        self.assertEqual(state["history"][0]["availability"], "Imediata")

        detail = self.client.get(f"/recruiter/applications/{application_id}", headers=self.headers("recruiter")).json()
        self.assertEqual(detail["opinion"]["opinion"]["version"], 2)
        self.assertTrue(detail["opinion"]["can_edit"])
        self.assertEqual(len(detail["opinion"]["history"]), 1)

        # Still editable after the process ends; opinions do not touch the stage history.
        self.assertEqual(self.move(application_id, "rejected", note="Fechou com outra pessoa").status_code, 200)
        third = self.opine(application_id, strengths="Boa.", concerns="Mora longe.", recommendation="not_recommend", based_on_version=2)
        self.assertEqual(third.status_code, 200, third.text)
        self.assertEqual([entry.to_stage for entry in self.history(application_id)], ["rejected"])

    def test_hired_can_close_other_active_candidates_with_history(self) -> None:
        hired = self.make_application("client_approved", "Ana")
        active_new = self.make_application("new", "Bia")
        active_finalist = self.make_application("finalist", "Caio")
        already_rejected = self.make_application("rejected", "Duda")
        hidden_active = self.make_application("screening", "Eva", hidden=True)

        response = self.move(hired, "hired", close_other_active=True)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["closed_others_count"], 2)

        for application_id in (active_new, active_finalist):
            self.assertEqual(self.stage_of(application_id), "rejected")
            entry = self.history(application_id)[-1]
            self.assertEqual(entry.note, FILLED_JOB_NOTE)
            self.assertEqual(entry.changed_by_user_id, self.users["recruiter"].id)
        self.assertEqual(self.stage_of(already_rejected), "rejected")
        self.assertEqual(self.history(already_rejected), [])
        self.assertEqual(self.stage_of(hidden_active), "screening")

    def test_close_other_active_only_when_hiring(self) -> None:
        response = self.move(self.make_application("new"), "rejected", close_other_active=True)
        self.assertEqual(response.status_code, 422)

    def test_hiring_can_close_the_job_and_it_leaves_the_site(self) -> None:
        hired = self.make_application("client_approved", "Ana")
        response = self.move(hired, "hired", close_job=True)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["job_closed"])
        with self.SessionLocal() as db:
            self.assertEqual(db.get(Job, self.job.id).status, "closed")
        self.assertEqual(self.client.get("/jobs").json(), [])
        self.assertEqual(self.client.get("/jobs/atendente").status_code, 404)
        self.assertEqual(self.stage_of(hired), "hired")

    def test_ak_records_the_client_answer_with_a_required_observation(self) -> None:
        for to_stage, verb in (("client_approved", "aprovou"), ("client_rejected", "recusou")):
            with self.subTest(to_stage=to_stage):
                application_id = self.make_application("finalist")
                missing = self.move(application_id, to_stage, note="   ")
                self.assertEqual(missing.status_code, 422)
                self.assertEqual(missing.json()["detail"], "Escreva uma observação sobre a resposta do cliente.")
                self.assertEqual(self.stage_of(application_id), "finalist")
                self.assertEqual(self.history(application_id), [])

                ok = self.move(application_id, to_stage, note="Retorno pelo WhatsApp em 11/10.")
                self.assertEqual(ok.status_code, 200, ok.text)
                entry = self.history(application_id)[-1]
                self.assertEqual(entry.note, f"Resposta do cliente: {verb}. Retorno pelo WhatsApp em 11/10.")
                self.assertEqual(entry.changed_by_role, "recruiter")
        # After the client approved: hired, as before.
        approved = self.make_application("finalist")
        self.move(approved, "client_approved", note="Aprovou.")
        self.assertEqual(self.move(approved, "hired").status_code, 200)

    def test_new_labels_and_every_stored_stage_has_one(self) -> None:
        self.assertEqual(STAGE_LABELS[Stage.ak_interview], "Entrevista AK")
        self.assertEqual(STAGE_LABELS[Stage.finalist], "Enviado ao cliente")
        self.assertEqual(STAGE_LABELS[Stage.client_approved], "Cliente aprovou")
        self.assertEqual(STAGE_LABELS[Stage.client_rejected], "Cliente recusou")
        self.assertEqual(set(STAGE_LABELS), set(Stage))

    def test_hiring_can_keep_the_job_open_for_more_positions(self) -> None:
        response = self.move(self.make_application("client_approved", "Ana"), "hired")
        self.assertFalse(response.json()["job_closed"])
        with self.SessionLocal() as db:
            self.assertEqual(db.get(Job, self.job.id).status, "approved")
        self.assertEqual(len(self.client.get("/jobs").json()), 1)

    def test_close_job_only_when_hiring(self) -> None:
        response = self.move(self.make_application("new"), "rejected", close_job=True)
        self.assertEqual(response.status_code, 422)
        with self.SessionLocal() as db:
            self.assertEqual(db.get(Job, self.job.id).status, "approved")

    def test_recruiter_screens_know_how_many_positions_the_job_has(self) -> None:
        with self.SessionLocal() as db:
            db.get(Job, self.job.id).openings = 3
            db.commit()
        application_id = self.make_application("client_approved")
        pipeline = self.client.get(f"/recruiter/jobs/{self.job.id}/applications", headers=self.headers("recruiter")).json()
        self.assertEqual(pipeline["job"]["openings"], 3)
        detail = self.client.get(f"/recruiter/applications/{application_id}", headers=self.headers("recruiter")).json()
        self.assertEqual(detail["job_openings"], 3)

    # --- possible duplicates ---

    def make_with_contact(self, email: str | None, phone: str | None, job_id: int | None = None) -> int:
        with self.SessionLocal() as db:
            candidate = Candidate(full_name="Pessoa", email=email, phone=phone)
            db.add(candidate)
            db.flush()
            application = Application(candidate_id=candidate.id, job_id=job_id or self.job.id, stage="new")
            db.add(application)
            db.commit()
            return application.id

    def duplicate_flags(self) -> dict[int, bool]:
        body = self.client.get(f"/recruiter/jobs/{self.job.id}/applications", headers=self.headers("recruiter")).json()
        return {card["id"]: card["possible_duplicate"] for card in body["applications"]}

    def test_same_phone_in_another_format_is_flagged(self) -> None:
        first = self.make_with_contact("ana@example.com", "(41) 98888-7777")
        second = self.make_with_contact("outra@example.com", "+55 41 988887777")
        alone = self.make_with_contact("caio@example.com", "41 97777-6666")
        self.assertEqual(self.duplicate_flags(), {first: True, second: True, alone: False})
        detail = self.client.get(f"/recruiter/applications/{first}", headers=self.headers("recruiter")).json()
        self.assertTrue(detail["possible_duplicate"])

    def test_same_email_with_capitals_is_flagged(self) -> None:
        first = self.make_with_contact("Ana@Example.com", None)
        second = self.make_with_contact(" ana@example.com ", "41 96666-5555")
        self.assertEqual(self.duplicate_flags(), {first: True, second: True})

    def test_other_jobs_and_missing_contacts_do_not_count(self) -> None:
        with self.SessionLocal() as db:
            other_job = Job(company_id=self.job.company_id, title="Caixa", slug="caixa", description="Operar o caixa.", status="approved", is_active=True)
            db.add(other_job)
            db.commit()
            other_job_id = other_job.id
        here = self.make_with_contact("ana@example.com", "41988887777")
        self.make_with_contact("ana@example.com", "41988887777", job_id=other_job_id)
        no_contact_a = self.make_with_contact(None, None)
        no_contact_b = self.make_with_contact("", "")
        self.assertEqual(self.duplicate_flags(), {here: False, no_contact_a: False, no_contact_b: False})

    # --- notes ---

    def test_internal_notes(self) -> None:
        application_id = self.make_application()
        created = self.client.post(f"/recruiter/applications/{application_id}/notes", json={"body": " Ligar amanhã. "}, headers=self.headers("admin"))
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["body"], "Ligar amanhã.")
        self.assertEqual(created.json()["author_name"], "Pessoa admin")

        empty = self.client.post(f"/recruiter/applications/{application_id}/notes", json={"body": "  "}, headers=self.headers("recruiter"))
        self.assertEqual(empty.status_code, 422)

    # --- who may call these routes ---

    def test_company_candidate_and_anonymous_cannot_operate_the_pipeline(self) -> None:
        application_id = self.make_application("ak_interview")
        for role in ("company", "candidate"):
            self.assertEqual(self.move(application_id, "screening", role=role).status_code, 403, role)
            note = self.client.post(f"/recruiter/applications/{application_id}/notes", json={"body": "x"}, headers=self.headers(role))
            self.assertEqual(note.status_code, 403, role)
        self.assertEqual(self.client.post(f"/recruiter/applications/{application_id}/stage", json={"to_stage": "screening"}).status_code, 401)
        self.assertEqual(self.stage_of(application_id), "ak_interview")
        with self.SessionLocal() as db:
            self.assertEqual(db.query(ApplicationNote).count(), 0)

    def test_unknown_application_is_not_found(self) -> None:
        self.assertEqual(self.move(9999, "screening").status_code, 404)

    # --- entry points ---

    APPLICANT = {"full_name": "Júlia", "email": "julia@example.com", "phone": "41988887777", "city": "Curitiba", "neighborhood": "Centro", "privacy_accepted": True}

    def add_question(self, rule: dict | None = None) -> int:
        with self.SessionLocal() as db:
            question = ScreeningQuestion(
                job_id=self.job.id, key="sabado", label="Pode trabalhar aos sábados?", question_type="YES_NO",
                required=True, rule=rule, sort_order=0, is_active=True,
            )
            db.add(question)
            db.commit()
            return question.id

    def test_job_without_questions_completes_screening_and_stays_in_new(self) -> None:
        response = self.client.post("/jobs/atendente/applications", json=self.APPLICANT)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(response.json()["screening_completed"])
        self.assertEqual(response.json()["screening_status"], "NO_QUESTIONS")

        with self.SessionLocal() as db:
            application = db.query(Application).one()
        self.assertEqual(application.stage, "new")  # the recruiter's inbox
        self.assertEqual(application.screening_summary, "Sem perguntas de triagem.")
        self.assertIsNotNone(application.screening_completed_at)
        self.assertEqual(
            [(entry.from_stage, entry.to_stage, entry.changed_by_role) for entry in self.history(application.id)],
            [(None, "new", "system")],
        )

        # Submitting the (empty) screening later does not move it either.
        token = response.json()["public_screening_token"]
        self.assertEqual(self.client.post(f"/public/applications/{token}/screening", json={"answers": []}).status_code, 200)
        self.assertEqual(self.stage_of(application.id), "new")
        self.assertEqual(len(self.history(application.id)), 1)

    def test_job_with_questions_waits_for_answers_then_hands_it_to_ak(self) -> None:
        question_id = self.add_question(rule={"operator": "EQUALS", "value": True})
        response = self.client.post("/jobs/atendente/applications", json=self.APPLICANT)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertFalse(response.json()["screening_completed"])
        self.assertEqual(response.json()["screening_status"], "pending_screening")

        with self.SessionLocal() as db:
            application = db.query(Application).one()
        self.assertEqual(application.stage, "new")

        token = response.json()["public_screening_token"]
        answered = self.client.post(f"/public/applications/{token}/screening", json={"answers": [{"question_id": question_id, "value": True}]})
        self.assertEqual(answered.status_code, 200, answered.text)
        self.assertEqual(answered.json()["screening_status"], "QUALIFIED")
        self.assertEqual(self.stage_of(application.id), "screening")
        last = self.history(application.id)[-1]
        self.assertEqual((last.from_stage, last.to_stage, last.changed_by_role), ("new", "screening", "system"))
        self.assertEqual(last.note, "Triagem automática concluída: atende aos requisitos.")

    def test_account_application_goes_straight_to_ak_review(self) -> None:
        response = self.client.post("/applications", json={"job_id": self.job.id}, headers=self.headers("candidate"))
        self.assertEqual(response.status_code, 201, response.text)
        with self.SessionLocal() as db:
            application = db.query(Application).one()
        self.assertEqual(application.stage, "new")
        self.assertEqual(application.screening_status, "REVIEW")
        self.assertIn("Sem triagem automática", application.screening_summary)
        self.assertEqual(self.history(application.id)[0].note, "Candidatura com conta.")


if __name__ == "__main__":
    unittest.main()

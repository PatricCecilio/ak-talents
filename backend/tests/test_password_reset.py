import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.api.routes import auth, public
from app.core.config import settings
from app.core.errors import install_error_handlers
from app.core.rate_limit import limiter
from app.core.security import create_access_token, get_password_hash, verify_password
from app.database.base import Base
from app.database.session import get_db
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.services import email_service

SAME_ANSWER = "Se houver uma conta com esse e-mail, enviamos um link para criar uma nova senha. Confira também a caixa de spam."


class PasswordResetTestCase(unittest.TestCase):
    def setUp(self) -> None:
        limiter.reset()
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        with self.SessionLocal() as db:
            self.users = {}
            for key, role, password, google in (
                ("ana", "candidate", "senha-antiga-1", None),
                ("rita", "recruiter", "senha-antiga-da-rita", None),
                ("gabi", "candidate", None, "google-sub-gabi"),
                ("off", "candidate", "senha-antiga-1", None),
                ("empresa", "company", "senha-antiga-1", None),
            ):
                user = User(
                    name=f"{key.title()} Teste",
                    email=f"{key}@example.com",
                    hashed_password=get_password_hash(password) if password else None,
                    google_sub=google,
                    role=role,
                    is_active=key != "off",
                )
                db.add(user)
                self.users[key] = user
            db.commit()

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        api = FastAPI()
        install_error_handlers(api)
        api.include_router(auth.router, prefix="/auth")

        @api.get("/me")
        def me(user: User = Depends(get_current_user)):
            return {"id": user.id}

        api.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(api)
        self.sent: list[dict] = []
        patcher = mock.patch.object(email_service, "send_email", side_effect=self._capture)
        # The service imported the function by name: patch it there too.
        patcher_service = mock.patch("app.services.password_reset_service.send_email", side_effect=self._capture)
        # The feature is on only with a Resend key (the e-mails themselves are captured above).
        patcher_key = mock.patch.object(settings, "RESEND_API_KEY", "re_teste")
        patcher.start()
        patcher_service.start()
        patcher_key.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(patcher_service.stop)
        self.addCleanup(patcher_key.stop)

    def _capture(self, to, subject, text, html):
        self.sent.append({"to": to, "subject": subject, "text": text, "html": html})
        return True

    def forgot(self, email: str):
        return self.client.post("/auth/password/forgot", json={"email": email})

    def link_token(self, index: int = -1) -> str:
        text = self.sent[index]["text"]
        return text.split("#token=")[1].split()[0]

    def test_same_answer_whether_or_not_the_account_exists(self) -> None:
        for email in ("ana@example.com", "ninguem@example.com", "off@example.com", "empresa@example.com"):
            response = self.forgot(email)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"message": SAME_ANSWER})
        # Only the active candidate got an e-mail (no account, deactivated account, closed company portal: nothing).
        self.assertEqual([mail["to"] for mail in self.sent], ["ana@example.com"])
        mail = self.sent[0]
        self.assertEqual(mail["subject"], "Crie uma nova senha · AK Talent")
        self.assertIn(f"{settings.FRONTEND_URL}/redefinir-senha#token=", mail["text"])
        self.assertIn("vale por 30 minutos", mail["text"])
        with self.SessionLocal() as db:
            row = db.query(PasswordResetToken).one()
            # Only the hash is stored, never the token itself.
            self.assertNotEqual(row.token_hash, self.link_token())
            self.assertEqual(len(row.token_hash), 64)

    def test_link_sets_the_password_once_and_closes_old_sessions(self) -> None:
        old_session = create_access_token(self.users["ana"].id)
        self.assertEqual(self.client.get("/me", headers={"Authorization": f"Bearer {old_session}"}).status_code, 200)
        self.forgot("ANA@example.com ")
        token = self.link_token()
        response = self.client.post("/auth/password/reset", json={"token": token, "password": "senha-nova-123"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"message": "Senha alterada. Entre com a nova senha.", "login_path": "/entrar/candidato"})
        with self.SessionLocal() as db:
            self.assertTrue(verify_password("senha-nova-123", db.get(User, self.users["ana"].id).hashed_password))
        self.assertEqual(self.client.get("/me", headers={"Authorization": f"Bearer {old_session}"}).status_code, 401)
        self.assertEqual(self.sent[-1]["subject"], "Sua senha foi alterada · AK Talent")
        # The same link does not work twice.
        again = self.client.post("/auth/password/reset", json={"token": token, "password": "outra-senha-123"})
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["detail"], 'Este link não vale mais. Peça um novo em "Esqueci minha senha".')
        # The new password logs in; a session opened afterwards works.
        login = self.client.post("/auth/login", json={"email": "ana@example.com", "password": "senha-nova-123"})
        self.assertEqual(login.status_code, 200)

    def test_expired_and_replaced_links_are_refused(self) -> None:
        self.forgot("ana@example.com")
        first = self.link_token()
        self.forgot("ana@example.com")
        second = self.link_token()
        self.assertEqual(self.client.post("/auth/password/reset", json={"token": first, "password": "senha-nova-123"}).status_code, 400)
        with self.SessionLocal() as db:
            for row in db.query(PasswordResetToken).filter(PasswordResetToken.used_at.is_(None)).all():
                row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        self.assertEqual(self.client.post("/auth/password/reset", json={"token": second, "password": "senha-nova-123"}).status_code, 400)
        self.assertEqual(self.client.post("/auth/password/reset", json={"token": "x" * 43, "password": "senha-nova-123"}).status_code, 400)

    def test_at_most_three_e_mails_per_account_per_hour(self) -> None:
        for _ in range(4):
            self.assertEqual(self.forgot("ana@example.com").json(), {"message": SAME_ANSWER})
        self.assertEqual(len(self.sent), 3)

    def test_per_ip_limit(self) -> None:
        for _ in range(5):
            self.forgot("ninguem@example.com")
        self.assertEqual(self.forgot("ninguem@example.com").status_code, 429)

    def test_google_only_account_gets_guidance_and_no_link(self) -> None:
        self.assertEqual(self.forgot("gabi@example.com").json(), {"message": SAME_ANSWER})
        mail = self.sent[0]
        self.assertEqual(mail["subject"], "Sua conta AK Talent entra com o Google")
        self.assertIn("Continuar com Google", mail["text"])
        self.assertNotIn("#token=", mail["text"])
        with self.SessionLocal() as db:
            self.assertIsNone(db.query(PasswordResetToken).one().token_hash)

    def test_team_passwords_keep_the_team_minimum_and_go_back_to_their_login(self) -> None:
        self.forgot("rita@example.com")
        token = self.link_token()
        short = self.client.post("/auth/password/reset", json={"token": token, "password": "curta-1234"})
        self.assertEqual(short.status_code, 422)
        self.assertEqual(short.json()["detail"], "A senha precisa ter pelo menos 12 caracteres.")
        done = self.client.post("/auth/password/reset", json={"token": token, "password": "senha-bem-longa-1"})
        self.assertEqual(done.json()["login_path"], "/recrutamento")

    def test_without_resend_key_the_feature_is_off_with_a_clear_message(self) -> None:
        with mock.patch.object(settings, "RESEND_API_KEY", " "):
            for email in ("ana@example.com", "ninguem@example.com"):
                response = self.forgot(email)
                # Same answer for every e-mail (nothing about the account), never a 500 or a promise of an e-mail.
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.json()["detail"],
                    "A recuperação de senha por e-mail ainda não está disponível. Fale com a AK Talent para recuperar o acesso.",
                )
        self.assertEqual(self.sent, [])
        with self.SessionLocal() as db:
            self.assertEqual(db.query(PasswordResetToken).count(), 0)

    def test_candidate_minimum_is_eight(self) -> None:
        self.forgot("ana@example.com")
        response = self.client.post("/auth/password/reset", json={"token": self.link_token(), "password": "1234567"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "A senha precisa ter pelo menos 8 caracteres.")


class PublicFeaturesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        api = FastAPI()
        api.include_router(public.router, prefix="/public")
        self.client = TestClient(api)

    def test_features_follow_the_variables(self) -> None:
        with mock.patch.multiple(settings, RESEND_API_KEY="", STORAGE_ACCESS_KEY_ID=""):
            response = self.client.get("/public/features")
            self.assertEqual(response.json(), {"password_reset": False, "resume_upload": False, "screening": False})
            self.assertEqual(response.headers["cache-control"], "public, max-age=60")
        with mock.patch.multiple(
            settings,
            RESEND_API_KEY="re_x",
            STORAGE_ENDPOINT_URL="https://x.r2.cloudflarestorage.com",
            STORAGE_BUCKET="b",
            STORAGE_ACCESS_KEY_ID="k",
            STORAGE_SECRET_ACCESS_KEY="s",
        ):
            self.assertEqual(self.client.get("/public/features").json(), {"password_reset": True, "resume_upload": True, "screening": False})
        with mock.patch.object(settings, "SCREENING_QUESTIONS_ENABLED", True):
            self.assertTrue(self.client.get("/public/features").json()["screening"])


class EmailServiceTestCase(unittest.TestCase):
    def test_without_key_nothing_is_sent(self) -> None:
        with mock.patch.object(settings, "RESEND_API_KEY", ""), mock.patch("app.services.email_service.requests.post") as post:
            self.assertFalse(email_service.send_email("a@example.com", "Assunto", "texto", "<p>texto</p>"))
            post.assert_not_called()

    def test_resend_payload_with_sender_and_reply_to(self) -> None:
        response = mock.Mock(status_code=200)
        with (
            mock.patch.object(settings, "RESEND_API_KEY", "re_teste"),
            mock.patch.object(settings, "EMAIL_REPLY_TO", "contato@aktalent.com.br"),
            mock.patch("app.services.email_service.requests.post", return_value=response) as post,
        ):
            self.assertTrue(email_service.send_email("a@example.com", "Assunto", "texto", "<p>texto</p>"))
        url = post.call_args.args[0]
        payload = post.call_args.kwargs["json"]
        self.assertEqual(url, "https://api.resend.com/emails")
        self.assertEqual(payload["from"], "AK Talent <nao-responda@aktalent.com.br>")
        self.assertEqual(payload["reply_to"], "contato@aktalent.com.br")
        self.assertEqual(payload["to"], ["a@example.com"])
        self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer re_teste"})


if __name__ == "__main__":
    unittest.main()

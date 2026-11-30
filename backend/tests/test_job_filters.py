import importlib.util
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.api.routes import jobs
from app.core.errors import install_error_handlers
from app.database.base import Base
from app.database.session import get_db
from app.models.company import Company
from app.models.job import Job
from app.models.user import User
from app.services.job_service import _today

BASIC_JOB = {"title": "Atendente de loja", "description": "Atender clientes no balcão e operar o caixa.", "work_mode": "onsite"}
FILTER_FIELDS = {"city": " Campinas ", "state": "sp", "area": "varejo", "level": "auxiliar", "workload": "escala", "pcd": True, "contract_type": "apprentice"}


def migration_module():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0022_job_filters.py"
    spec = importlib.util.spec_from_file_location("migration_0022", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class JobFiltersTestCase(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        with self.SessionLocal() as db:
            self.user = User(name="Ana", email="ana@example.com", hashed_password="x", role="company", is_active=True)
            db.add(self.user)
            db.flush()
            db.add(Company(user_id=self.user.id, company_name="Mercado Bom Preço", status="approved"))
            db.commit()

        def override_get_db():
            with self.SessionLocal() as db:
                yield db

        app = FastAPI()
        install_error_handlers(app)
        app.include_router(jobs.router, prefix="/jobs")
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def create(self, **fields) -> str:
        response = self.client.post("/jobs", json={**BASIC_JOB, **fields})
        self.assertEqual(response.status_code, 201, response.text)
        slug = response.json()["slug"]
        with self.SessionLocal() as db:
            db.query(Job).filter(Job.slug == slug).update({"status": "approved"})
            db.commit()
        return slug

    def test_new_fields_are_saved_and_public_and_location_follows_city(self) -> None:
        slug = self.create(**FILTER_FIELDS, location="qualquer coisa")
        public = self.client.get(f"/jobs/{slug}").json()
        self.assertEqual(
            {field: public[field] for field in ("city", "state", "area", "level", "workload", "pcd", "contract_type", "location")},
            {"city": "Campinas", "state": "SP", "area": "varejo", "level": "auxiliar", "workload": "escala", "pcd": True, "contract_type": "apprentice", "location": "Campinas - SP"},
        )
        self.assertIn("published_at", public)
        # AK recruits confidentially unless the job shows the company.
        self.assertIsNone(public["company_name"])
        with self.SessionLocal() as db:
            db.query(Job).filter(Job.slug == slug).update({"show_company_to_candidates": True})
            db.commit()
        self.assertEqual(self.client.get(f"/jobs/{slug}").json()["company_name"], "Mercado Bom Preço")

    def test_fields_are_optional_and_checked(self) -> None:
        public = self.client.get(f"/jobs/{self.create(location='Curitiba, PR')}").json()
        self.assertEqual((public["city"], public["state"], public["area"], public["pcd"], public["valid_through"]), (None, None, None, False, None))
        self.assertEqual(public["location"], "Curitiba, PR")
        for bad in ({"state": "XX"}, {"area": "astronauta"}, {"level": "ceo"}, {"workload": "24x7"}, {"contract_type": "freela"}):
            self.assertEqual(self.client.post("/jobs", json={**BASIC_JOB, **bad}).status_code, 422, bad)

    def test_a_job_past_its_last_day_leaves_the_site(self) -> None:
        today = _today()
        yesterday = self.create(title="Vaga vencida", valid_through=(today - timedelta(days=1)).isoformat())
        last_day = self.create(title="Vaga último dia", valid_through=today.isoformat())
        open_job = self.create(title="Vaga sem prazo")
        listed = {job["slug"] for job in self.client.get("/jobs").json()}
        self.assertEqual(listed, {last_day, open_job})
        self.assertEqual(self.client.get(f"/jobs/{yesterday}").status_code, 404)
        self.assertEqual(self.client.get(f"/jobs/{last_day}").json()["valid_through"], today.isoformat())
        self.assertIsInstance(today, date)

    def test_migration_reads_city_and_state_from_the_location_text(self) -> None:
        split = migration_module().split_location
        cases = {
            "Campinas - SP": ("Campinas", "SP"),
            "Curitiba, PR": ("Curitiba", "PR"),
            "São José dos Campos/sp": ("São José dos Campos", "SP"),
            "Belo  Horizonte – MG": ("Belo Horizonte", "MG"),
            "Remoto": None,
            "Campinas - XX": None,
            "Centro, Campinas - SP": None,
            "": None,
            None: None,
        }
        for location, expected in cases.items():
            self.assertEqual(split(location), expected, location)

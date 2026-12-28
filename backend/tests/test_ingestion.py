from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.connectors.csv_import.connector import CsvConnector
from app.core.db import SessionLocal
from app.ingestion.jobs import enqueue_ingestion, run_ingestion_job
from app.ingestion.pipeline import ingest_record
from app.main import app
from app.models.company import Company
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.user import User
from app.workers.runner import claim_next_job, process_job

FIXTURE = Path(__file__).parent / "fixtures" / "sample_companies.csv"
client = TestClient(app)


def _csv_source(db):
    source = db.scalar(select(DataSource).where(DataSource.name == "csv"))
    assert source is not None
    return source


def test_csv_ingest_is_idempotent() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        connector, _ = CsvConnector.from_bytes(
            FIXTURE.read_bytes(), filename="sample_companies.csv"
        )
        for record in connector._records.values():
            ingest_record(db, source, record, connector.normalize(record))
        db.commit()
        mid = db.scalar(select(func.count()).select_from(CompanySourceRecord)) or 0
        company_count = db.scalar(select(func.count()).select_from(Company)) or 0
        for record in connector._records.values():
            ingest_record(db, source, record, connector.normalize(record))
        db.commit()
        after = db.scalar(select(func.count()).select_from(CompanySourceRecord)) or 0
        after_companies = db.scalar(select(func.count()).select_from(Company)) or 0
        assert mid >= 3
        assert after == mid
        assert after_companies == company_count
    finally:
        db.close()


def test_worker_runs_csv_job() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        job = enqueue_ingestion(
            db,
            source,
            "csv_import",
            {
                "filename": "sample_companies.csv",
                "csv_text": FIXTURE.read_text(),
            },
            None,
        )
        run_ingestion_job(db, job.id)
        db.refresh(job)
        assert job.status == "completed"
        assert job.records_processed == 3
        company = db.scalar(select(Company).where(Company.canonical_name == "Paystack"))
        assert company is not None
        assert company.primary_domain == "paystack.com"
    finally:
        db.close()


def _admin_token() -> str:
    db = SessionLocal()
    try:
        admin = db.scalar(select(User).where(User.role == "admin"))
    finally:
        db.close()

    email = f"admin-{uuid4().hex}@example.com"
    password = "correct-horse"
    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    token = created.json()["access_token"]
    if admin is None and created.json()["user"]["role"] == "admin":
        return token

    # Existing databases already have users, so promote this account for the test.
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = "admin"
        db.commit()
    finally:
        db.close()
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    return logged_in.json()["access_token"]


def test_company_search_and_profile() -> None:
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    db = SessionLocal()
    try:
        source = _csv_source(db)
        job = enqueue_ingestion(
            db,
            source,
            "csv_import",
            {
                "filename": "sample_companies.csv",
                "csv_text": FIXTURE.read_text(),
            },
            None,
        )
        run_ingestion_job(db, job.id)
    finally:
        db.close()

    listed = client.get("/api/v1/companies", params={"q": "paystack"}, headers=headers)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert any(item["canonical_name"] == "Paystack" for item in items)
    company_id = next(item["id"] for item in items if item["canonical_name"] == "Paystack")

    profile = client.get(f"/api/v1/companies/{company_id}", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["primary_domain"] == "paystack.com"

    sources = client.get(f"/api/v1/companies/{company_id}/sources", headers=headers)
    assert sources.status_code == 200
    assert sources.json()[0]["source_name"] == "csv"


def test_admin_can_queue_csv_and_worker_claim() -> None:
    token = _admin_token()
    response = client.post(
        "/api/v1/admin/ingestion/csv",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("sample_companies.csv", FIXTURE.read_bytes(), "text/csv")},
    )
    assert response.status_code == 201
    job_id = response.json()["id"]

    claimed = claim_next_job()
    assert claimed is not None
    process_job(claimed)

    detail = client.get(
        f"/api/v1/admin/ingestion/jobs/{job_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.connectors.base.http import HttpError
from app.connectors.base.schemas import NormalizedCompany, RawRecord
from app.connectors.csv_import.connector import CsvConnector
from app.connectors.github.connector import GitHubConnector
from app.connectors.wikidata.connector import WikidataConnector
from app.core.db import SessionLocal
from app.ingestion.cursors import get_cursor, set_cursor
from app.ingestion.jobs import enqueue_ingestion, run_ingestion_job
from app.ingestion.pipeline import ingest_record
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.company import Company
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.user import User
from app.workers.runner import process_job, recover_stale_jobs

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


def test_same_name_and_country_does_not_merge() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        first = ingest_record(
            db,
            source,
            RawRecord(external_id="dup-a", payload={"id": "dup-a"}),
            NormalizedCompany(
                external_id="dup-a",
                name="Acme Robotics",
                normalized_name="acme robotics",
                country_code="GB",
                identifiers={"csv": "dup-a"},
            ),
        )
        second = ingest_record(
            db,
            source,
            RawRecord(external_id="dup-b", payload={"id": "dup-b"}),
            NormalizedCompany(
                external_id="dup-b",
                name="Acme Robotics",
                normalized_name="acme robotics",
                country_code="GB",
                identifiers={"csv": "dup-b"},
            ),
        )
        db.commit()
        assert first.id != second.id
        candidate = db.scalar(
            select(DuplicateCandidate).where(
                DuplicateCandidate.reason == "name_and_country",
                DuplicateCandidate.left_company_id.in_((first.id, second.id)),
                DuplicateCandidate.right_company_id.in_((first.id, second.id)),
            )
        )
        assert candidate is not None
        assert candidate.status == "pending"
        assert {candidate.left_company_id, candidate.right_company_id} == {first.id, second.id}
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
    body = profile.json()
    assert body["primary_domain"] == "paystack.com"
    assert any(item["alias"] == "Paystack Payments" for item in body["aliases"])
    assert any(item["product_name"] == "Payments API" for item in body["products"])
    assert any(item["technology_name"] == "REST" for item in body["technologies"])

    by_product = client.get(
        "/api/v1/companies",
        params={"product": "Payments API"},
        headers=headers,
    )
    assert by_product.status_code == 200
    assert any(item["canonical_name"] == "Paystack" for item in by_product.json()["items"])

    by_alias = client.get("/api/v1/companies", params={"q": "Paystack Payments"}, headers=headers)
    assert by_alias.status_code == 200
    assert any(item["canonical_name"] == "Paystack" for item in by_alias.json()["items"])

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

    db = SessionLocal()
    try:
        claimed = db.scalar(
            select(BackgroundJob).where(
                BackgroundJob.payload["ingestion_job_id"].astext == job_id
            )
        )
        assert claimed is not None
        claimed.status = "running"
        db.commit()
        db.refresh(claimed)
        db.expunge(claimed)
    finally:
        db.close()
    process_job(claimed)

    detail = client.get(
        f"/api/v1/admin/ingestion/jobs/{job_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"


def test_wikidata_job_advances_seed_cursor(monkeypatch) -> None:
    async def fake_discover(self, limit: int = 25, offset: int = 0) -> tuple[list[str], str]:
        assert offset == 40
        return [f"Q{offset + index}" for index in range(3)], "sparql"

    async def fake_fetch_many(self, ids: list[str]) -> list[RawRecord]:
        return [
            RawRecord(
                external_id=qid,
                payload={"entities": {qid: {"labels": {"en": {"value": qid}}}}},
                extras={
                    "instance_of": ["Q4830453"],
                    "industry_labels": ["software"],
                },
            )
            for qid in ids
        ]

    monkeypatch.setattr(WikidataConnector, "discover_seed_ids", fake_discover)
    monkeypatch.setattr(WikidataConnector, "fetch_many", fake_fetch_many)

    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "wikidata"))
        assert source is not None
        set_cursor(db, "wikidata", "seed_offset", "40")
        db.commit()
        job = enqueue_ingestion(db, source, "seed", {"limit": 3}, None)
        run_ingestion_job(db, job.id)
        db.refresh(job)
        assert job.status == "completed"
        assert job.records_processed == 3
        assert get_cursor(db, "wikidata", "seed_offset") == "43"
    finally:
        db.close()


def test_github_job_ingests_supplied_org(monkeypatch) -> None:
    payload = {
        "organisation": {
            "login": "github",
            "name": "GitHub",
            "blog": "https://github.com/about",
            "description": "How people build software.",
        },
        "topics": {"names": ["git"]},
    }

    async def fake_fetch(self, external_id: str) -> RawRecord:
        return RawRecord(external_id="github", payload=payload)

    monkeypatch.setattr(GitHubConnector, "fetch", fake_fetch)
    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "github"))
        assert source is not None
        job = enqueue_ingestion(db, source, "seed", {"orgs": ["github"]}, None)
        run_ingestion_job(db, job.id)
        db.refresh(job)
        assert job.status == "completed"
        assert job.records_processed == 1
        company = db.scalar(select(Company).where(Company.canonical_name == "GitHub"))
        assert company is not None
        assert company.country_code is None
    finally:
        db.close()


def test_companies_house_queue_requires_api_key() -> None:
    token = _admin_token()
    response = client.post(
        "/api/v1/admin/ingestion/jobs",
        headers={"Authorization": f"Bearer {token}"},
        json={"source": "companies_house", "job_type": "seed", "limit": 5},
    )
    assert response.status_code == 400
    assert "COMPANIES_HOUSE_API_KEY" in response.json()["detail"]


def test_admin_can_reject_and_accept_duplicates() -> None:
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        source = _csv_source(db)
        first = ingest_record(
            db,
            source,
            RawRecord(external_id=f"review-a-{suffix}", payload={"id": f"a-{suffix}"}),
            NormalizedCompany(
                external_id=f"review-a-{suffix}",
                name=f"Helios Labs {suffix}",
                normalized_name=f"helios labs {suffix}",
                country_code="GB",
                description="kept description",
                identifiers={"csv": f"review-a-{suffix}"},
            ),
        )
        second = ingest_record(
            db,
            source,
            RawRecord(external_id=f"review-b-{suffix}", payload={"id": f"b-{suffix}"}),
            NormalizedCompany(
                external_id=f"review-b-{suffix}",
                name=f"Helios Labs {suffix}",
                normalized_name=f"helios labs {suffix}",
                country_code="GB",
                website_url="https://helios.example",
                identifiers={"csv": f"review-b-{suffix}"},
            ),
        )
        db.commit()
        candidate = db.scalar(
            select(DuplicateCandidate).where(
                DuplicateCandidate.reason == "name_and_country",
                DuplicateCandidate.left_company_id.in_((first.id, second.id)),
                DuplicateCandidate.right_company_id.in_((first.id, second.id)),
            )
        )
        assert candidate is not None
        candidate_id = str(candidate.id)
        keep_id = str(first.id)
        drop_id = str(second.id)
    finally:
        db.close()

    listed = client.get("/api/v1/admin/duplicates", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == candidate_id for item in listed.json())

    rejected = client.post(
        f"/api/v1/admin/duplicates/{candidate_id}/reject",
        headers=headers,
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    still_two = client.get(
        "/api/v1/companies",
        params={"q": f"Helios Labs {suffix}"},
        headers=headers,
    )
    assert still_two.status_code == 200
    assert still_two.json()["total"] == 2

    db = SessionLocal()
    try:
        source = _csv_source(db)
        third = ingest_record(
            db,
            source,
            RawRecord(external_id=f"review-c-{suffix}", payload={"id": f"c-{suffix}"}),
            NormalizedCompany(
                external_id=f"review-c-{suffix}",
                name=f"Helios Labs {suffix}",
                normalized_name=f"helios labs {suffix}",
                country_code="GB",
                identifiers={"csv": f"review-c-{suffix}"},
            ),
        )
        db.commit()
        pending = db.scalar(
            select(DuplicateCandidate).where(
                DuplicateCandidate.status == "pending",
                DuplicateCandidate.left_company_id.in_((first.id, third.id)),
                DuplicateCandidate.right_company_id.in_((first.id, third.id)),
            )
        )
        assert pending is not None
        pending_id = str(pending.id)
    finally:
        db.close()

    accepted = client.post(
        f"/api/v1/admin/duplicates/{pending_id}/accept",
        headers=headers,
        json={"keep_company_id": keep_id},
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    after = client.get(
        "/api/v1/companies",
        params={"q": f"Helios Labs {suffix}"},
        headers=headers,
    )
    names = [item["canonical_name"] for item in after.json()["items"]]
    assert names.count(f"Helios Labs {suffix}") >= 1
    profile = client.get(f"/api/v1/companies/{keep_id}", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["description"] == "kept description"

    dropped = client.get(f"/api/v1/companies/{drop_id}", headers=headers)
    assert dropped.status_code == 200


def test_retryable_http_error_requeues_job(monkeypatch) -> None:
    def boom(db, job, source, payload) -> None:
        raise HttpError("rate limited", status_code=429)

    monkeypatch.setattr("app.ingestion.jobs._run_wikidata", boom)
    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "wikidata"))
        assert source is not None
        job = enqueue_ingestion(db, source, "seed", {"qids": ["Q312"]}, None)
        try:
            run_ingestion_job(db, job.id)
            raise AssertionError("expected HttpError")
        except HttpError:
            pass
        db.refresh(job)
        assert job.status == "queued"
        assert job.retry_count == 1
        background = db.scalar(
            select(BackgroundJob).where(
                BackgroundJob.payload["ingestion_job_id"].astext == str(job.id)
            )
        )
        assert background is not None
        assert background.status == "queued"
        assert background.available_at > datetime.now(UTC)
    finally:
        db.close()


def test_stale_running_job_is_requeued() -> None:
    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "wikidata"))
        assert source is not None
        job = enqueue_ingestion(db, source, "seed", {"qids": ["Q312"]}, None)
        job.status = "running"
        job.started_at = datetime.now(UTC) - timedelta(hours=1)
        background = db.scalar(
            select(BackgroundJob).where(
                BackgroundJob.payload["ingestion_job_id"].astext == str(job.id)
            )
        )
        assert background is not None
        background.status = "running"
        background.locked_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
        recovered = recover_stale_jobs()
        assert recovered >= 1
        db.refresh(job)
        db.refresh(background)
        assert job.status == "queued"
        assert background.status == "queued"
    finally:
        db.close()


def test_admin_metrics_and_retry_endpoint() -> None:
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    metrics = client.get("/api/v1/admin/metrics", headers=headers)
    assert metrics.status_code == 200
    body = metrics.json()
    assert "companies_total" in body
    assert "note" in body
    assert "not a census" in body["note"].lower()

    db = SessionLocal()
    try:
        source = _csv_source(db)
        job = enqueue_ingestion(db, source, "csv_import", {"csv_text": "bad"}, None)
        job.status = "failed"
        job.error_summary = "boom"
        db.commit()
        job_id = str(job.id)
    finally:
        db.close()

    retried = client.post(
        f"/api/v1/admin/ingestion/jobs/{job_id}/retry",
        headers=headers,
    )
    assert retried.status_code == 200
    assert retried.json()["status"] == "queued"

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.connectors.gleif.connector import GleifConnector
from app.core.db import SessionLocal
from app.ingestion.source_files import SourceFileUnavailable
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.company import Company
from app.models.company_identifier import CompanyIdentifier
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.user import User
from app.workers.runner import process_job

FIXTURE = Path(__file__).parent / "fixtures" / "gleif_golden_copy_sample.csv"
client = TestClient(app)


def _admin_token() -> str:
    email = f"gleif-{uuid4().hex}@example.com"
    password = "correct-horse"
    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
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


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_admin_token()}"}


def _copy_fixture(tmp_path: Path) -> tuple[Path, str]:
    prefix = uuid4().hex[:7].upper()
    path = tmp_path / f"golden-{prefix}.csv"
    path.write_text(FIXTURE.read_text().replace("5493001", prefix))
    return path, f"{prefix}US00000000008"


def _register(headers: dict[str, str], path: Path) -> dict:
    response = client.post(
        "/api/v1/admin/discovery/gleif/versions",
        headers=headers,
        json={"local_path": str(path), "version_label": path.stem},
    )
    assert response.status_code in {200, 201}, response.text
    return response.json()


def _start_run(
    headers: dict[str, str],
    version_id: str,
    *,
    max_records: int = 20,
    page_size: int = 50,
    regional_targets: dict[str, int] | None = None,
) -> dict:
    body = {
        "source": "gleif",
        "entity_class": "legal_entity",
        "golden_copy_version_id": version_id,
        "max_records": max_records,
        "page_size": page_size,
        "regional_targets": regional_targets
        or {
            "africa": 20,
            "americas": 20,
            "europe": 20,
            "asia_pacific": 20,
            "other": 20,
        },
    }
    created = client.post("/api/v1/admin/discovery/runs", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


def _next_queued_job(run_id: str):
    db = SessionLocal()
    try:
        job = db.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.payload["discovery_run_id"].astext == run_id,
                BackgroundJob.status == "queued",
            )
            .order_by(BackgroundJob.created_at)
        )
        if job is None:
            return None
        job.status = "running"
        db.commit()
        db.refresh(job)
        db.expunge(job)
        return job
    finally:
        db.close()


def _drain_run(run_id: str, max_steps: int = 40) -> None:
    for _ in range(max_steps):
        job = _next_queued_job(run_id)
        if job is None:
            return
        process_job(job)
    raise AssertionError(f"run {run_id} did not drain in {max_steps} steps")


def _cancel_leftovers() -> None:
    db = SessionLocal()
    try:
        leftovers = db.scalars(
            select(BackgroundJob).where(BackgroundJob.status == "queued")
        ).all()
        for leftover in leftovers:
            leftover.status = "cancelled"
        db.commit()
    finally:
        db.close()


def test_gleif_normalize_uses_jurisdiction_prefix() -> None:
    connector = GleifConnector()
    record = connector.row_to_raw(
        {
            "LEI": "5493001US00000000008",
            "Entity.LegalName": "Delaware Holdings LLC",
            "Entity.LegalJurisdiction": "US-DE",
            "Entity.LegalAddress.Country": "US",
            "Entity.LegalAddress.City": "Wilmington",
            "Entity.EntityStatus": "ACTIVE",
            "Entity.EntityCreationDate": "2001-02-14",
        }
    )
    normalized = connector.normalize(record)
    assert normalized.country_code == "US"
    assert normalized.entity_type == "legal_entity"
    assert normalized.identifiers["lei"] == "5493001US00000000008"
    assert normalized.headquarters_location == "Wilmington, US"
    assert normalized.founded_year == 2001


def test_gleif_fetch_does_not_use_live_api() -> None:
    with pytest.raises(RuntimeError, match="not the live API"):
        asyncio.run(GleifConnector().fetch("5493001US00000000008"))


def test_gleif_run_requires_legal_entity_and_pin() -> None:
    headers = _headers()
    missing_pin = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "gleif",
            "entity_class": "legal_entity",
            "max_records": 5,
        },
    )
    assert missing_pin.status_code == 400
    wrong_class = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "gleif",
            "entity_class": "operating_company",
            "max_records": 5,
            "golden_copy_version_id": str(uuid4()),
        },
    )
    assert wrong_class.status_code == 400


def test_gleif_pin_checksum_rejects_changed_file(tmp_path: Path) -> None:
    headers = _headers()
    path, _ = _copy_fixture(tmp_path)
    version = _register(headers, path)
    run = _start_run(
        headers,
        version["id"],
        max_records=10,
        page_size=3,
        regional_targets={
            "africa": 10,
            "americas": 10,
            "europe": 10,
            "asia_pacific": 10,
            "other": 10,
        },
    )
    job = _next_queued_job(run["id"])
    assert job is not None
    process_job(job)
    first = client.get(f"/api/v1/admin/discovery/runs/{run['id']}", headers=headers)
    assert first.json()["staged"] == 3
    assert first.json()["status"] == "queued"

    path.write_text(path.read_text() + "\n# mutated\n")
    next_job = _next_queued_job(run["id"])
    assert next_job is not None
    with pytest.raises(SourceFileUnavailable):
        process_job(next_job)
    failed = client.get(f"/api/v1/admin/discovery/runs/{run['id']}", headers=headers)
    assert failed.json()["status"] == "failed"
    _cancel_leftovers()


def test_gleif_quotas_redistribute_unused_african_target(tmp_path: Path) -> None:
    headers = _headers()
    path, _ = _copy_fixture(tmp_path)
    version = _register(headers, path)
    run = _start_run(
        headers,
        version["id"],
        max_records=12,
        page_size=50,
        regional_targets={
            "africa": 20,
            "americas": 1,
            "europe": 1,
            "asia_pacific": 1,
            "other": 1,
        },
    )
    _drain_run(run["id"])
    body = client.get(f"/api/v1/admin/discovery/runs/{run['id']}", headers=headers).json()
    assert body["status"] == "completed"
    assert body["staged"] == 12
    skip_reasons = body["result_counts"]["skip_reasons"]
    assert skip_reasons["ineligible"] >= 2
    by_region = body["result_counts"]["by_region"]
    assert by_region["africa"] == 7
    assert by_region["americas"] + by_region["europe"] + by_region["asia_pacific"] + by_region[
        "other"
    ] == 5
    assert sum(body["result_counts"]["quota_extras"].values()) > 0
    _cancel_leftovers()


def test_gleif_ingest_is_legal_entity_and_idempotent(tmp_path: Path, monkeypatch) -> None:
    async def boom(self, external_id: str):
        raise AssertionError("GLEIF ingest must not call fetch")

    monkeypatch.setattr(GleifConnector, "fetch", boom)
    headers = _headers()
    path, linked_lei = _copy_fixture(tmp_path)
    version = _register(headers, path)

    db = SessionLocal()
    try:
        existing = Company(
            canonical_name=f"Existing Delaware Holdings {linked_lei[-6:]}",
            normalized_name=f"existing delaware holdings {linked_lei[-6:]}",
            country_code="US",
            entity_type="operating_company",
        )
        db.add(existing)
        db.flush()
        db.add(
            CompanyIdentifier(
                company_id=existing.id,
                identifier_type="lei",
                identifier_value=linked_lei,
            )
        )
        db.commit()
        existing_id = existing.id
        companies_before = db.scalar(select(func.count()).select_from(Company)) or 0
    finally:
        db.close()

    run = _start_run(headers, version["id"], max_records=20, page_size=50)
    _drain_run(run["id"])
    staged = client.get(f"/api/v1/admin/discovery/runs/{run['id']}", headers=headers).json()
    assert staged["staged"] == 20
    assert staged["result_counts"]["existing_baseline"]["companies_total"] == companies_before

    ingest = client.post(
        f"/api/v1/admin/discovery/runs/{run['id']}/ingest",
        headers=headers,
        json={"limit": 50},
    )
    assert ingest.status_code == 200
    _drain_run(run["id"])

    after = client.get(f"/api/v1/admin/discovery/runs/{run['id']}", headers=headers).json()
    assert after["ingested"] == 20
    assert after["result_counts"]["linked_source_records"] == 1
    assert after["result_counts"]["new_canonical"] == 19
    assert after["result_counts"]["new_canonical"] + after["result_counts"][
        "linked_source_records"
    ] == after["ingested"]

    prefix = linked_lei[:7]
    db = SessionLocal()
    try:
        gleif = db.scalar(select(DataSource).where(DataSource.name == "gleif"))
        assert gleif is not None
        records = db.scalars(
            select(CompanySourceRecord).where(
                CompanySourceRecord.data_source_id == gleif.id,
                CompanySourceRecord.external_id.like(f"{prefix}%"),
            )
        ).all()
        assert len(records) == 20
        legal_ids = {
            row.company_id
            for row in records
            if row.company_id is not None and row.company_id != existing_id
        }
        legal = db.scalars(select(Company).where(Company.id.in_(legal_ids))).all()
        assert len(legal) == 19
        assert all(company.entity_type == "legal_entity" for company in legal)
        linked = db.get(Company, existing_id)
        assert linked is not None
        assert linked.entity_type == "operating_company"
        source = db.scalar(
            select(CompanySourceRecord).where(CompanySourceRecord.external_id == linked_lei)
        )
        assert source is not None
        assert source.company_id == existing_id
        companies_after = db.scalar(select(func.count()).select_from(Company)) or 0
        assert companies_after == companies_before + 19
    finally:
        db.close()

    second = _start_run(headers, version["id"], max_records=20, page_size=50)
    _drain_run(second["id"])
    replay = client.get(f"/api/v1/admin/discovery/runs/{second['id']}", headers=headers).json()
    assert replay["staged"] == 0
    assert replay["result_counts"]["skip_reasons"]["already_present"] == 20

    db = SessionLocal()
    try:
        gleif = db.scalar(select(DataSource).where(DataSource.name == "gleif"))
        assert gleif is not None
        records = db.scalar(
            select(func.count())
            .select_from(CompanySourceRecord)
            .where(
                CompanySourceRecord.data_source_id == gleif.id,
                CompanySourceRecord.external_id.like(f"{prefix}%"),
            )
        )
        assert records == 20
    finally:
        db.close()
    _cancel_leftovers()

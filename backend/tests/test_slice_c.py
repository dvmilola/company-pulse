import json
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.connectors.base.schemas import NormalizedCompany, RawRecord
from app.connectors.gleif.connector import GleifConnector
from app.connectors.sec_edgar.connector import SecEdgarConnector
from app.core.db import SessionLocal
from app.ingestion.pipeline import ingest_record
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.company import Company
from app.models.company_identifier import CompanyIdentifier
from app.models.company_relationship import CompanyRelationship
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.user import User
from app.workers.runner import process_job

client = TestClient(app)


def _admin_token() -> str:
    email = f"slicec-{uuid4().hex}@example.com"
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


def _drain_run(run_id: str, max_steps: int = 40) -> None:
    for _ in range(max_steps):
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
                return
            job.status = "running"
            db.commit()
            db.refresh(job)
            db.expunge(job)
        finally:
            db.close()
        process_job(job)
    raise AssertionError(f"run {run_id} did not drain in {max_steps} steps")


def test_parent_lei_is_a_relationship_not_a_merge() -> None:
    suffix = uuid4().hex[:6].upper()
    parent_lei = f"{suffix}PARENTLEI000001"
    child_lei = f"{suffix}CHILDLEI00000002"
    connector = GleifConnector()
    parent_row = {
        "LEI": parent_lei,
        "Entity.LegalName": "Parent Holdings Ltd",
        "Entity.LegalJurisdiction": "US-DE",
        "Entity.EntityStatus": "ACTIVE",
    }
    child_row = {
        "LEI": child_lei,
        "Entity.LegalName": "Child Operating Ltd",
        "Entity.LegalJurisdiction": "US-NY",
        "Entity.EntityStatus": "ACTIVE",
        "Entity.DirectParent.LEI": parent_lei,
        "Entity.UltimateParent.LEI": parent_lei,
    }
    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "gleif"))
        assert source is not None
        parent_record = connector.row_to_raw(parent_row)
        child_record = connector.row_to_raw(child_row)
        parent = ingest_record(db, source, parent_record, connector.normalize(parent_record))
        child = ingest_record(db, source, child_record, connector.normalize(child_record))
        db.commit()
        assert parent.id != child.id
        companies = db.scalar(
            select(func.count())
            .select_from(Company)
            .where(Company.id.in_((parent.id, child.id)))
        )
        assert companies == 2
        rel = db.scalar(
            select(CompanyRelationship).where(
                CompanyRelationship.company_id == child.id,
                CompanyRelationship.relationship_type == "direct_parent",
            )
        )
        assert rel is not None
        assert rel.related_lei == parent_lei
        assert rel.related_company_id == parent.id
        parent_ident = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.identifier_type == "lei",
                CompanyIdentifier.identifier_value == parent_lei,
            )
        )
        assert parent_ident is not None
        assert parent_ident.company_id == parent.id
    finally:
        db.close()


def test_sec_submissions_zip_ingests_operating_companies(tmp_path: Path, monkeypatch) -> None:
    async def boom(self, external_id: str):
        raise AssertionError("SEC ingest must not call fetch")

    monkeypatch.setattr(SecEdgarConnector, "fetch", boom)
    zip_path = tmp_path / "submissions.zip"
    cik_a = f"{uuid4().int % 10**10:010d}"
    cik_b = f"{(uuid4().int + 1) % 10**10:010d}"
    ticker_a = f"A{uuid4().hex[:4].upper()}"
    ticker_b = f"B{uuid4().hex[:4].upper()}"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            f"CIK{cik_a}.json",
            json.dumps(
                {
                    "cik": cik_a,
                    "name": f"Fixture Issuer {cik_a[-4:]}",
                    "tickers": [ticker_a],
                    "sic": "7372",
                    "sicDescription": "Prepackaged Software",
                    "addresses": {
                        "business": {"city": "New York", "stateOrCountry": "NY"}
                    },
                }
            ),
        )
        archive.writestr(
            f"CIK{cik_b}.json",
            json.dumps(
                {
                    "cik": cik_b,
                    "name": f"Fixture Filer {cik_b[-4:]}",
                    "tickers": [ticker_b],
                    "sicDescription": "Commercial Banks",
                    "addresses": {
                        "business": {"city": "Austin", "stateOrCountry": "TX"}
                    },
                }
            ),
        )
        archive.writestr("company_tickers.json", json.dumps({"0": {"cik_str": 1}}))

    headers = {"Authorization": f"Bearer {_admin_token()}"}
    registered = client.post(
        "/api/v1/admin/discovery/sec/versions",
        headers=headers,
        json={"local_path": str(zip_path), "version_label": zip_path.stem},
    )
    assert registered.status_code == 201, registered.text
    created = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "sec_edgar",
            "entity_class": "operating_company",
            "bulk_file_id": registered.json()["id"],
            "max_records": 10,
            "page_size": 10,
            "regional_targets": {
                "africa": 0,
                "americas": 10,
                "europe": 0,
                "asia_pacific": 0,
                "other": 0,
            },
        },
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    _drain_run(run_id)
    staged = client.get(f"/api/v1/admin/discovery/runs/{run_id}", headers=headers).json()
    assert staged["staged"] == 2
    ingest = client.post(
        f"/api/v1/admin/discovery/runs/{run_id}/ingest",
        headers=headers,
        json={"limit": 10},
    )
    assert ingest.status_code == 200
    _drain_run(run_id)
    after = client.get(f"/api/v1/admin/discovery/runs/{run_id}", headers=headers).json()
    assert after["ingested"] == 2
    assert after["result_counts"]["new_canonical"] == 2

    db = SessionLocal()
    try:
        sec = db.scalar(select(DataSource).where(DataSource.name == "sec_edgar"))
        assert sec is not None
        records = db.scalars(
            select(CompanySourceRecord).where(
                CompanySourceRecord.data_source_id == sec.id,
                CompanySourceRecord.external_id.in_((cik_a, cik_b)),
            )
        ).all()
        assert len(records) == 2
        companies = db.scalars(
            select(Company).where(Company.id.in_([row.company_id for row in records if row.company_id]))
        ).all()
        assert {company.entity_type for company in companies} == {"operating_company"}
        assert all(company.country_code == "US" for company in companies)
        assert all(company.website_url is None for company in companies)
    finally:
        db.close()


def test_sec_fetch_does_not_use_live_api() -> None:
    import asyncio

    with pytest.raises(RuntimeError, match="not a live"):
        asyncio.run(SecEdgarConnector().fetch("0000320193"))


def test_duplicate_queue_filters_by_reason() -> None:
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    suffix = uuid4().hex[:8]
    db = SessionLocal()
    try:
        source = db.scalar(select(DataSource).where(DataSource.name == "csv"))
        assert source is not None
        ingest_record(
            db,
            source,
            RawRecord(external_id=f"dup-a-{suffix}", payload={"id": "a"}),
            NormalizedCompany(
                external_id=f"dup-a-{suffix}",
                name=f"Filter Co {suffix}",
                normalized_name=f"filter co {suffix}",
                country_code="NG",
                identifiers={"csv": f"dup-a-{suffix}"},
            ),
        )
        ingest_record(
            db,
            source,
            RawRecord(external_id=f"dup-b-{suffix}", payload={"id": "b"}),
            NormalizedCompany(
                external_id=f"dup-b-{suffix}",
                name=f"Filter Co {suffix}",
                normalized_name=f"filter co {suffix}",
                country_code="NG",
                identifiers={"csv": f"dup-b-{suffix}"},
            ),
        )
        db.commit()
        pending = db.scalar(
            select(DuplicateCandidate).where(
                DuplicateCandidate.reason == "name_and_country",
                DuplicateCandidate.status == "pending",
            )
        )
        assert pending is not None
    finally:
        db.close()

    named = client.get(
        "/api/v1/admin/duplicates?status=pending&reason=name_and_country",
        headers=headers,
    )
    assert named.status_code == 200
    assert any(item["reason"] == "name_and_country" for item in named.json())
    empty = client.get(
        "/api/v1/admin/duplicates?status=pending&reason=verified_domain",
        headers=headers,
    )
    assert empty.status_code == 200
    assert all(item["reason"] == "verified_domain" for item in empty.json())

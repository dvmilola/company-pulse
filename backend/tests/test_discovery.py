from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.connectors.base.schemas import DiscoverPage
from app.connectors.wikidata.connector import WikidataConnector
from app.core.db import SessionLocal
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.user import User
from app.workers.runner import process_job

client = TestClient(app)


def _process_run_job(run_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.payload["discovery_run_id"].astext == run_id,
                BackgroundJob.status == "queued",
            )
            .order_by(BackgroundJob.created_at.desc())
        )
        assert job is not None
        job.status = "running"
        db.commit()
        db.refresh(job)
        db.expunge(job)
    finally:
        db.close()
    process_job(job)


def _admin_token() -> str:
    email = f"disc-{uuid4().hex}@example.com"
    password = "correct-horse"
    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    token = created.json()["access_token"]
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


def test_discovery_run_has_per_run_cursor(monkeypatch) -> None:
    suffix = uuid4().hex[:8]
    first_id = f"Q{suffix}10"
    second_id = f"Q{suffix}11"

    async def fake_discover(self, scope, cursor):
        after = str(cursor.get("after") or "")
        if after == first_id or after == second_id:
            return DiscoverPage(
                external_ids=[],
                next_cursor={"after": after, "mode": "sparql"},
                exhausted=True,
                mode="sparql",
            )
        return DiscoverPage(
            external_ids=[first_id, second_id],
            next_cursor={"after": second_id, "mode": "sparql"},
            exhausted=False,
            mode="sparql",
        )

    monkeypatch.setattr(WikidataConnector, "discover", fake_discover)
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "wikidata",
            "entity_class": "operating_company",
            "country_codes": ["NG"],
            "max_records": 10,
        },
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    _process_run_job(run_id)

    listed = client.get("/api/v1/admin/discovery/runs", headers=headers)
    run = next(item for item in listed.json() if item["id"] == run_id)
    assert run["staged"] == 2
    assert run["cursor_state"]["after"] == second_id
    assert run["scope"]["country_codes"] == ["NG"]

    paused = client.post(f"/api/v1/admin/discovery/runs/{run_id}/pause", headers=headers)
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    other = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "wikidata",
            "entity_class": "operating_company",
            "country_codes": ["KE"],
            "max_records": 10,
        },
    )
    assert other.status_code == 201
    other_id = other.json()["id"]
    _process_run_job(other_id)

    first = client.get(f"/api/v1/admin/discovery/runs/{run_id}", headers=headers)
    second = client.get(f"/api/v1/admin/discovery/runs/{other_id}", headers=headers)
    assert first.json()["cursor_state"]["after"] == second_id
    assert first.json()["scope"]["country_codes"] == ["NG"]
    assert second.json()["scope"]["country_codes"] == ["KE"]

    resumed = client.post(f"/api/v1/admin/discovery/runs/{run_id}/resume", headers=headers)
    assert resumed.status_code == 200
    _process_run_job(run_id)
    after_resume = client.get(f"/api/v1/admin/discovery/runs/{run_id}", headers=headers)
    assert after_resume.json()["cursor_state"].get("after")

    db = SessionLocal()
    try:
        leftovers = db.scalars(
            select(BackgroundJob).where(
                BackgroundJob.job_type == "discovery",
                BackgroundJob.status == "queued",
            )
        ).all()
        for leftover in leftovers:
            leftover.status = "cancelled"
        db.commit()
    finally:
        db.close()


def test_metrics_do_not_claim_coverage() -> None:
    token = _admin_token()
    response = client.get(
        "/api/v1/admin/metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "not a census" in body["note"].lower() or "not a coverage" in body["note"].lower()
    assert "global coverage" not in body["note"].lower()
    assert "legal entities are not classified as operating companies" in body["note"].lower()
    assert "companies_by_entity_type" in body


def test_wikidata_keyset_uses_after_not_offset(monkeypatch) -> None:
    seen = {}

    async def fake_get_json(url: str, params=None, **kwargs):
        query = (params or {}).get("query", "")
        seen["query"] = query
        assert "OFFSET" not in query
        assert "ORDER BY ?item" in query
        return {
            "results": {
                "bindings": [
                    {"item": {"value": "http://www.wikidata.org/entity/Q20"}},
                    {"item": {"value": "http://www.wikidata.org/entity/Q21"}},
                ]
            }
        }

    monkeypatch.setattr("app.connectors.wikidata.connector.get_json", fake_get_json)
    import asyncio

    page = asyncio.run(
        WikidataConnector().discover(
            {"country_codes": ["NG"]},
            {"after": "Q10", "limit": 10},
        )
    )
    assert page.mode == "sparql"
    assert page.external_ids == ["Q20", "Q21"]
    assert page.next_cursor["after"] == "Q21"
    assert "wd:Q10" in seen["query"]
    assert "wd:Q1033" in seen["query"]

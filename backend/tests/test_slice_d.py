import inspect
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.api import companies as companies_api
from app.core.db import SessionLocal
from app.ingestion.copy_insert import copy_insert_candidates
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.company import Company
from app.models.discovery_candidate import DiscoveryCandidate
from app.models.discovery_run import DiscoveryRun
from app.models.gleif_copy_lei_hash import GleifCopyLeiHash
from app.models.user import User
from app.workers.runner import process_job

FIXTURE = Path(__file__).parent / "fixtures" / "gleif_golden_copy_sample.csv"
client = TestClient(app)


def _admin_token() -> str:
    email = f"sliced-{uuid4().hex}@example.com"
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


def _rewrite(text: str, prefix: str) -> str:
    return text.replace("5493001", prefix)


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
    prior_version_id: str | None = None,
    max_records: int = 20,
    page_size: int = 50,
) -> dict:
    body = {
        "source": "gleif",
        "entity_class": "legal_entity",
        "golden_copy_version_id": version_id,
        "max_records": max_records,
        "page_size": page_size,
        "regional_targets": {
            "africa": 20,
            "americas": 20,
            "europe": 20,
            "asia_pacific": 20,
            "other": 20,
        },
    }
    if prior_version_id:
        body["prior_golden_copy_version_id"] = prior_version_id
    created = client.post("/api/v1/admin/discovery/runs", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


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


def test_gleif_run_cap_is_100k(tmp_path: Path) -> None:
    headers = _headers()
    prefix = uuid4().hex[:7].upper()
    path = tmp_path / f"cap-{prefix}.csv"
    path.write_text(_rewrite(FIXTURE.read_text(), prefix))
    version = _register(headers, path)
    created = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "gleif",
            "entity_class": "legal_entity",
            "golden_copy_version_id": version["id"],
            "max_records": 200000,
            "page_size": 50,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["max_records"] == 100000
    _cancel_leftovers()


def test_gleif_prior_pin_must_differ(tmp_path: Path) -> None:
    headers = _headers()
    prefix = uuid4().hex[:7].upper()
    path = tmp_path / f"same-{prefix}.csv"
    path.write_text(_rewrite(FIXTURE.read_text(), prefix))
    version = _register(headers, path)
    same = client.post(
        "/api/v1/admin/discovery/runs",
        headers=headers,
        json={
            "source": "gleif",
            "entity_class": "legal_entity",
            "golden_copy_version_id": version["id"],
            "prior_golden_copy_version_id": version["id"],
            "max_records": 5,
        },
    )
    assert same.status_code == 400
    assert "differ" in same.json()["detail"]


def test_copy_insert_candidates_skips_duplicates() -> None:
    prefix = f"COPY{uuid4().hex[:8].upper()}"
    db = SessionLocal()
    try:
        run = DiscoveryRun(
            source_name="gleif",
            job_type="discover",
            status="queued",
            scope={},
            cursor_state={},
            result_counts={},
            max_records=10,
        )
        db.add(run)
        db.flush()
        rows = [
            DiscoveryCandidate(
                id=uuid4(),
                run_id=run.id,
                source_name="gleif",
                external_id=f"{prefix}{index:02d}",
                country_code="NG",
                priority=1,
                status="discovered",
                payload_hash="a" * 64,
                raw_hint={"payload": {"LEI": f"{prefix}{index:02d}"}},
            )
            for index in range(3)
        ]
        first = copy_insert_candidates(db, rows)
        db.commit()
        assert first == 3
        second = copy_insert_candidates(db, rows)
        db.commit()
        assert second == 0
        stored = db.scalar(
            select(func.count())
            .select_from(DiscoveryCandidate)
            .where(DiscoveryCandidate.external_id.like(f"{prefix}%"))
        )
        assert stored == 3
        hashed = db.scalars(
            select(DiscoveryCandidate).where(DiscoveryCandidate.external_id.like(f"{prefix}%"))
        ).all()
        assert all(row.payload_hash == "a" * 64 for row in hashed)
    finally:
        db.close()


def test_gleif_delta_skips_unchanged_restages_changed_keeps_missing(
    tmp_path: Path,
) -> None:
    headers = _headers()
    prefix = uuid4().hex[:7].upper()
    original = _rewrite(FIXTURE.read_text(), prefix)
    v1_path = tmp_path / f"v1-{prefix}.csv"
    v1_path.write_text(original)
    prior = _register(headers, v1_path)

    first = _start_run(headers, prior["id"])
    _drain_run(first["id"])
    staged = client.get(f"/api/v1/admin/discovery/runs/{first['id']}", headers=headers)
    assert staged.json()["staged"] == 20

    changed_lei = f"{prefix}US00000000008"
    removed_lei = f"{prefix}JP00000000019"
    new_lei = f"{prefix}ZA00000000023"
    v2_lines = []
    for line in original.splitlines():
        if removed_lei in line:
            continue
        if "Delaware Holdings LLC" in line:
            line = line.replace("Delaware Holdings LLC", "Delaware Holdings LLC Restated")
        v2_lines.append(line)
    v2_lines.append(
        f"{new_lei},Cape Town Delta Pty,ZA,ZA,Cape Town,ZA,Cape Town,ACTIVE,ISSUED,2020-01-01"
    )
    v2_path = tmp_path / f"v2-{prefix}.csv"
    v2_path.write_text("\n".join(v2_lines) + "\n")
    current = _register(headers, v2_path)

    delta = _start_run(headers, current["id"], prior_version_id=prior["id"])
    assert delta["prior_source_file_id"] == prior["id"]
    _drain_run(delta["id"])
    body = client.get(f"/api/v1/admin/discovery/runs/{delta['id']}", headers=headers).json()
    assert body["status"] == "completed"
    assert body["result_counts"]["delta"] is True
    skip_reasons = body["result_counts"]["skip_reasons"]
    assert skip_reasons["unchanged"] == 18
    assert skip_reasons["updated"] == 1
    assert body["staged"] == 2
    assert skip_reasons.get("already_present", 0) == 0

    db = SessionLocal()
    try:
        hashes = db.scalar(
            select(func.count())
            .select_from(GleifCopyLeiHash)
            .where(GleifCopyLeiHash.version_id == prior["id"])
        )
        assert hashes == 22
        removed = db.scalar(
            select(DiscoveryCandidate).where(DiscoveryCandidate.external_id == removed_lei)
        )
        assert removed is not None
        assert removed.status != "deleted"
        changed = db.scalar(
            select(DiscoveryCandidate).where(DiscoveryCandidate.external_id == changed_lei)
        )
        assert changed is not None
        assert changed.status == "discovered"
        assert str(changed.run_id) == delta["id"]
        hint = changed.raw_hint or {}
        payload = hint.get("payload") if isinstance(hint, dict) else None
        assert isinstance(payload, dict)
        assert payload.get("Entity.LegalName") == "Delaware Holdings LLC Restated"
        added = db.scalar(
            select(DiscoveryCandidate).where(DiscoveryCandidate.external_id == new_lei)
        )
        assert added is not None
        assert added.status == "discovered"
        leis = db.scalars(
            select(DiscoveryCandidate.external_id).where(
                DiscoveryCandidate.external_id.like(f"{prefix}%")
            )
        ).all()
        assert removed_lei in leis
        assert new_lei in leis
        assert len(leis) == 21
    finally:
        db.close()
    _cancel_leftovers()


def test_skip_locked_claims_different_jobs() -> None:
    db = SessionLocal()
    try:
        first = BackgroundJob(
            job_type="discovery",
            payload={"slice_d": f"a-{uuid4().hex}"},
            status="queued",
            available_at=datetime.now(UTC),
        )
        second = BackgroundJob(
            job_type="discovery",
            payload={"slice_d": f"b-{uuid4().hex}"},
            status="queued",
            available_at=datetime.now(UTC),
        )
        db.add_all([first, second])
        db.commit()
        ids = {first.id, second.id}
    finally:
        db.close()

    session_a = SessionLocal()
    session_b = SessionLocal()
    try:
        claimed_a = session_a.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.status == "queued",
                BackgroundJob.id.in_(ids),
            )
            .order_by(BackgroundJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        claimed_b = session_b.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.status == "queued",
                BackgroundJob.id.in_(ids),
            )
            .order_by(BackgroundJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        assert claimed_a is not None
        assert claimed_b is not None
        assert claimed_a.id != claimed_b.id
        assert {claimed_a.id, claimed_b.id} == ids
    finally:
        session_a.rollback()
        session_b.rollback()
        session_a.close()
        session_b.close()
        cleanup = SessionLocal()
        try:
            leftover = cleanup.scalars(
                select(BackgroundJob).where(BackgroundJob.id.in_(ids))
            ).all()
            for job in leftover:
                job.status = "cancelled"
            cleanup.commit()
        finally:
            cleanup.close()


def test_search_stays_ilike_on_imported_records() -> None:
    source = inspect.getsource(companies_api._search_companies)
    assert ".ilike(" in source
    assert "similarity(" not in source
    assert "ts_rank" not in source
    token = uuid4().hex[:10]
    db = SessionLocal()
    try:
        company = Company(
            canonical_name=f"Imported {token} Holdings",
            normalized_name=f"imported {token} holdings",
            country_code="NG",
            entity_type="legal_entity",
        )
        db.add(company)
        db.commit()
        company_id = company.id
    finally:
        db.close()

    headers = _headers()
    listed = client.get("/api/v1/companies", params={"q": token}, headers=headers)
    assert listed.status_code == 200
    ids = {item["id"] for item in listed.json()["items"]}
    assert str(company_id) in ids

    db = SessionLocal()
    try:
        indexes = db.execute(
            text(
                "SELECT indexname FROM pg_indexes "
                "WHERE tablename IN ('companies', 'company_aliases') "
                "AND indexname LIKE '%trgm%'"
            )
        ).scalars().all()
        assert "ix_companies_normalized_name_trgm" in indexes
        assert "ix_companies_canonical_name_trgm" in indexes
        assert "ix_company_aliases_normalized_trgm" in indexes
    finally:
        db.close()

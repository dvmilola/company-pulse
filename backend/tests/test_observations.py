from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.connectors.base.schemas import NormalizedCompany, RawRecord
from app.core.db import SessionLocal
from app.ingestion.pipeline import ingest_record
from app.models.company import Company
from app.models.company_field_fact import CompanyFieldFact
from app.models.company_identifier import CompanyIdentifier
from app.models.company_source_observation import CompanySourceObservation
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource


def _csv_source(db):
    source = db.scalar(select(DataSource).where(DataSource.name == "csv"))
    assert source is not None
    return source


def test_identical_payload_does_not_add_observation() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        first = ingest_record(
            db,
            source,
            RawRecord(external_id="obs-same", payload={"name": "Same Co", "n": 1}),
            NormalizedCompany(
                external_id="obs-same",
                name="Same Co",
                country_code="NG",
                identifiers={"csv": "obs-same"},
            ),
        )
        db.commit()
        company_id = first.id
        ingest_record(
            db,
            source,
            RawRecord(external_id="obs-same", payload={"name": "Same Co", "n": 1}),
            NormalizedCompany(
                external_id="obs-same",
                name="Same Co",
                country_code="NG",
                identifiers={"csv": "obs-same"},
            ),
        )
        db.commit()
        record = db.scalar(
            select(CompanySourceRecord).where(CompanySourceRecord.external_id == "obs-same")
        )
        assert record is not None
        obs_for_record = db.scalars(
            select(CompanySourceObservation).where(
                CompanySourceObservation.source_record_id == record.id
            )
        ).all()
        companies = db.scalar(
            select(func.count()).select_from(Company).where(Company.id == company_id)
        )
        assert len(obs_for_record) == 1
        assert companies == 1
    finally:
        db.close()


def test_changed_payload_keeps_history_and_same_company() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        first = ingest_record(
            db,
            source,
            RawRecord(external_id="obs-change", payload={"name": "Old Name"}),
            NormalizedCompany(
                external_id="obs-change",
                name="Old Name",
                description="first description",
                country_code="KE",
                identifiers={"csv": "obs-change"},
            ),
        )
        db.commit()
        second = ingest_record(
            db,
            source,
            RawRecord(external_id="obs-change", payload={"name": "New Name"}),
            NormalizedCompany(
                external_id="obs-change",
                name="New Name",
                description="second description",
                country_code="KE",
                identifiers={"csv": "obs-change"},
            ),
        )
        db.commit()
        assert first.id == second.id
        assert second.canonical_name == "Old Name"
        record = db.scalar(
            select(CompanySourceRecord).where(CompanySourceRecord.external_id == "obs-change")
        )
        assert record is not None
        observations = db.scalars(
            select(CompanySourceObservation).where(
                CompanySourceObservation.source_record_id == record.id
            )
        ).all()
        assert len(observations) == 2
        facts = db.scalars(
            select(CompanyFieldFact).where(
                CompanyFieldFact.company_id == first.id,
                CompanyFieldFact.field_name == "canonical_name",
            )
        ).all()
        statuses = {fact.conflict_status for fact in facts}
        assert "canonical" in statuses
        assert "conflict" in statuses
        match_or_conflict_values = {fact.value for fact in facts}
        assert "Old Name" in match_or_conflict_values
        assert "New Name" in match_or_conflict_values
    finally:
        db.close()


def test_matching_later_value_is_stored_as_match() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        ingest_record(
            db,
            source,
            RawRecord(external_id="obs-match-a", payload={"lei": "LEI1"}),
            NormalizedCompany(
                external_id="obs-match-a",
                name="Match Co",
                country_code="ZA",
                website_url="https://match.example",
                identifiers={"csv": "obs-match-a", "lei": "LEI1"},
            ),
        )
        ingest_record(
            db,
            source,
            RawRecord(external_id="obs-match-b", payload={"lei": "LEI1", "other": True}),
            NormalizedCompany(
                external_id="obs-match-b",
                name="Match Co",
                country_code="ZA",
                website_url="https://match.example",
                identifiers={"csv": "obs-match-b", "lei": "LEI1"},
            ),
        )
        db.commit()
        company = db.scalar(select(Company).where(Company.canonical_name == "Match Co"))
        assert company is not None
        facts = db.scalars(
            select(CompanyFieldFact).where(
                CompanyFieldFact.company_id == company.id,
                CompanyFieldFact.field_name == "website_url",
            )
        ).all()
        assert any(fact.conflict_status == "canonical" for fact in facts)
        assert any(fact.conflict_status == "match" for fact in facts)
        companies = db.scalars(select(Company).where(Company.canonical_name == "Match Co")).all()
        assert len(companies) == 1
    finally:
        db.close()


def test_null_jurisdiction_identifiers_are_unique() -> None:
    db = SessionLocal()
    try:
        source = _csv_source(db)
        company = ingest_record(
            db,
            source,
            RawRecord(external_id="lei-unique", payload={"lei": "X"}),
            NormalizedCompany(
                external_id="lei-unique",
                name="LEI Co",
                identifiers={"csv": "lei-unique"},
            ),
        )
        db.add(
            CompanyIdentifier(
                company_id=company.id,
                identifier_type="lei",
                identifier_value="549300TESTLEI00001",
                issuing_jurisdiction=None,
                verified_status="source",
            )
        )
        db.flush()
        db.add(
            CompanyIdentifier(
                company_id=company.id,
                identifier_type="lei",
                identifier_value="549300TESTLEI00001",
                issuing_jurisdiction=None,
                verified_status="source",
            )
        )
        try:
            db.flush()
            raise AssertionError("duplicate LEI with null jurisdiction was allowed")
        except IntegrityError:
            db.rollback()
    finally:
        db.close()

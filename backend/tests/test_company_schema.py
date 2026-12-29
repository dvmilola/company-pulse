from sqlalchemy import inspect, select

from app.core.db import SessionLocal, engine
from app.models.data_source import DataSource


def test_company_tables_exist() -> None:
    tables = set(inspect(engine).get_table_names())
    expected = {
        "data_sources",
        "companies",
        "company_source_records",
        "company_identifiers",
        "company_domains",
        "company_industries",
        "ingestion_jobs",
        "ingestion_job_logs",
        "background_jobs",
        "company_aliases",
        "company_products",
        "company_technologies",
        "duplicate_candidates",
        "ingestion_cursors",
        "company_relationships",
        "bulk_source_files",
        "gleif_copy_lei_hashes",
    }
    assert expected.issubset(tables)


def test_seeded_sources() -> None:
    db = SessionLocal()
    try:
        sources = {
            row.name: row.enabled
            for row in db.scalars(select(DataSource)).all()
        }
    finally:
        db.close()

    assert sources["wikidata"] is True
    assert sources["csv"] is True
    assert sources["github"] is True
    assert sources["companies_house"] is True
    assert sources["gleif"] is True
    assert sources["sec_edgar"] is True

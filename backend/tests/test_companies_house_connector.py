import json
from pathlib import Path

from app.connectors.base.http import HttpError
from app.connectors.base.schemas import RawRecord
from app.connectors.companies_house.connector import CompaniesHouseConnector

FIXTURE = Path(__file__).parent / "fixtures" / "companies_house_00445790.json"


def test_normalize_companies_house_fixture() -> None:
    payload = json.loads(FIXTURE.read_text())
    company = CompaniesHouseConnector().normalize(
        RawRecord(external_id="00445790", payload=payload)
    )
    assert company.name == "TESCO PLC"
    assert company.identifiers["companies_house"] == "00445790"
    assert company.country_code == "GB"
    assert company.company_status == "active"
    assert company.founded_year == 1947
    assert company.website_url is None
    assert company.products == []
    assert "47110" in company.industries
    assert company.headquarters_location is not None
    assert "Welwyn Garden City" in company.headquarters_location


def test_companies_house_source_info_is_uk_ogl() -> None:
    info = CompaniesHouseConnector().source_info()
    assert info.geographic_coverage == "United Kingdom register only"
    assert "Open Government Licence" in info.licence


def test_companies_house_fetch_requires_api_key(monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "companies_house_api_key", None)
    try:
        import asyncio

        asyncio.run(CompaniesHouseConnector().fetch("00445790"))
        raise AssertionError("expected HttpError")
    except HttpError as exc:
        assert "COMPANIES_HOUSE_API_KEY" in str(exc)

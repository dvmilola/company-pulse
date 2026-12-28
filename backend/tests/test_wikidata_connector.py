import json
from pathlib import Path

from app.connectors.base.schemas import RawRecord
from app.connectors.wikidata.connector import WikidataConnector

FIXTURE = Path(__file__).parent / "fixtures" / "wikidata_q312.json"


def _record() -> RawRecord:
    payload = json.loads(FIXTURE.read_text())
    return RawRecord(
        external_id="Q312",
        payload=payload,
        extras={
            "country_code": "US",
            "industry_labels": ["information technology"],
            "instance_of": ["Q4830453"],
        },
    )


def test_normalize_wikidata_fixture() -> None:
    company = WikidataConnector().normalize(_record())
    assert company.name == "Apple Inc."
    assert company.normalized_name == "apple"
    assert company.primary_domain == "apple.com"
    assert company.country_code == "US"
    assert company.founded_year == 1976
    assert company.identifiers["wikidata"] == "Q312"
    assert company.identifiers["lei"] == "HWUPKR0MPOU8FGXBT394"
    assert "Apple Computer" in company.aliases


def test_fixture_looks_like_organisation() -> None:
    assert WikidataConnector().looks_like_organisation(_record()) is True


def test_source_info_declares_licence() -> None:
    info = WikidataConnector().source_info()
    assert info.licence == "CC0"
    assert info.name == "wikidata"

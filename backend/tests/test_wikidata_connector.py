import asyncio
import json
from pathlib import Path
from typing import Any

from app.connectors.base.http import HttpError
from app.connectors.base.schemas import RawRecord
from app.connectors.wikidata.connector import WikidataConnector
from app.connectors.wikidata.queries import FALLBACK_SEED_QIDS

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


def test_subclass_of_organisation_is_accepted() -> None:
    record = RawRecord(
        external_id="Q1",
        payload={"entities": {"Q1": {}}},
        extras={
            "instance_of": ["Q1668024"],
            "instance_of_parents": ["Q4830453"],
            "industry_labels": [],
        },
    )
    assert WikidataConnector().looks_like_organisation(record) is True


def test_fallback_seed_qids_are_wikidata_ids() -> None:
    from app.connectors.wikidata.queries import FALLBACK_SEED_QIDS

    assert FALLBACK_SEED_QIDS
    assert all(qid.startswith("Q") for qid in FALLBACK_SEED_QIDS)


def test_source_info_declares_licence() -> None:
    info = WikidataConnector().source_info()
    assert info.licence == "CC0"
    assert info.name == "wikidata"


def test_sparql_discovery_returns_a_page(monkeypatch: Any) -> None:
    async def fake_get_json(url: str, **kwargs: Any) -> dict[str, Any]:
        assert "sparql" in url
        bindings = [
            {"item": {"value": f"http://www.wikidata.org/entity/Q{index}"}}
            for index in range(1, 9)
        ]
        return {"results": {"bindings": bindings}}

    monkeypatch.setattr("app.connectors.wikidata.connector.get_json", fake_get_json)
    ids, mode = asyncio.run(WikidataConnector().discover_seed_ids(limit=25, offset=0))
    assert mode == "sparql"
    assert ids == [f"Q{index}" for index in range(1, 9)]
    assert len(ids) > 5


def test_search_fallback_when_sparql_fails(monkeypatch: Any) -> None:
    async def fake_get_json(
        url: str, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        if "sparql" in url:
            raise HttpError("timeout")
        query = (params or {}).get("search", "x")
        prefix = abs(hash(query)) % 1000
        return {
            "search": [
                {"id": f"Q{prefix}{index}", "label": f"{query} {index}"}
                for index in range(6)
            ]
        }

    monkeypatch.setattr("app.connectors.wikidata.connector.get_json", fake_get_json)
    ids, mode = asyncio.run(WikidataConnector().discover_seed_ids(limit=12, offset=0))
    assert mode == "wbsearchentities"
    assert len(ids) == 12
    assert ids != FALLBACK_SEED_QIDS[:12]


def test_empty_sparql_page_does_not_fall_back(monkeypatch: Any) -> None:
    async def fake_get_json(url: str, **kwargs: Any) -> dict[str, Any]:
        return {"results": {"bindings": []}}

    monkeypatch.setattr("app.connectors.wikidata.connector.get_json", fake_get_json)
    ids, mode = asyncio.run(WikidataConnector().discover_seed_ids(limit=25, offset=50))
    assert ids == []
    assert mode == "sparql"


def test_fetch_many_uses_fixture_entities(monkeypatch: Any) -> None:
    payload = json.loads(FIXTURE.read_text())

    async def fake_get_json(url: str, **kwargs: Any) -> dict[str, Any]:
        return payload

    monkeypatch.setattr("app.connectors.wikidata.connector.get_json", fake_get_json)
    records = asyncio.run(WikidataConnector().fetch_many(["Q312"]))
    assert len(records) == 1
    company = WikidataConnector().normalize(records[0])
    assert company.name == "Apple Inc."
    assert company.identifiers["wikidata"] == "Q312"

from typing import Any

from app.connectors.base.http import HttpError, get_json
from app.connectors.base.schemas import (
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.connectors.wikidata.queries import SEED_ORGANISATIONS
from app.ingestion.normalize import (
    normalize_country,
    normalize_domain,
    normalize_name,
    parse_year,
)

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"

# instance of / subclass paths we treat as organisations
ORG_HINTS = {
    "Q43229",  # organization
    "Q4830453",  # business
    "Q783794",  # company
    "Q6881511",  # enterprise
    "Q167037",  # corporation
    "Q18388277",  # technology company
}


def _claim_values(entity: dict[str, Any], pid: str) -> list[Any]:
    values: list[Any] = []
    for claim in entity.get("claims", {}).get(pid, []):
        snak = claim.get("mainsnak", {})
        datavalue = snak.get("datavalue", {})
        if "value" in datavalue:
            values.append(datavalue["value"])
    return values


def _entity_ids(entity: dict[str, Any], pid: str) -> list[str]:
    ids: list[str] = []
    for value in _claim_values(entity, pid):
        if isinstance(value, dict) and "id" in value:
            ids.append(value["id"])
    return ids


def _english(block: dict[str, Any] | None) -> str | None:
    if not block:
        return None
    english = block.get("en")
    if isinstance(english, dict):
        value = english.get("value")
        return str(value) if value else None
    return None


class WikidataConnector:
    source_name = "wikidata"

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="wikidata",
            source_type="knowledge_base",
            geographic_coverage="global, uneven",
            licence="CC0",
            attribution="Wikidata data is available under CC0.",
            rate_limit_notes="Public API. Send a User-Agent and keep request volume modest.",
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        data = await get_json(
            WIKIDATA_API,
            params={
                "action": "wbsearchentities",
                "search": query,
                "language": "en",
                "type": "item",
                "limit": limit,
                "format": "json",
            },
        )
        hits: list[SearchHit] = []
        for item in data.get("search", []):
            hits.append(
                SearchHit(
                    external_id=item["id"],
                    name=item.get("label") or item["id"],
                    description=item.get("description"),
                )
            )
        return hits

    async def fetch(self, external_id: str) -> RawRecord:
        qid = external_id.strip().upper()
        if not qid.startswith("Q"):
            raise HttpError(f"not a Wikidata item id: {external_id}")

        data = await get_json(
            WIKIDATA_API,
            params={
                "action": "wbgetentities",
                "ids": qid,
                "props": "labels|descriptions|aliases|claims",
                "languages": "en",
                "format": "json",
            },
        )
        entity = data.get("entities", {}).get(qid)
        if not entity or entity.get("missing") is not None:
            raise HttpError(f"Wikidata item not found: {qid}", status_code=404)

        extras: dict[str, Any] = {"instance_of": _entity_ids(entity, "P31")}
        related_ids = _entity_ids(entity, "P17") + _entity_ids(entity, "P452")
        related = await self._entities(related_ids) if related_ids else {}

        country_ids = _entity_ids(entity, "P17")
        if country_ids:
            extras["country_code"] = _iso_country_code(related.get(country_ids[0], {}))

        industry_labels: list[str] = []
        for industry_id in _entity_ids(entity, "P452"):
            label = _english(related.get(industry_id, {}).get("labels"))
            if label:
                industry_labels.append(label)
        extras["industry_labels"] = industry_labels

        return RawRecord(external_id=qid, payload=data, extras=extras)

    async def list_seed_ids(self, limit: int = 25, offset: int = 0) -> list[str]:
        query = SEED_ORGANISATIONS.format(limit=limit, offset=offset)
        data = await get_json(
            WIKIDATA_SPARQL,
            params={"query": query, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
        )
        ids: list[str] = []
        for row in data.get("results", {}).get("bindings", []):
            uri = row.get("item", {}).get("value", "")
            qid = uri.rsplit("/", 1)[-1]
            if qid.startswith("Q"):
                ids.append(qid)
        return ids

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        entity = record.payload.get("entities", {}).get(record.external_id, {})
        name = _english(entity.get("labels")) or record.external_id
        aliases = [
            alias["value"]
            for alias in entity.get("aliases", {}).get("en", [])
            if alias.get("value")
        ]
        websites = [
            value for value in _claim_values(entity, "P856") if isinstance(value, str)
        ]
        website = websites[0] if websites else None
        inception = _claim_values(entity, "P571")
        founded = None
        if inception and isinstance(inception[0], dict):
            founded = parse_year(str(inception[0].get("time", "")).lstrip("+"))

        identifiers = {"wikidata": record.external_id}
        for lei in _claim_values(entity, "P1278"):
            if isinstance(lei, str):
                identifiers["lei"] = lei
        for ch_id in _claim_values(entity, "P2622"):
            if isinstance(ch_id, str):
                identifiers["companies_house"] = ch_id

        country_code = record.extras.get("country_code")
        if isinstance(country_code, str):
            country_code = normalize_country(country_code)
        else:
            country_code = None

        return NormalizedCompany(
            external_id=record.external_id,
            name=name,
            normalized_name=normalize_name(name),
            aliases=aliases,
            description=_english(entity.get("descriptions")),
            website_url=website,
            primary_domain=normalize_domain(website),
            country_code=country_code,
            founded_year=founded,
            identifiers=identifiers,
            industries=list(record.extras.get("industry_labels") or []),
        )

    def looks_like_organisation(self, record: RawRecord) -> bool:
        instance_of = set(record.extras.get("instance_of") or [])
        return bool(instance_of & ORG_HINTS) or bool(
            record.extras.get("industry_labels")
        )

    async def _entities(self, ids: list[str]) -> dict[str, Any]:
        unique_ids = list(dict.fromkeys(ids))
        data = await get_json(
            WIKIDATA_API,
            params={
                "action": "wbgetentities",
                "ids": "|".join(unique_ids),
                "props": "labels|claims",
                "languages": "en",
                "format": "json",
            },
        )
        entities = data.get("entities", {})
        return entities if isinstance(entities, dict) else {}


def _iso_country_code(country_entity: dict[str, Any]) -> str | None:
    for value in _claim_values(country_entity, "P297"):
        if isinstance(value, str) and value:
            return value
    return None

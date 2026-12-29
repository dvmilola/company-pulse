import asyncio
from typing import Any

from app.connectors.base.http import HttpError, get_json
from app.connectors.base.schemas import (
    DiscoverPage,
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.connectors.wikidata.queries import (
    COUNTRY_QIDS,
    DISCOVERY_SEARCH_QUERIES,
    SEED_ORGANISATIONS,
)
from app.ingestion.normalize import (
    normalize_country,
    normalize_domain,
    normalize_name,
    parse_year,
)

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WBGET_BATCH = 50
SPARQL_TIMEOUT = 8.0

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
        records = await self.fetch_many([external_id])
        if not records:
            raise HttpError(f"Wikidata item not found: {external_id}", status_code=404)
        return records[0]

    async def fetch_many(self, external_ids: list[str]) -> list[RawRecord]:
        qids = [_require_qid(item) for item in external_ids]
        records: list[RawRecord] = []
        for chunk in _chunks(qids, WBGET_BATCH):
            data = await get_json(
                WIKIDATA_API,
                params={
                    "action": "wbgetentities",
                    "ids": "|".join(chunk),
                    "props": "labels|descriptions|aliases|claims",
                    "languages": "en",
                    "format": "json",
                },
            )
            entities = data.get("entities", {})
            pending: list[tuple[str, dict[str, Any], list[str], list[str], list[str], list[str]]] = []
            related_ids: list[str] = []
            for qid in chunk:
                entity = entities.get(qid)
                if not entity or entity.get("missing") is not None:
                    continue
                instance_of = _entity_ids(entity, "P31")
                country_ids = _entity_ids(entity, "P17")
                industry_ids = _entity_ids(entity, "P452")
                headquarters_ids = _entity_ids(entity, "P159")
                related_ids.extend(instance_of + country_ids + industry_ids + headquarters_ids)
                pending.append(
                    (qid, entity, instance_of, country_ids, industry_ids, headquarters_ids)
                )
            related = await self._entities(related_ids) if related_ids else {}
            for qid, entity, instance_of, country_ids, industry_ids, headquarters_ids in pending:
                records.append(
                    RawRecord(
                        external_id=qid,
                        payload={"entities": {qid: entity}},
                        extras=_record_extras(
                            related,
                            instance_of,
                            country_ids,
                            industry_ids,
                            headquarters_ids,
                        ),
                    )
                )
            await asyncio.sleep(0.2)
        return records

    async def list_seed_ids(self, limit: int = 25, offset: int = 0) -> list[str]:
        ids, _mode = await self.discover_seed_ids(limit=limit, offset=offset)
        return ids

    async def discover(
        self, scope: dict[str, object], cursor: dict[str, object]
    ) -> DiscoverPage:
        limit = cursor.get("limit") if isinstance(cursor.get("limit"), int) else 25
        page = await self._discover_page(scope, cursor, int(limit))
        return page

    async def discover_seed_ids(self, limit: int = 25, offset: int = 0) -> tuple[list[str], str]:
        cursor = {"after": "", "fallback_offset": offset, "limit": limit}
        page = await self._discover_page({}, cursor, limit)
        return page.external_ids, page.mode

    async def _discover_page(
        self, scope: dict[str, object], cursor: dict[str, object], limit: int
    ) -> DiscoverPage:
        page_size = max(1, min(limit, WBGET_BATCH))
        after = str(cursor.get("after") or "")
        fallback_offset = cursor.get("fallback_offset")
        offset = int(fallback_offset) if isinstance(fallback_offset, int | str) else 0
        country_codes = scope.get("country_codes") if isinstance(scope.get("country_codes"), list) else []
        countries = [str(code).upper() for code in country_codes if str(code).strip()]
        try:
            ids = await self._sparql_seed_ids(page_size, after=after, countries=countries)
        except HttpError:
            ids = []
            sparql_failed = True
        else:
            sparql_failed = False

        if ids:
            next_after = ids[-1]
            return DiscoverPage(
                external_ids=ids,
                next_cursor={"after": next_after, "mode": "sparql"},
                exhausted=len(ids) < page_size,
                mode="sparql",
            )
        if not sparql_failed and (after or offset > 0 or bool(countries)):
            return DiscoverPage(
                external_ids=[],
                next_cursor={"after": after, "mode": "sparql"},
                exhausted=True,
                mode="sparql",
            )
        fallback = await self._search_seed_ids(page_size, offset)
        if not fallback:
            raise HttpError("wikidata discovery returned no organisation ids")
        return DiscoverPage(
            external_ids=fallback,
            next_cursor={
                "after": after,
                "fallback_offset": offset + len(fallback),
                "mode": "wbsearchentities",
            },
            exhausted=len(fallback) < page_size,
            mode="wbsearchentities",
        )

    async def _sparql_seed_ids(
        self, limit: int, after: str = "", countries: list[str] | None = None
    ) -> list[str]:
        country_clause = _country_clause(countries or [])
        after_clause = ""
        if after:
            after_clause = f"FILTER(?item > wd:{after})"
        query = SEED_ORGANISATIONS.format(
            limit=limit,
            country_clause=country_clause,
            after_clause=after_clause,
        )
        data = await get_json(
            WIKIDATA_SPARQL,
            params={"query": query, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=SPARQL_TIMEOUT,
            retries=1,
        )
        ids: list[str] = []
        for row in data.get("results", {}).get("bindings", []):
            uri = row.get("item", {}).get("value", "")
            qid = uri.rsplit("/", 1)[-1]
            if qid.startswith("Q"):
                ids.append(qid)
        return ids

    async def _search_seed_ids(self, limit: int, offset: int) -> list[str]:
        skipped = 0
        collected: list[str] = []
        seen: set[str] = set()
        for query in DISCOVERY_SEARCH_QUERIES:
            if len(collected) >= limit:
                break
            hits = await self.search(query, limit=WBGET_BATCH)
            for hit in hits:
                if hit.external_id in seen:
                    continue
                seen.add(hit.external_id)
                if skipped < offset:
                    skipped += 1
                    continue
                collected.append(hit.external_id)
                if len(collected) >= limit:
                    break
            await asyncio.sleep(0.2)
        return collected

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

        headquarters = record.extras.get("headquarters_location")
        if not isinstance(headquarters, str):
            headquarters = None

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
            headquarters_location=headquarters,
            identifiers=identifiers,
            industries=list(record.extras.get("industry_labels") or []),
        )

    def looks_like_organisation(self, record: RawRecord) -> bool:
        instance_of = set(record.extras.get("instance_of") or [])
        parents = set(record.extras.get("instance_of_parents") or [])
        return bool((instance_of | parents) & ORG_HINTS) or bool(
            record.extras.get("industry_labels")
        )

    async def _entities(self, ids: list[str]) -> dict[str, Any]:
        unique_ids = list(dict.fromkeys(ids))
        collected: dict[str, Any] = {}
        for chunk in _chunks(unique_ids, WBGET_BATCH):
            data = await get_json(
                WIKIDATA_API,
                params={
                    "action": "wbgetentities",
                    "ids": "|".join(chunk),
                    "props": "labels|claims",
                    "languages": "en",
                    "format": "json",
                },
            )
            entities = data.get("entities", {})
            if isinstance(entities, dict):
                collected.update(entities)
        return collected


def _iso_country_code(country_entity: dict[str, Any]) -> str | None:
    for value in _claim_values(country_entity, "P297"):
        if isinstance(value, str) and value:
            return value
    return None


def _country_clause(countries: list[str]) -> str:
    qids = [COUNTRY_QIDS[code] for code in countries if code in COUNTRY_QIDS]
    if not qids:
        return ""
    if len(qids) == 1:
        return f"?item wdt:P17 wd:{qids[0]} ."
    values = " ".join(f"wd:{qid}" for qid in qids)
    return f"VALUES ?country {{ {values} }} ?item wdt:P17 ?country ."


def _require_qid(external_id: str) -> str:
    qid = external_id.strip().upper()
    if not qid.startswith("Q"):
        raise HttpError(f"not a Wikidata item id: {external_id}")
    return qid


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _record_extras(
    related: dict[str, Any],
    instance_of: list[str],
    country_ids: list[str],
    industry_ids: list[str],
    headquarters_ids: list[str],
) -> dict[str, Any]:
    extras: dict[str, Any] = {"instance_of": instance_of}
    parent_ids: list[str] = []
    for type_id in instance_of:
        parent_ids.extend(_entity_ids(related.get(type_id, {}), "P279"))
    extras["instance_of_parents"] = parent_ids
    if country_ids:
        extras["country_code"] = _iso_country_code(related.get(country_ids[0], {}))
    industry_labels: list[str] = []
    for industry_id in industry_ids:
        label = _english(related.get(industry_id, {}).get("labels"))
        if label:
            industry_labels.append(label)
    extras["industry_labels"] = industry_labels
    if headquarters_ids:
        extras["headquarters_location"] = _english(
            related.get(headquarters_ids[0], {}).get("labels")
        )
    return extras

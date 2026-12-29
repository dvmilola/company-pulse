from typing import Any

from app.connectors.base.http import HttpError, get_json
from app.connectors.base.schemas import (
    DiscoverPage,
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.core.config import settings
from app.ingestion.normalize import normalize_name, parse_year

CH_API = "https://api.company-information.service.gov.uk"
PAGE_SIZE = 20


def _auth() -> tuple[str, str]:
    key = settings.companies_house_api_key
    if not key:
        raise HttpError("COMPANIES_HOUSE_API_KEY is not set")
    return key, ""


class CompaniesHouseConnector:
    source_name = "companies_house"

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="companies_house",
            source_type="registry",
            geographic_coverage="United Kingdom register only",
            licence="Open Government Licence",
            attribution="Contains public sector information licensed under the Open Government Licence v3.0.",
            rate_limit_notes="Official REST API. API key is the HTTP basic-auth username.",
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        data = await get_json(
            f"{CH_API}/search/companies",
            params={"q": query, "items_per_page": min(limit, PAGE_SIZE), "start_index": 0},
            auth=_auth(),
        )
        hits: list[SearchHit] = []
        for item in data.get("items", []):
            number = item.get("company_number")
            if not number:
                continue
            hits.append(
                SearchHit(
                    external_id=str(number),
                    name=str(item.get("title") or number),
                    description=item.get("company_status"),
                )
            )
            if len(hits) >= limit:
                break
        return hits

    async def fetch(self, external_id: str) -> RawRecord:
        number = external_id.strip().upper()
        payload = await get_json(f"{CH_API}/company/{number}", auth=_auth())
        return RawRecord(external_id=str(payload.get("company_number") or number), payload=payload)

    async def discover(
        self, scope: dict[str, object], cursor: dict[str, object]
    ) -> DiscoverPage:
        query = str(scope.get("query") or cursor.get("q") or "limited")
        start = cursor.get("start_index")
        start_index = int(start) if isinstance(start, int | str) else 0
        limit = cursor.get("limit")
        page_size = int(limit) if isinstance(limit, int | str) else PAGE_SIZE
        numbers = await self.list_company_numbers(
            limit=page_size, start_index=start_index, query=query
        )
        return DiscoverPage(
            external_ids=numbers,
            next_cursor={"start_index": start_index + len(numbers), "q": query},
            exhausted=len(numbers) < max(1, min(page_size, PAGE_SIZE)),
            mode="companies_house_search",
        )

    async def list_company_numbers(
        self, limit: int = 20, start_index: int = 0, query: str = "limited"
    ) -> list[str]:
        data = await get_json(
            f"{CH_API}/search/companies",
            params={
                "q": query,
                "items_per_page": max(1, min(limit, PAGE_SIZE)),
                "start_index": start_index,
            },
            auth=_auth(),
        )
        numbers: list[str] = []
        for item in data.get("items", []):
            number = item.get("company_number")
            if number:
                numbers.append(str(number))
        return numbers[:limit]

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        payload = record.payload
        name = str(payload.get("company_name") or record.external_id)
        number = str(payload.get("company_number") or record.external_id)
        sic_codes = payload.get("sic_codes") or []
        industries = [str(code) for code in sic_codes] if isinstance(sic_codes, list) else []
        address = payload.get("registered_office_address") or {}
        headquarters = _format_address(address) if isinstance(address, dict) else None
        created = payload.get("date_of_creation")
        status = payload.get("company_status")
        return NormalizedCompany(
            external_id=number,
            name=name,
            normalized_name=normalize_name(name),
            country_code="GB",
            headquarters_location=headquarters,
            founded_year=parse_year(str(created) if created else None),
            company_status=str(status) if status else None,
            identifiers={"companies_house": number},
            industries=industries,
            entity_type="legal_entity",
        )


def _format_address(address: dict[str, Any]) -> str | None:
    parts = [
        address.get("address_line_1"),
        address.get("address_line_2"),
        address.get("locality"),
        address.get("region"),
        address.get("postal_code"),
        address.get("country"),
    ]
    cleaned = [str(part) for part in parts if isinstance(part, str) and part.strip()]
    return ", ".join(cleaned) if cleaned else None

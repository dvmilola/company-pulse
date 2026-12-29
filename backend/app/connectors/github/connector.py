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
from app.core.config import settings
from app.ingestion.normalize import normalize_domain, normalize_name

GITHUB_API = "https://api.github.com"
PAGE_SIZE = 10


def _headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


class GitHubConnector:
    source_name = "github"

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="github",
            source_type="code_host",
            geographic_coverage="public GitHub organisations, not a company census",
            licence="GitHub API terms",
            attribution="Public organisation metadata from the GitHub API.",
            rate_limit_notes=(
                "Unauthenticated traffic is tightly limited. Set GITHUB_TOKEN to raise the cap."
            ),
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        data = await get_json(
            f"{GITHUB_API}/search/users",
            params={"q": f"{query} type:org", "per_page": min(limit, 30)},
            headers=_headers(),
        )
        hits: list[SearchHit] = []
        for item in data.get("items", []):
            if item.get("type") != "Organization":
                continue
            login = item.get("login")
            if not login:
                continue
            hits.append(
                SearchHit(
                    external_id=str(login),
                    name=str(login),
                    description=item.get("html_url"),
                )
            )
            if len(hits) >= limit:
                break
        return hits

    async def fetch(self, external_id: str) -> RawRecord:
        login = external_id.strip()
        org = await get_json(f"{GITHUB_API}/orgs/{login}", headers=_headers())
        topics: dict[str, Any] = {"names": []}
        try:
            topics = await get_json(
                f"{GITHUB_API}/orgs/{login}/topics",
                headers=_headers(),
            )
        except HttpError:
            topics = {"names": []}
        return RawRecord(
            external_id=str(org.get("login") or login),
            payload={"organisation": org, "topics": topics},
            extras={},
        )

    async def discover(
        self, scope: dict[str, object], cursor: dict[str, object]
    ) -> DiscoverPage:
        query = str(scope.get("query") or "type:org")
        if "type:org" not in query:
            query = f"{query} type:org"
        page = cursor.get("page")
        page_number = int(page) if isinstance(page, int | str) else 1
        limit = cursor.get("limit")
        page_size = int(limit) if isinstance(limit, int | str) else PAGE_SIZE
        logins = await self.list_org_logins(limit=page_size, page=page_number, query=query)
        return DiscoverPage(
            external_ids=logins,
            next_cursor={"page": page_number + 1, "query": query},
            exhausted=len(logins) < max(1, min(page_size, PAGE_SIZE)),
            mode="github_search",
        )

    async def list_org_logins(
        self, limit: int = 10, page: int = 1, query: str = "type:org"
    ) -> list[str]:
        per_page = max(1, min(limit, PAGE_SIZE))
        data = await get_json(
            f"{GITHUB_API}/search/users",
            params={"q": query, "per_page": per_page, "page": page},
            headers=_headers(),
        )
        logins: list[str] = []
        for item in data.get("items", []):
            if item.get("type") == "Organization" and item.get("login"):
                logins.append(str(item["login"]))
        await asyncio.sleep(0.25 if settings.github_token else 1.0)
        return logins[:limit]

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        org = record.payload.get("organisation") or record.payload
        login = str(org.get("login") or record.external_id)
        name = str(org.get("name") or login)
        website = org.get("blog") if isinstance(org.get("blog"), str) else None
        if website and "://" not in website:
            website = f"https://{website}"
        topics = record.payload.get("topics") or {}
        names = topics.get("names") if isinstance(topics, dict) else []
        technologies = [str(item) for item in names] if isinstance(names, list) else []
        return NormalizedCompany(
            external_id=login,
            name=name,
            normalized_name=normalize_name(name),
            description=org.get("description") if isinstance(org.get("description"), str) else None,
            website_url=website or None,
            primary_domain=normalize_domain(website),
            identifiers={"github": login},
            technologies=technologies,
            entity_type="technology_organisation",
        )

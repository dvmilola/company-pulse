import asyncio
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import settings

USER_AGENT = "CompanyPulse/0.1 (local portfolio project; educational use)"

_HOST_INTERVAL = {
    "query.wikidata.org": 0.25,
    "www.wikidata.org": 0.2,
    "api.github.com": 0.25,
    "api.company-information.service.gov.uk": 0.2,
    "data.sec.gov": 0.1,
    "api.gleif.org": 1.0,
}
_last_request_at: dict[str, float] = {}
_lock = asyncio.Lock()


class HttpError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def throttle(url: str) -> None:
    host = urlparse(url).netloc
    interval = _HOST_INTERVAL.get(host, 0.0)
    if host == "api.github.com" and not settings.github_token:
        interval = 1.0
    if interval <= 0:
        return
    async with _lock:
        last = _last_request_at.get(host, 0.0)
        wait = interval - (time.monotonic() - last)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_at[host] = time.monotonic()


async def get_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
    retries: int = 3,
    auth: tuple[str, str] | None = None,
) -> Any:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)

    last_error: Exception | None = None
    client_timeout = httpx.Timeout(timeout, connect=10.0)
    client_auth = httpx.BasicAuth(auth[0], auth[1]) if auth else None
    async with httpx.AsyncClient(
        timeout=client_timeout,
        headers=request_headers,
        auth=client_auth,
    ) as client:
        for attempt in range(retries):
            try:
                await throttle(url)
                response = await asyncio.wait_for(
                    client.get(url, params=params),
                    timeout=timeout,
                )
            except (httpx.HTTPError, TimeoutError) as exc:
                last_error = exc
                await asyncio.sleep(0.5 * (attempt + 1))
                continue

            if response.status_code in {429, 500, 502, 503, 504}:
                last_error = HttpError(
                    f"{url} returned {response.status_code}",
                    status_code=response.status_code,
                )
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.5 * (
                    attempt + 1
                )
                await asyncio.sleep(delay)
                continue

            if response.status_code >= 400:
                raise HttpError(
                    f"{url} returned {response.status_code}",
                    status_code=response.status_code,
                )
            return response.json()

    raise HttpError(f"{url} failed after {retries} attempts") from last_error

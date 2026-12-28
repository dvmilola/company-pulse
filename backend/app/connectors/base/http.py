import asyncio
from typing import Any

import httpx

USER_AGENT = "CompanyPulse/0.1 (local portfolio project; educational use)"


class HttpError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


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

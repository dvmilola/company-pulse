import json
import zipfile
from pathlib import Path
from typing import Any

from app.connectors.base.schemas import (
    BulkPage,
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.ingestion.normalize import normalize_country, normalize_name

US_STATE_CODES = {
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
    "DC",
}


class SecEdgarConnector:
    source_name = "sec_edgar"

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="sec_edgar",
            source_type="registry",
            geographic_coverage="US public issuers and some foreign issuers filing with the SEC, not a company census",
            licence="US government work, public domain",
            attribution="SEC EDGAR company submissions. Stored as operating companies.",
            rate_limit_notes="Bulk ingest reads a pinned submissions zip. Live data.sec.gov is not used for that path.",
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        return []

    async def fetch(self, external_id: str) -> RawRecord:
        raise RuntimeError(
            "SEC bulk ingest reads a pinned submissions file, not a live data.sec.gov fetch"
        )

    def bind(self, source_file: Path) -> "BoundSecCopy":
        return BoundSecCopy(Path(source_file))

    def row_to_raw(self, payload: dict[str, Any], *, name: str | None = None) -> RawRecord:
        cik = _cik(payload)
        if not cik:
            raise ValueError("SEC row is missing CIK")
        extras: dict[str, Any] = {}
        if name:
            extras["member_name"] = name
        return RawRecord(external_id=cik, payload=dict(payload), extras=extras)

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        payload = record.payload
        name = str(payload.get("name") or record.external_id).strip()
        tickers = payload.get("tickers") or []
        ticker = None
        if isinstance(tickers, list) and tickers:
            first = tickers[0]
            if isinstance(first, str) and first.strip():
                ticker = first.strip().upper()
        sic = payload.get("sicDescription") or payload.get("sic")
        industries = [str(sic).strip()] if sic else []
        identifiers = {"cik": record.external_id}
        if ticker:
            identifiers["ticker"] = ticker
        lei = payload.get("lei")
        if isinstance(lei, str) and lei.strip():
            identifiers["lei"] = lei.strip().upper()
        city = _address_field(payload, "city")
        country = _country(payload)
        headquarters = f"{city}, {country}" if city and country else city
        version = record.extras.get("source_version")
        source_version = str(version) if isinstance(version, str) else None
        return NormalizedCompany(
            external_id=record.external_id,
            name=name,
            normalized_name=normalize_name(name),
            country_code=country,
            headquarters_location=headquarters,
            company_status="active",
            entity_type="operating_company",
            source_version=source_version,
            identifiers=identifiers,
            industries=industries,
        )


class BoundSecCopy:
    def __init__(self, path: Path) -> None:
        self.path = path

    def iter_rows(self, cursor: dict[str, object], limit: int) -> BulkPage:
        after = str(cursor.get("last_name") or "")
        names = _member_names(self.path)
        start = 0
        if after:
            try:
                start = names.index(after) + 1
            except ValueError:
                start = 0
        connector = SecEdgarConnector()
        records: list[RawRecord] = []
        last_name = after
        remaining = names[start:]
        if not remaining:
            return BulkPage(
                records=[],
                next_cursor={"last_name": after, "row_number": start},
                exhausted=True,
            )
        for name in remaining:
            payload = _read_member(self.path, name)
            last_name = name
            if payload is None:
                continue
            try:
                records.append(connector.row_to_raw(payload, name=name))
            except ValueError:
                continue
            if len(records) >= limit:
                break
        exhausted = last_name == names[-1] or len(records) < limit
        return BulkPage(
            records=records,
            next_cursor={"last_name": last_name, "row_number": start + len(records)},
            exhausted=exhausted,
        )


def _member_names(path: Path) -> list[str]:
    if path.is_dir():
        return sorted(str(item.relative_to(path)) for item in path.rglob("*.json"))
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return sorted(
                name
                for name in archive.namelist()
                if name.lower().endswith(".json") and "cik" in Path(name).name.lower()
            )
    if path.suffix.lower() == ".json":
        return [path.name]
    return []


def _read_member(path: Path, name: str) -> dict[str, Any] | None:
    if path.is_dir():
        payload = json.loads((path / name).read_text())
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            payload = json.loads(archive.read(name))
    elif path.suffix.lower() == ".json":
        payload = json.loads(path.read_text())
    else:
        return None
    if not isinstance(payload, dict):
        return None
    if "cik" not in payload and "name" not in payload:
        return None
    return payload


def _cik(payload: dict[str, Any]) -> str | None:
    raw = payload.get("cik")
    if raw is None:
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if not digits:
        return None
    return digits.zfill(10)


def _address_field(payload: dict[str, Any], field: str) -> str | None:
    addresses = payload.get("addresses")
    if not isinstance(addresses, dict):
        return None
    for key in ("business", "mailing"):
        block = addresses.get(key)
        if isinstance(block, dict):
            value = block.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _country(payload: dict[str, Any]) -> str | None:
    explicit = _address_field(payload, "country")
    if explicit:
        return normalize_country(explicit)
    region = _address_field(payload, "stateOrCountry")
    if not region:
        return "US"
    code = region.strip().upper()
    if code in US_STATE_CODES:
        return "US"
    return normalize_country(code) or "US"

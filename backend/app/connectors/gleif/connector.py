from pathlib import Path
from typing import Any

from app.connectors.base.schemas import (
    BulkPage,
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.ingestion.normalize import normalize_country, normalize_name, parse_year

ACTIVE_STATUSES = {"ACTIVE", "ISSUED"}


class GleifConnector:
    source_name = "gleif"

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="gleif",
            source_type="registry",
            geographic_coverage="legal entities that obtained an LEI, not a company census",
            licence="CC0",
            attribution="LEI data published by GLEIF under CC0.",
            rate_limit_notes="Golden Copy is a local file. The REST API is not used for bulk ingest.",
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        return []

    async def fetch(self, external_id: str) -> RawRecord:
        raise RuntimeError("GLEIF bulk ingest reads a pinned Golden Copy row, not the live API")

    def bind(self, source_file: Path) -> "BoundGleifCopy":
        return BoundGleifCopy(Path(source_file))

    def row_to_raw(self, row: dict[str, Any]) -> RawRecord:
        lei = _cell(row, "LEI")
        if not lei:
            raise ValueError("GLEIF row is missing LEI")
        extras: dict[str, Any] = {}
        direct = _parent_lei(row, "direct")
        ultimate = _parent_lei(row, "ultimate")
        if direct and direct != lei:
            extras["direct_parent_lei"] = direct
        if ultimate and ultimate != lei:
            extras["ultimate_parent_lei"] = ultimate
        return RawRecord(external_id=lei, payload=dict(row), extras=extras)

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        row = record.payload
        name = _cell(row, "Entity.LegalName") or record.external_id
        jurisdiction = _cell(row, "Entity.LegalJurisdiction")
        address_country = _cell(row, "Entity.LegalAddress.Country")
        hq_country = _cell(row, "Entity.HeadquartersAddress.Country")
        country = _country_from_jurisdiction(jurisdiction) or normalize_country(
            address_country or hq_country
        )
        status = _cell(row, "Entity.EntityStatus") or _cell(row, "Registration.RegistrationStatus")
        founded = parse_year(_cell(row, "Entity.EntityCreationDate"))
        city = _cell(row, "Entity.LegalAddress.City")
        hq_city = _cell(row, "Entity.HeadquartersAddress.City")
        headquarters = None
        if city and country:
            headquarters = f"{city}, {country}"
        elif hq_city and country:
            headquarters = f"{hq_city}, {country}"
        elif city:
            headquarters = city
        version = record.extras.get("source_version")
        source_version = str(version) if isinstance(version, str) else None
        return NormalizedCompany(
            external_id=record.external_id,
            name=name,
            normalized_name=normalize_name(name),
            country_code=country,
            headquarters_location=headquarters,
            founded_year=founded,
            company_status=status.lower() if status else None,
            entity_type="legal_entity",
            source_version=source_version,
            identifiers={"lei": record.external_id},
        )


class BoundGleifCopy:
    def __init__(self, path: Path) -> None:
        self.path = path

    def iter_rows(self, cursor: dict[str, object], limit: int) -> BulkPage:
        after_row = cursor.get("row_number")
        start_after = int(after_row) if isinstance(after_row, int | str) and str(after_row).isdigit() else 0
        records: list[RawRecord] = []
        last_row = start_after
        connector = GleifConnector()
        with self.path.open(newline="", encoding="utf-8-sig") as handle:
            import csv

            reader = csv.DictReader(handle)
            for index, row in enumerate(reader, start=1):
                if index <= start_after:
                    continue
                last_row = index
                lei = _cell(row, "LEI")
                if not lei:
                    continue
                records.append(connector.row_to_raw(row))
                if len(records) >= limit:
                    break
        exhausted = len(records) < limit
        return BulkPage(
            records=records,
            next_cursor={"row_number": last_row, "last_lei": records[-1].external_id if records else None},
            exhausted=exhausted,
        )


def _cell(row: dict[str, Any], key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _country_from_jurisdiction(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip().upper()
    if len(raw) >= 2 and raw[:2].isalpha():
        return normalize_country(raw[:2])
    return normalize_country(raw)


def _parent_lei(row: dict[str, Any], kind: str) -> str | None:
    keys = {
        "direct": (
            "Entity.DirectParent.LEI",
            "DirectParent.LEI",
            "Relationship.DirectParent.LEI",
        ),
        "ultimate": (
            "Entity.UltimateParent.LEI",
            "UltimateParent.LEI",
            "Relationship.UltimateParent.LEI",
        ),
    }
    for key in keys[kind]:
        value = _cell(row, key)
        if value:
            return value.upper()
    return None


def is_active_entity(row: dict[str, Any], include_inactive: bool) -> bool:
    if include_inactive:
        return True
    status = (_cell(row, "Entity.EntityStatus") or "").upper()
    registration = (_cell(row, "Registration.RegistrationStatus") or "").upper()
    if status:
        return status in ACTIVE_STATUSES
    if registration:
        return registration in ACTIVE_STATUSES
    return True

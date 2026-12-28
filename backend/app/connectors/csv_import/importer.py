import csv
import io
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field

from app.connectors.base.schemas import RawRecord
from app.ingestion.normalize import (
    normalize_country,
    normalize_domain,
    normalize_name,
    payload_hash,
)

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000

CANONICAL_FIELDS = (
    "external_id",
    "name",
    "website",
    "country",
    "description",
    "industry",
    "founded_year",
    "status",
    "headquarters_location",
    "product",
    "technology",
    "alias",
)

DEFAULT_ALIASES = {
    "external_id": ("external_id", "id", "company_id"),
    "name": ("name", "company_name", "legalname", "legal_name", "organisation", "organization"),
    "website": ("website", "website_url", "url", "domain"),
    "country": ("country", "country_code", "jurisdiction"),
    "description": ("description", "about", "summary"),
    "industry": ("industry", "sector"),
    "founded_year": ("founded_year", "founded", "inception"),
    "status": ("status", "company_status"),
    "headquarters_location": ("headquarters_location", "hq", "location", "city"),
    "product": ("product", "products"),
    "technology": ("technology", "technologies", "tech"),
    "alias": ("alias", "aliases", "trading_name"),
}


class RowError(BaseModel):
    row_number: int
    message: str


class ImportReport(BaseModel):
    total_rows: int = 0
    accepted: int = 0
    rejected: int = 0
    errors: list[RowError] = Field(default_factory=list)


class CsvImportError(Exception):
    pass


def parse_csv(
    content: bytes,
    column_mapping: dict[str, str] | None = None,
    filename: str | None = None,
) -> tuple[list[RawRecord], ImportReport]:
    _validate_file(content, filename)
    text = _decode(content)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise CsvImportError("CSV has no header row")

    mapping = _resolve_mapping(reader.fieldnames, column_mapping)
    if "name" not in mapping:
        raise CsvImportError(
            "CSV must include a name column. Map one of: name, company_name, legalName, organisation"
        )

    records: list[RawRecord] = []
    report = ImportReport()
    seen_ids: set[str] = set()

    for index, row in enumerate(reader, start=2):
        report.total_rows += 1
        if report.total_rows > MAX_ROWS:
            raise CsvImportError(f"CSV exceeds the {MAX_ROWS} row limit")

        raw_row = {key: (value.strip() if isinstance(value, str) else value) for key, value in row.items()}
        mapped = _apply_mapping(raw_row, mapping)
        error = _validate_row(mapped)
        if error:
            report.rejected += 1
            report.errors.append(RowError(row_number=index, message=error))
            continue

        external_id = mapped.get("external_id") or _fallback_id(mapped)
        if external_id in seen_ids:
            report.rejected += 1
            report.errors.append(
                RowError(
                    row_number=index,
                    message=f"duplicate external_id '{external_id}' in this file",
                )
            )
            continue
        seen_ids.add(external_id)
        mapped["external_id"] = external_id

        records.append(
            RawRecord(
                external_id=external_id,
                payload=raw_row,
                extras={"mapped": mapped},
            )
        )
        report.accepted += 1

    return records, report


def _validate_file(content: bytes, filename: str | None) -> None:
    if not content:
        raise CsvImportError("CSV file is empty")
    if len(content) > MAX_BYTES:
        raise CsvImportError("CSV file is larger than 5 MB")
    if filename and not filename.lower().endswith(".csv"):
        raise CsvImportError("only .csv files are accepted")


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvImportError("CSV must be UTF-8 text") from exc


def _resolve_mapping(
    fieldnames: Sequence[str],
    column_mapping: dict[str, str] | None,
) -> dict[str, str]:
    headers = {name.strip(): name for name in fieldnames if name and name.strip()}
    lowered = {name.lower(): original for name, original in headers.items()}
    mapping: dict[str, str] = {}

    if column_mapping:
        for canonical, source_column in column_mapping.items():
            if canonical not in CANONICAL_FIELDS:
                raise CsvImportError(f"unknown target field '{canonical}'")
            source = source_column.strip()
            original = headers.get(source) or lowered.get(source.lower())
            if original is None:
                raise CsvImportError(f"mapped column '{source_column}' is not in the CSV header")
            mapping[canonical] = original
        return mapping

    for canonical, aliases in DEFAULT_ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                mapping[canonical] = lowered[alias]
                break
    return mapping


def _apply_mapping(row: dict[str, Any], mapping: dict[str, str]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for canonical, source_column in mapping.items():
        value = row.get(source_column)
        if isinstance(value, str) and value:
            mapped[canonical] = value
    return mapped


def _validate_row(mapped: dict[str, str]) -> str | None:
    if not mapped.get("name"):
        return "missing company name"
    country = mapped.get("country")
    if country and normalize_country(country) is None:
        return f"country '{country}' is not a recognised ISO code or country name"
    year = mapped.get("founded_year")
    if year and not year.isdigit():
        return f"founded_year '{year}' is not a year"
    if year and not (1000 <= int(year) <= 2100):
        return f"founded_year '{year}' is out of range"
    return None


def _fallback_id(mapped: dict[str, str]) -> str:
    basis = {
        "name": normalize_name(mapped.get("name")),
        "domain": normalize_domain(mapped.get("website")),
        "country": normalize_country(mapped.get("country")),
    }
    return f"csv-{payload_hash(basis)[:16]}"

from app.connectors.base.http import HttpError
from app.connectors.base.schemas import (
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)
from app.connectors.csv_import.importer import ImportReport, parse_csv
from app.ingestion.normalize import (
    normalize_country,
    normalize_domain,
    normalize_name,
    parse_year,
)


class CsvConnector:
    source_name = "csv"

    def __init__(self, records: list[RawRecord] | None = None) -> None:
        self._records = {record.external_id: record for record in records or []}

    @classmethod
    def from_bytes(
        cls,
        content: bytes,
        column_mapping: dict[str, str] | None = None,
        filename: str | None = None,
    ) -> tuple["CsvConnector", ImportReport]:
        records, report = parse_csv(content, column_mapping=column_mapping, filename=filename)
        return cls(records), report

    def source_info(self) -> SourceInfo:
        return SourceInfo(
            name="csv",
            source_type="file_import",
            geographic_coverage="depends on the uploaded dataset",
            licence="provided dataset",
            attribution="CSV imports must come from a dataset we are allowed to use.",
            rate_limit_notes="Local file import. Size and row limits apply.",
        )

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        needle = query.strip().lower()
        hits: list[SearchHit] = []
        for record in self._records.values():
            mapped = record.extras.get("mapped", {})
            name = str(mapped.get("name") or "")
            domain = normalize_domain(mapped.get("website"))
            if needle in name.lower() or (domain and needle in domain):
                hits.append(
                    SearchHit(
                        external_id=record.external_id,
                        name=name,
                        description=mapped.get("description"),
                    )
                )
            if len(hits) >= limit:
                break
        return hits

    async def fetch(self, external_id: str) -> RawRecord:
        record = self._records.get(external_id)
        if record is None:
            raise HttpError(f"CSV record not found: {external_id}", status_code=404)
        return record

    def normalize(self, record: RawRecord) -> NormalizedCompany:
        mapped = record.extras.get("mapped", {})
        name = str(mapped.get("name") or record.external_id)
        website = mapped.get("website")
        industry = mapped.get("industry")
        identifiers = {"csv": record.external_id}
        aliases = [item.strip() for item in mapped.get("alias", "").split(";") if item.strip()]
        products = [item.strip() for item in mapped.get("product", "").split(";") if item.strip()]
        technologies = [
            item.strip() for item in mapped.get("technology", "").split(";") if item.strip()
        ]
        return NormalizedCompany(
            external_id=record.external_id,
            name=name,
            normalized_name=normalize_name(name),
            aliases=aliases,
            description=mapped.get("description"),
            website_url=website,
            primary_domain=normalize_domain(website),
            country_code=normalize_country(mapped.get("country")),
            founded_year=parse_year(mapped.get("founded_year")),
            company_status=mapped.get("status"),
            headquarters_location=mapped.get("headquarters_location"),
            identifiers=identifiers,
            industries=[industry] if industry else [],
            products=products,
            technologies=technologies,
        )

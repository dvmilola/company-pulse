from pathlib import Path

from app.connectors.csv_import.connector import CsvConnector
from app.connectors.csv_import.importer import CsvImportError, parse_csv

FIXTURE = Path(__file__).parent / "fixtures" / "sample_companies.csv"


def test_parse_sample_csv() -> None:
    records, report = parse_csv(FIXTURE.read_bytes(), filename="sample_companies.csv")
    assert report.accepted == 3
    assert report.rejected == 0
    connector = CsvConnector(records)
    company = connector.normalize(records[0])
    assert company.name == "Flutterwave"
    assert company.primary_domain == "flutterwave.com"
    assert company.country_code == "NG"
    assert company.products == ["Payments"]
    assert company.technologies == ["card"]
    assert company.aliases == ["Flutterwave Inc"]


def test_column_mapping_accepts_legal_name() -> None:
    content = b"legalName,url,country_code\nAcme Ltd,https://acme.example,GB\n"
    records, report = parse_csv(
        content,
        column_mapping={
            "name": "legalName",
            "website": "url",
            "country": "country_code",
        },
        filename="mapped.csv",
    )
    assert report.accepted == 1
    assert records[0].extras["mapped"]["name"] == "Acme Ltd"


def test_rejects_bad_rows_with_line_numbers() -> None:
    content = (
        b"name,country,founded_year\n"
        b"Good Co,GB,2001\n"
        b",NG,2010\n"
        b"Bad Country,Narnia,2011\n"
        b"Bad Year,US,year\n"
    )
    records, report = parse_csv(content, filename="bad.csv")
    assert len(records) == 1
    assert report.rejected == 3
    messages = [error.message for error in report.errors]
    assert "missing company name" in messages
    assert any("Narnia" in message for message in messages)
    assert any("founded_year" in message for message in messages)
    assert report.errors[0].row_number == 3


def test_rejects_non_csv_and_empty_files() -> None:
    try:
        parse_csv(b"name\nAcme\n", filename="notes.txt")
        raise AssertionError("expected CsvImportError")
    except CsvImportError as exc:
        assert "only .csv" in str(exc)

    try:
        parse_csv(b"", filename="empty.csv")
        raise AssertionError("expected CsvImportError")
    except CsvImportError as exc:
        assert "empty" in str(exc)

from app.ingestion.normalize import (
    normalize_country,
    normalize_domain,
    normalize_name,
    parse_year,
    payload_hash,
)


def test_normalize_name_strips_suffix_and_punctuation() -> None:
    assert normalize_name("Acme Technologies Limited") == "acme technologies"
    assert normalize_name("ACME TECHNOLOGIES LTD.") == "acme technologies"
    assert normalize_name("  ") is None


def test_normalize_domain_from_url_or_host() -> None:
    assert normalize_domain("https://www.Example.com/about") == "example.com"
    assert normalize_domain("Example.com") == "example.com"
    assert normalize_domain("") is None


def test_normalize_country_to_iso_alpha_2() -> None:
    assert normalize_country("UK") == "GB"
    assert normalize_country("United Kingdom") == "GB"
    assert normalize_country("nga") == "NG"
    assert normalize_country("Nigeria") == "NG"
    assert normalize_country("not-a-country") is None


def test_parse_year() -> None:
    assert parse_year("1998-04-12") == 1998
    assert parse_year(2004) == 2004
    assert parse_year("n/a") is None


def test_payload_hash_is_stable_across_key_order() -> None:
    left = payload_hash({"name": "Acme", "country": "GB"})
    right = payload_hash({"country": "GB", "name": "Acme"})
    assert left == right
    assert left != payload_hash({"name": "Acme", "country": "US"})

import hashlib
import json
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urlparse

import pycountry

LEGAL_SUFFIXES = {
    "ab",
    "ag",
    "bv",
    "co",
    "company",
    "corp",
    "corporation",
    "gmbh",
    "inc",
    "incorporated",
    "limited",
    "llc",
    "llp",
    "ltd",
    "oy",
    "plc",
    "pty",
    "sa",
}

COUNTRY_ALIASES = {
    "uk": "GB",
    "great britain": "GB",
    "united kingdom": "GB",
    "usa": "US",
    "united states": "US",
    "united states of america": "US",
}

WHITESPACE = re.compile(r"\s+")
NON_ALNUM = re.compile(r"[^a-z0-9\s]")


def normalize_name(name: str | None) -> str | None:
    if name is None:
        return None
    cleaned = NON_ALNUM.sub(" ", name.lower())
    tokens = [token for token in WHITESPACE.split(cleaned) if token]
    while tokens and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    if not tokens:
        return None
    return " ".join(tokens)


def normalize_domain(value: str | None) -> str | None:
    if value is None:
        return None
    raw = value.strip().lower()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"http://{raw}"
    host = urlparse(raw).hostname
    if host is None:
        return None
    host = host.removeprefix("www.")
    return host or None


def normalize_country(value: str | None) -> str | None:
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None

    alias = COUNTRY_ALIASES.get(raw.lower())
    if alias:
        return alias

    if len(raw) == 2:
        country = pycountry.countries.get(alpha_2=raw.upper())
        return country.alpha_2 if country else None

    if len(raw) == 3:
        country = pycountry.countries.get(alpha_3=raw.upper())
        return country.alpha_2 if country else None

    lowered = raw.lower()
    for country in pycountry.countries:
        if country.name.lower() == lowered:
            return country.alpha_2
        official = getattr(country, "official_name", None)
        if official and official.lower() == lowered:
            return country.alpha_2
    return None


def parse_year(value: str | int | date | datetime | None) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.year
    if isinstance(value, date):
        return value.year
    if isinstance(value, int):
        return value if 1000 <= value <= 2100 else None

    text = str(value).strip()
    if re.fullmatch(r"\d{4}", text):
        year = int(text)
        return year if 1000 <= year <= 2100 else None

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).year
        except ValueError:
            continue
    return None


def payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

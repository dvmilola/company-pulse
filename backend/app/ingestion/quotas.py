AFRICAN_COUNTRY_CODES = (
    "NG",
    "KE",
    "GH",
    "ZA",
    "EG",
    "MA",
    "SN",
    "TZ",
    "UG",
    "RW",
    "CI",
    "AO",
    "TN",
    "MU",
    "ET",
)

DEFAULT_REGIONAL_TARGETS = {
    "africa": 800,
    "americas": 1500,
    "europe": 1500,
    "asia_pacific": 1000,
    "other": 200,
}

REGION_COUNTRIES = {
    "africa": AFRICAN_COUNTRY_CODES,
    "americas": ("US", "CA", "MX", "BR", "AR", "CL", "CO", "PE"),
    "europe": (
        "GB",
        "DE",
        "FR",
        "NL",
        "IE",
        "LU",
        "CH",
        "SE",
        "IT",
        "ES",
        "BE",
        "AT",
        "DK",
        "NO",
        "FI",
        "PL",
    ),
    "asia_pacific": ("JP", "CN", "IN", "AU", "KR", "SG", "HK", "NZ", "ID", "MY"),
}


def region_for_country(country_code: str | None) -> str:
    if not country_code:
        return "other"
    code = country_code.upper()
    for region, countries in REGION_COUNTRIES.items():
        if code in countries:
            return region
    return "other"


def unused_quota(target: int, actual: int) -> int:
    return max(0, target - actual)


def redistribute_unused(
    regional_targets: dict[str, int],
    regional_actuals: dict[str, int],
    remaining_eligible: dict[str, int],
) -> dict[str, int]:
    """Move unused regional target into regions that still have eligible rows.

    Returns extra slots per region on top of remaining unused quota in that
    region. Does not raise a region's total above remaining eligible rows.
    """
    leftover = 0
    extras = {region: 0 for region in regional_targets}
    for region, target in regional_targets.items():
        leftover += unused_quota(target, regional_actuals.get(region, 0))

    hungry = [
        region
        for region, eligible in remaining_eligible.items()
        if eligible > 0 and regional_actuals.get(region, 0) >= regional_targets.get(region, 0)
    ]
    hungry.extend(
        region
        for region, eligible in remaining_eligible.items()
        if eligible > 0 and region not in hungry
    )
    # Prefer regions that already met their own target last, after regions
    # that still have unused target — those keep their unused first.
    still_short = [
        region
        for region in regional_targets
        if remaining_eligible.get(region, 0) > 0
        and regional_actuals.get(region, 0) < regional_targets.get(region, 0)
    ]
    order = still_short + [region for region in hungry if region not in still_short]
    for region in order:
        if leftover <= 0:
            break
        capacity = remaining_eligible.get(region, 0)
        already_open = unused_quota(
            regional_targets.get(region, 0), regional_actuals.get(region, 0)
        )
        take = min(leftover, max(0, capacity - already_open))
        extras[region] += take
        leftover -= take
    return extras

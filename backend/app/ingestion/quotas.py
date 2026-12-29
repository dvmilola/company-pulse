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
    "BW",
    "ZM",
    "ZW",
    "NA",
    "MZ",
    "CM",
    "DZ",
    "LY",
    "MW",
    "BJ",
    "BF",
    "ML",
    "NE",
    "GN",
    "LS",
    "SZ",
    "CD",
    "CG",
    "GA",
    "GM",
    "SL",
    "LR",
    "BI",
    "SO",
    "SS",
    "ER",
    "DJ",
    "CV",
    "ST",
    "GQ",
    "TD",
    "CF",
    "GW",
)

DEFAULT_REGIONAL_TARGETS = {
    "africa": 800,
    "americas": 1500,
    "europe": 1500,
    "asia_pacific": 1000,
    "other": 200,
}

BASELINE_MAX_RECORDS = 5000

REGION_COUNTRIES = {
    "africa": AFRICAN_COUNTRY_CODES,
    "americas": (
        "US",
        "CA",
        "MX",
        "BR",
        "AR",
        "CL",
        "CO",
        "PE",
        "UY",
        "PY",
        "EC",
        "VE",
        "BO",
        "CR",
        "PA",
        "GT",
        "HN",
        "SV",
        "NI",
        "DO",
        "JM",
        "TT",
        "BS",
    ),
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
        "PT",
        "GR",
        "CZ",
        "HU",
        "RO",
        "BG",
        "SK",
        "SI",
        "HR",
        "EE",
        "LV",
        "LT",
        "IS",
        "MT",
        "CY",
        "UA",
        "RS",
        "TR",
    ),
    "asia_pacific": (
        "JP",
        "CN",
        "IN",
        "AU",
        "KR",
        "SG",
        "HK",
        "NZ",
        "ID",
        "MY",
        "TH",
        "VN",
        "PH",
        "TW",
        "PK",
        "BD",
        "LK",
        "KH",
        "MM",
        "NP",
        "FJ",
        "AE",
        "SA",
        "IL",
        "QA",
        "KW",
    ),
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


class QuotaBook:
    def __init__(
        self,
        regional_targets: dict[str, int],
        max_records: int,
        actuals: dict[str, int] | None = None,
        extras: dict[str, int] | None = None,
        quota_skipped: dict[str, int] | None = None,
        phase: str = "fill",
        staged: int = 0,
    ) -> None:
        self.targets = dict(regional_targets)
        self.max_records = max_records
        self.actuals = {region: int(actuals.get(region, 0)) for region in regional_targets} if actuals else {
            region: 0 for region in regional_targets
        }
        self.extras = {region: int(extras.get(region, 0)) for region in regional_targets} if extras else {
            region: 0 for region in regional_targets
        }
        self.quota_skipped = (
            {region: int(quota_skipped.get(region, 0)) for region in regional_targets}
            if quota_skipped
            else {region: 0 for region in regional_targets}
        )
        self.phase = phase
        self.staged = staged

    def cap_for(self, region: str) -> int:
        return self.targets.get(region, 0) + self.extras.get(region, 0)

    def allow(self, country_code: str | None) -> bool:
        if self.staged >= self.max_records:
            return False
        region = region_for_country(country_code)
        return self.actuals.get(region, 0) < self.cap_for(region)

    def take(self, country_code: str | None) -> str:
        region = region_for_country(country_code)
        self.actuals[region] = self.actuals.get(region, 0) + 1
        self.staged += 1
        return region

    def note_quota_skip(self, country_code: str | None) -> None:
        region = region_for_country(country_code)
        self.quota_skipped[region] = self.quota_skipped.get(region, 0) + 1

    def begin_redistribution(self) -> bool:
        extras = redistribute_unused(self.targets, self.actuals, self.quota_skipped)
        added = sum(extras.values())
        if added <= 0 or self.staged >= self.max_records:
            return False
        for region, extra in extras.items():
            self.extras[region] = self.extras.get(region, 0) + extra
        self.phase = "redistribute"
        for region in self.quota_skipped:
            self.quota_skipped[region] = 0
        return True

    def snapshot(self) -> dict[str, object]:
        return {
            "phase": self.phase,
            "staged": self.staged,
            "actuals": self.actuals,
            "extras": self.extras,
            "quota_skipped": self.quota_skipped,
            "targets": self.targets,
        }


def default_targets(
    overrides: dict[str, int] | None = None,
    max_records: int | None = None,
) -> dict[str, int]:
    if max_records and max_records != BASELINE_MAX_RECORDS:
        scale = max_records / BASELINE_MAX_RECORDS
        targets = {region: int(value * scale) for region, value in DEFAULT_REGIONAL_TARGETS.items()}
        drift = max_records - sum(targets.values())
        targets["other"] = max(0, targets["other"] + drift)
    else:
        targets = dict(DEFAULT_REGIONAL_TARGETS)
    if overrides:
        for key, value in overrides.items():
            if key in targets and isinstance(value, int) and value >= 0:
                targets[key] = value
    return targets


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

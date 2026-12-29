# Organisations with an official website. Keyset pagination, not OFFSET.
SEED_ORGANISATIONS = """
SELECT DISTINCT ?item WHERE {{
  ?item wdt:P31/wdt:P279* wd:Q43229 .
  ?item wdt:P856 ?website .
  {country_clause}
  {after_clause}
}}
ORDER BY ?item
LIMIT {limit}
"""

# Used only when SPARQL is unavailable. Each query is sent to wbsearchentities.
DISCOVERY_SEARCH_QUERIES = (
    "technology company",
    "software company",
    "financial services company",
    "telecommunications company",
    "retail company",
    "manufacturing company",
    "energy company",
    "pharmaceutical company",
    "media company",
    "logistics company",
)

# Kept for fixture tests. Discovery no longer returns only this list.
FALLBACK_SEED_QIDS = ["Q312", "Q95", "Q2283", "Q3884", "Q380"]

# ISO 3166-1 alpha-2 to Wikidata country item. Missing codes mean the
# country filter is omitted rather than guessed.
COUNTRY_QIDS = {
    "US": "Q30",
    "GB": "Q145",
    "NG": "Q1033",
    "KE": "Q114",
    "GH": "Q117",
    "ZA": "Q258",
    "EG": "Q79",
    "MA": "Q1028",
    "SN": "Q1041",
    "TZ": "Q924",
    "UG": "Q1036",
    "RW": "Q1037",
    "CI": "Q1008",
    "AO": "Q916",
    "TN": "Q948",
    "MU": "Q1027",
    "ET": "Q115",
    "DE": "Q183",
    "FR": "Q142",
    "CA": "Q16",
    "IN": "Q668",
    "JP": "Q17",
    "CN": "Q148",
    "AU": "Q408",
    "BR": "Q155",
    "NL": "Q55",
    "IE": "Q27",
}

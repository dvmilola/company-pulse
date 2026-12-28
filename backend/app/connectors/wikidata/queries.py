# Organisations with an official website. Used as a seed ingest, not as search.
SEED_ORGANISATIONS = """
SELECT DISTINCT ?item WHERE {{
  ?item wdt:P31/wdt:P279* wd:Q43229 .
  ?item wdt:P856 ?website .
}}
LIMIT {limit}
OFFSET {offset}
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

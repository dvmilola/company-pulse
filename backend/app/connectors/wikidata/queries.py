# Organisations with an official website. Used later as a seed ingest, not as search.
SEED_ORGANISATIONS = """
SELECT DISTINCT ?item WHERE {{
  ?item wdt:P31/wdt:P279* wd:Q43229 .
  ?item wdt:P856 ?website .
}}
LIMIT {limit}
OFFSET {offset}
"""

# Apple, Google, Microsoft, Amazon, Meta. Used for the local seed ingest.
FALLBACK_SEED_QIDS = ["Q312", "Q95", "Q2283", "Q3884", "Q380"]


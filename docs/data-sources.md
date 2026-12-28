# Data sources

## Wikidata

- Coverage: global, uneven. Well-known firms are more complete than small local companies.
- Auth: none.
- Search: Wikidata `wbsearchentities`. Related country codes and industry labels also come from `wbgetentities`. SPARQL is reserved for a later seed list, not fuzzy name search.
- Stored raw record: `wbgetentities` JSON.
- Licence: CC0.
- Limits: public API. The connector sends a User-Agent and retries 429/5xx.

Missing Wikidata fields do not mean the company lacks that attribute in the real world.

## CSV

Coming in the next slice. Imports need a known schema and a dataset we are allowed to use.

## GitHub and Companies House

Registered in `data_sources`, still disabled. GitHub needs polite rate-limit handling. Companies House needs an API key.

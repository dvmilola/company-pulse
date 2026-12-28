# Data sources

## Wikidata

- Coverage: global, uneven. Well-known firms are more complete than small local companies.
- Auth: none.
- Search: Wikidata `wbsearchentities`. Related country codes and industry labels also come from `wbgetentities`. The current seed uses a short list of known organisation ids, because the public SPARQL endpoint stalls from this environment.
- Stored raw record: `wbgetentities` JSON.
- Licence: CC0.
- Limits: public API. The connector sends a User-Agent and retries 429/5xx.

Missing Wikidata fields do not mean the company lacks that attribute in the real world.

## CSV

- Coverage: whatever the uploaded file contains.
- Auth: none for the parser. Upload will sit behind admin auth later.
- Required field: a company name, either as `name` or a mapped column such as `legalName`.
- Optional fields: `external_id`, `website`, `country`, `description`, `industry`, `founded_year`, `status`, `headquarters_location`.
- Limits: UTF-8 `.csv`, 5 MB, 10,000 rows.
- Invalid rows are rejected with a line number. Valid rows still import.
- If `external_id` is missing, the importer builds one from the normalised name, domain, and country so a re-run does not invent a new id.
- The sample fixture is a small demo file of public company websites, not a licensed commercial dump.

## GitHub and Companies House

Registered in `data_sources`, still disabled. GitHub needs polite rate-limit handling. Companies House needs an API key.

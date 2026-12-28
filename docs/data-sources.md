# Data sources

## Wikidata

- Coverage: global, uneven. Well-known firms are more complete than small local companies.
- Auth: none.
- Search: Wikidata `wbsearchentities`. Related country codes and industry labels also come from `wbgetentities`. Seed discovery uses paginated SPARQL (`LIMIT`/`OFFSET`) with an 8s timeout. If SPARQL fails, discovery falls back to a documented `wbsearchentities` query list. It does not shrink to five hardcoded ids. Fetch uses batched `wbgetentities` (up to 50 ids). Pagination offset is stored in `ingestion_cursors`.
- Stored raw record: `wbgetentities` JSON.
- Licence: CC0.
- Limits: public API. The connector sends a User-Agent and retries 429/5xx.

Missing Wikidata fields do not mean the company lacks that attribute in the real world.

## CSV

- Coverage: whatever the uploaded file contains.
- Auth: none for the parser. Upload will sit behind admin auth later.
- Required field: a company name, either as `name` or a mapped column such as `legalName`.
- Optional fields: `external_id`, `website`, `country`, `description`, `industry`, `founded_year`, `status`, `headquarters_location`, `product`, `technology`, `alias`. Semicolon-separated lists are allowed for product, technology, and alias.
- Limits: UTF-8 `.csv`, 5 MB, 10,000 rows.
- Invalid rows are rejected with a line number. Valid rows still import.
- If `external_id` is missing, the importer builds one from the normalised name, domain, and country so a re-run does not invent a new id.
- The sample fixture is a small demo file of public company websites, not a licensed commercial dump.

## GitHub

- Coverage: public GitHub organisations returned by the search API. This is not a company census.
- Auth: optional `GITHUB_TOKEN`. Unauthenticated use stays small.
- Fetch: `GET /orgs/{org}` plus `GET /orgs/{org}/topics`. The stored payload keeps both responses.
- Identifier: `github` = org login.
- Website comes from `blog` when it is a URL. Country is left empty even if `location` is present.
- Technologies come from org topics. Founded year is left empty.
- Licence: GitHub API terms.

## Companies House

- Coverage: the UK register only.
- Auth: `COMPANIES_HOUSE_API_KEY` as HTTP basic-auth username. Jobs refuse to start without it.
- Fetch: `GET /company/{number}` from `api.company-information.service.gov.uk`.
- Search: `/search/companies` with `start_index` pagination. Default seed query is `limited`.
- Identifier: `companies_house` = company number. Country is `GB`.
- Industries are SIC codes from the profile. Website, products, and technologies stay empty.
- Licence: Open Government Licence. Attribution stays on the source row.

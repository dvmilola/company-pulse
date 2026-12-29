# Data sources

## Wikidata

- Coverage: global, uneven. Well-known firms are more complete than small local companies.
- Auth: none.
- Search: Wikidata `wbsearchentities`. Related country codes and industry labels also come from `wbgetentities`. Discovery runs use scoped SPARQL with keyset pagination (`ORDER BY ?item`, `FILTER(?item > last)`). If SPARQL fails, discovery falls back to a documented `wbsearchentities` query list. It does not shrink to five hardcoded ids. Fetch uses batched `wbgetentities` (up to 50 ids). Each discovery run stores its own cursor. The old global `ingestion_cursors` seed offset still exists for legacy seed jobs.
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

## GLEIF

- Coverage: legal entities that obtained an LEI. This is not a census of companies in any country, and it is not CAC/BRS/CIPC coverage for African firms.
- Auth: none. Bulk ingest uses a local Golden Copy CSV, not `api.gleif.org`.
- Pin: register a local path. CompanyPulse stores version label, source URL, SHA-256, downloaded_at, licence (CC0), byte size, and path. A run is pinned to that checksum. Pause/resume re-opens the same file.
- Stored raw record: the Golden Copy row as JSON. A later file version becomes a new observation on the same LEI identity.
- Identifier: `lei` = 20-character LEI. Country comes from `Entity.LegalJurisdiction` (first two letters) or the legal/headquarters address country.
- Entity type: `legal_entity`. Website, products, and technologies stay empty.
- Limits: admin-triggered. Default regional targets for a 5,000-record run are Africa 800, Americas 1,500, Europe 1,500, Asia-Pacific 1,000, other 200. A 25,000- or 100,000-record run scales those targets. Unused target redistributes to regions that still have eligible rows. Inactive rows are skipped unless the run sets `include_inactive`. Direct and ultimate parent LEIs are stored as relationship facts when the Golden Copy row has them. A delta run against a prior pin hashes Golden Copy rows once per version; unchanged LEIs do not consume quota.

## SEC EDGAR

- Coverage: US public issuers and some foreign issuers that file with the SEC. This is not a census of US companies.
- Auth: none for a local submissions zip. Live `data.sec.gov` requires a User-Agent and is capped at about 10 requests per second. Bulk ingest does not call that API.
- Pin: register a local zip or JSON directory. The run stores SHA-256 and fails if the file changes.
- Stored raw record: the CIK submissions JSON.
- Identifier: `cik` (10-digit) and `ticker` when the file has one. Country is `US` for US state addresses. Website stays empty unless the file has a URL, which this slice does not map.
- Entity type: `operating_company`. SIC description is stored as an industry when present.
- Licence: US government work, public domain. Attribution stays on the source row.

## Companies House

- Coverage: the UK register only.
- Auth: `COMPANIES_HOUSE_API_KEY` as HTTP basic-auth username. Jobs refuse to start without it.
- Fetch: `GET /company/{number}` from `api.company-information.service.gov.uk`.
- Search: `/search/companies` with `start_index` pagination. Default seed query is `limited`.
- Identifier: `companies_house` = company number. Country is `GB`.
- Industries are SIC codes from the profile. Website, products, and technologies stay empty.
- Licence: Open Government Licence. Attribution stays on the source row.

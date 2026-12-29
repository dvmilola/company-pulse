# Architecture notes

Working notes for the first build. The longer spec is in the original project write-up; this file is what I am actually implementing against.

## Shape

Modular monolith.

- `frontend/` talks only to the FastAPI API
- `backend/` owns auth, companies, ingestion, and later search/ML
- Postgres is the system of record. Local Compose uses the `pgvector/pgvector:pg16` image so vector search can land later without swapping databases.
- `pg_trgm` is enabled for name similarity during duplicate review and for GIN indexes on company name search. It is not used to auto-merge companies or to rank “global search”.
- A worker process picks up jobs from a Postgres table. A second worker is another `python -m app.workers` process; claim uses `FOR UPDATE SKIP LOCKED`.

No Redis, no Celery, no microservices until the current setup is actually too slow or awkward.

## Data layers

Layers, kept apart on purpose:

1. Source identity (`company_source_records`): one row per provider entity (`data_source_id` + `external_id`). `company_id` stays null until the record is linked.
2. Immutable observations (`company_source_observations`): each distinct payload hash for that identity, with `observed_at` and the original raw JSON. A later version inserts a new observation. It does not overwrite the previous payload or create a new company.
3. Canonical company rows, plus identifiers, domains, industries, and `company_field_facts` that point at an observation. First non-empty value wins on the company row. Later matching values are stored as `match`. Disagreements are stored as `conflict`.
4. Model output, later, with `assignment_method` and confidence. Source-provided industries use `assignment_method = source`.

If a field is missing, the UI should say it is missing. It should not invent a value.

Normalisation writes a second copy of names, domains, countries, and years. The raw payload stays as received. A normalised name is a search key. It is not enough to merge two companies.

## First connectors

- Wikidata: `wbsearchentities` for name search, batched `wbgetentities` for raw records and related labels. Discovery runs use scoped SPARQL keyset pagination with a `wbsearchentities` fallback and a per-run cursor.
- CSV: licensed or public dumps with a known schema

GitHub and Companies House connectors are enabled. GitHub uses the public REST API. Companies House uses the official register API and requires `COMPANIES_HOUSE_API_KEY`.

GLEIF bulk ingest reads a pinned local Golden Copy CSV. The run stores the file path, SHA-256, version label, and licence. If the file is missing or the checksum changes, the run fails instead of reading a different file. Staging applies regional quota targets (Africa is a target, not a floor). Unused quota redistributes on a second file pass. Ingest reads the staged row payload; it does not call the live GLEIF API. GLEIF rows are `legal_entity`. Parent LEIs from the Golden Copy become `company_relationships` facts. They do not create or merge companies. Ingest commits in chunks of 50.

The 5,000-record target is 5,000 ingested GLEIF legal entities. Slice C raises the run cap to 25,000 with the same quota machinery scaled to the cap. Slice D raises it to 100,000 and can compare a new Golden Copy pin against a prior pin: unchanged LEIs are skipped, changed LEIs restage the existing candidate, new LEIs are COPY-inserted, and LEIs missing from the new file are not deleted. SEC EDGAR submissions are a separate pinned bulk source of operating companies.

## Entity resolution in v1

Auto-link only on:

- the same source identifier already stored for that company
- an identifier value such as a Wikidata id or LEI

Domain matches stay unlinked until the domain is verified. Name similarity is not enough to merge two companies. Bad merges poison search, profiles, and later recommendations.

## Jobs

Ingestion is slow and depends on other people's APIs, so it does not run inside the request that starts it. The API creates a job row. The worker runs it, writes logs, and can retry.

Re-running the same provider payload must not create a second company or a second observation. A changed payload creates a new observation on the same source record.

`entity_type` is `legal_entity`, `operating_company`, `technology_organisation`, or `unknown`. Legal entities are not labelled as operating companies.

Admin metrics describe imported rows. They are not a global coverage claim.

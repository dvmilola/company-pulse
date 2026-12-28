# Architecture notes

Working notes for the first build. The longer spec is in the original project write-up; this file is what I am actually implementing against.

## Shape

Modular monolith.

- `frontend/` talks only to the FastAPI API
- `backend/` owns auth, companies, ingestion, and later search/ML
- Postgres is the system of record. Local Compose uses the `pgvector/pgvector:pg16` image so vector search can land later without swapping databases.
- `pg_trgm` is enabled for name similarity during duplicate review. It is not used to auto-merge companies.
- A worker process picks up jobs from a Postgres table

No Redis, no Celery, no microservices until the current setup is actually too slow or awkward.

## Data layers

Three layers, kept apart on purpose:

1. Raw source records (`company_source_records.raw_payload`). `company_id` stays null until the record is linked.
2. Canonical company rows, plus identifiers, domains, and industries that point back to a source record.
3. Model output, later, with `assignment_method` and confidence. Source-provided industries use `assignment_method = source`.

If a field is missing, the UI should say it is missing. It should not invent a value.

Normalisation writes a second copy of names, domains, countries, and years. The raw payload stays as received. A normalised name is a search key. It is not enough to merge two companies.

## First connectors

- Wikidata: `wbsearchentities` for name search, batched `wbgetentities` for raw records and related labels. Seed discovery is paginated SPARQL with a `wbsearchentities` fallback and an ingestion cursor.
- CSV: licensed or public dumps with a known schema

GitHub and Companies House connectors are enabled. GitHub uses the public REST API. Companies House uses the official register API and requires `COMPANIES_HOUSE_API_KEY`.

## Entity resolution in v1

Auto-link only on:

- the same source identifier already stored for that company
- an identifier value such as a Wikidata id or LEI

Domain matches stay unlinked until the domain is verified. Name similarity is not enough to merge two companies. Bad merges poison search, profiles, and later recommendations.

## Jobs

Ingestion is slow and depends on other people's APIs, so it does not run inside the request that starts it. The API creates a job row. The worker runs it, writes logs, and can retry.

Re-running the same provider record must not create a second company or a second copy of the same payload.

# CompanyPulse

CompanyPulse is a company research tool. It pulls public records from a few sources, keeps the original payload, and shows a profile that says where each fact came from.

The repo is at the start. Postgres runs in Docker. An admin can queue Wikidata or CSV ingestion. A worker writes source records and canonical companies. Signed-in users can search those companies.

## The problem I am trying to solve

Company data is split across registries, Wikidata, GitHub, and CSV dumps. The same firm shows up under different names. Sources disagree on status, website, and industry. Most search tools also hide where a claim came from.

I want a system that:

- stores the raw source record
- builds a canonical company from those records
- keeps AI output separate from sourced facts

## Planned stack

- API: FastAPI, SQLAlchemy, Alembic, Postgres
- UI: React, TypeScript, Vite
- Local run: Docker Compose

Wikidata and CSV import should work without paid keys. GitHub, Companies House, and the LLM analyst come later and will read keys from the environment.

## Local database

```bash
cp .env.example .env
docker compose up -d db
```

That starts Postgres 16 with `pgvector` and `pg_trgm`. The API, worker, and UI still run on the host.

## Local API

Needs Python 3.12 or newer.

```bash
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In a second terminal, start the worker:

```bash
cd backend
source .venv/bin/activate
python -m app.workers
```

A second worker is the same command in another terminal. Jobs are claimed with `FOR UPDATE SKIP LOCKED`, so two processes will not take the same job.

In a third terminal, start the UI:

```bash
cd frontend
npm install
npm run dev
```

The UI is at `http://localhost:5173`. Vite proxies `/api` to the local FastAPI process.

- `GET /health` means the process is up
- `GET /ready` means it can talk to Postgres
- `POST /api/v1/auth/register` and `/login` return access and refresh tokens
- The first registered account is an admin, so a local install has someone who can run ingestion later
- `POST /api/v1/admin/ingestion/csv` queues a CSV import
- `POST /api/v1/admin/ingestion/jobs` queues a Wikidata ingest
- `GET /api/v1/companies?q=` searches imported records by name, alias, or domain (`ILIKE`). Trigram indexes speed that up; they do not rank results or claim global coverage.
- `POST /api/v1/admin/discovery/runs` starts a scoped discovery run with its own cursor
- `POST /api/v1/admin/discovery/gleif/versions` pins a local GLEIF Golden Copy by path and SHA-256
- A GLEIF discovery run can stage up to 100,000 legal entities from that pinned file. Pass `prior_golden_copy_version_id` to skip unchanged LEIs against an earlier pin. It does not download the Golden Copy itself.
- `POST /api/v1/admin/discovery/sec/versions` pins a local SEC submissions zip. Those rows are operating companies, not legal entities.

Tests use the `companypulse_test` database, not the live `companypulse` database.

A sample CSV lives at `backend/tests/fixtures/sample_companies.csv`.

## Status

Local UI for register, login, company search, sourced profiles, and admin ingestion. Semantic search and the LLM analyst are not in this slice.

## Limits I am not going to paper over

Missing data does not mean a company does not exist. Coverage depends on the connectors that are actually wired up. AI labels, when they exist, are inferred. They are not official company statements.

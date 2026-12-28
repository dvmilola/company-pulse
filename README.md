# CompanyPulse

CompanyPulse is a company research tool. It pulls public records from a few sources, keeps the original payload, and shows a profile that says where each fact came from.

The repo is at the start. Postgres runs in Docker. The API can register users. Wikidata and CSV connectors can turn source records into the shared company shape. Nothing is written to the company tables yet.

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

That starts Postgres 16 with `pgvector` and `pg_trgm`. The API and UI will join Compose once those apps exist.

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

- `GET /health` means the process is up
- `GET /ready` means it can talk to Postgres
- `POST /api/v1/auth/register` and `/login` return access and refresh tokens
- The first registered account is an admin, so a local install has someone who can run ingestion later

## Status

Database, auth, company schema, normalisation, Wikidata, and CSV import. No ingestion worker or UI yet.

## Limits I am not going to paper over

Missing data does not mean a company does not exist. Coverage depends on the connectors that are actually wired up. AI labels, when they exist, are inferred. They are not official company statements.

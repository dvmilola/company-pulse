# CompanyPulse

CompanyPulse is a company research tool. It pulls public records from a few sources, keeps the original payload, and shows a profile that says where each fact came from.

The repo is at the start. This commit only has the project notes, ignore rules, and example env vars. Next is Docker, Postgres, and a FastAPI skeleton.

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

## Status

Not runnable yet.

## Limits I am not going to paper over

Missing data does not mean a company does not exist. Coverage depends on the connectors that are actually wired up. AI labels, when they exist, are inferred. They are not official company statements.

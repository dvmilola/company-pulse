# CompanyPulse product notes

Short version of the MVP I am building toward. Full research ideas (clustering, founder graphs, paid data) stay out of the first release.

## Who it is for

People who need to look up companies and see the evidence: investors, ecosystem operators, strategy teams, researchers.

## First release

- Register and sign in
- Ingest from Wikidata and CSV
- Search and filter companies
- Open a profile with sources and timestamps
- Admin view of ingestion jobs

Later, still in the MVP if the first slice is solid:

- GitHub and Companies House connectors
- Duplicate review
- Semantic search and similar companies
- Watchlists and change history
- An analyst that answers from retrieved records and cites them

## Rules I am keeping

- Keep the original source payload
- Do not treat model output as an official fact
- Do not scrape sites against their terms
- Do not claim worldwide coverage
- Do not auto-merge companies on name similarity alone

## Done for the first slice

A user can create an account, an admin can ingest a small public dataset, and anyone signed in can search those companies and open a sourced profile.

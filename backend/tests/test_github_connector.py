import json
from pathlib import Path

from app.connectors.base.schemas import RawRecord
from app.connectors.github.connector import GitHubConnector

FIXTURE = Path(__file__).parent / "fixtures" / "github_org.json"


def test_normalize_github_org_fixture() -> None:
    payload = json.loads(FIXTURE.read_text())
    company = GitHubConnector().normalize(
        RawRecord(external_id="github", payload=payload)
    )
    assert company.name == "GitHub"
    assert company.identifiers["github"] == "github"
    assert company.primary_domain == "github.com"
    assert company.country_code is None
    assert company.founded_year is None
    assert "git" in company.technologies


def test_github_source_info_declares_terms() -> None:
    info = GitHubConnector().source_info()
    assert info.name == "github"
    assert "GitHub API" in info.licence

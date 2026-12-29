from pathlib import Path

import pytest

from app.ingestion.quotas import (
    DEFAULT_REGIONAL_TARGETS,
    default_targets,
    redistribute_unused,
    region_for_country,
)
from app.ingestion.source_files import (
    SourceFileUnavailable,
    require_pinned_file,
    sha256_file,
)


def test_require_pinned_file_accepts_matching_checksum(tmp_path: Path) -> None:
    path = tmp_path / "golden.csv"
    path.write_text("lei,name\n1,Acme\n")
    digest = sha256_file(path)
    assert require_pinned_file(path, digest) == path


def test_require_pinned_file_rejects_missing_and_mismatch(tmp_path: Path) -> None:
    missing = tmp_path / "gone.csv"
    with pytest.raises(SourceFileUnavailable, match="missing"):
        require_pinned_file(missing, "abc")
    path = tmp_path / "golden.csv"
    path.write_text("lei,name\n1,Acme\n")
    with pytest.raises(SourceFileUnavailable, match="checksum"):
        require_pinned_file(path, "0" * 64)


def test_unused_african_target_redistributes() -> None:
    extras = redistribute_unused(
        DEFAULT_REGIONAL_TARGETS,
        {"africa": 200, "americas": 1500, "europe": 1500, "asia_pacific": 1000, "other": 200},
        {"africa": 0, "americas": 400, "europe": 0, "asia_pacific": 0, "other": 0},
    )
    assert extras["americas"] == 400
    assert extras["africa"] == 0


def test_more_jurisdictions_map_to_regions() -> None:
    assert region_for_country("BW") == "africa"
    assert region_for_country("TH") == "asia_pacific"
    assert region_for_country("UY") == "americas"
    assert region_for_country("PT") == "europe"


def test_default_targets_scale_with_25k_cap() -> None:
    targets = default_targets(max_records=25000)
    assert targets["africa"] == 4000
    assert sum(targets.values()) == 25000
    custom = default_targets({"africa": 10}, max_records=25000)
    assert custom["africa"] == 10


def test_default_targets_scale_with_100k_cap() -> None:
    targets = default_targets(max_records=100000)
    assert targets["africa"] == 16000
    assert sum(targets.values()) == 100000

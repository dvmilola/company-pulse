import hashlib
from pathlib import Path


class SourceFileUnavailable(Exception):
    """Pinned bulk file is missing, unreadable, or the checksum does not match."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def require_pinned_file(path: Path, expected_sha256: str) -> Path:
    if not path.is_file():
        raise SourceFileUnavailable(f"pinned source file is missing: {path}")
    digest = sha256_file(path)
    if digest.lower() != expected_sha256.lower():
        raise SourceFileUnavailable(
            f"pinned source file checksum does not match for {path}"
        )
    return path


ACTIVE_RUN_STATUSES = ("queued", "running", "paused")

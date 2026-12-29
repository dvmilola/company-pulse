import os

_TEST_URL = os.environ.get(
    "COMPANYPULSE_TEST_DATABASE_URL",
    "postgresql+psycopg://companypulse:companypulse@localhost:5432/companypulse_test",
)
if _TEST_URL.rstrip("/").endswith("/companypulse"):
    raise RuntimeError("tests must not use the live companypulse database")
os.environ["DATABASE_URL"] = _TEST_URL

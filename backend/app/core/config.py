from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://companypulse:companypulse@localhost:5432/companypulse"
    )
    jwt_secret: str = "dev-only-change-me"
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 7
    github_token: str | None = None
    companies_house_api_key: str | None = None
    gleif_cache_dir: str = "data/bulk"


settings = Settings()

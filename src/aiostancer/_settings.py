from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class StancerSettings(BaseSettings):
    """Connection settings, read from the `STANCER_*` environment variables."""

    model_config = SettingsConfigDict(env_prefix="STANCER_", extra="ignore")

    secret_key: SecretStr | None = None
    api_url: str = "https://api.stancer.com"
    timeout: float = 60.0
    page_size: int = 100
    retry_attempts: int = 5
    retry_timeout: float | None = 120.0
    retry_wait_initial: float = 0.5
    retry_wait_max: float = 30.0
    user_agent: str = "aiostancer"

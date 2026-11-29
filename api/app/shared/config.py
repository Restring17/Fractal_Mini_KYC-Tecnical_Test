"""Settings read from environment variables (RNF-24)."""

from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings. Unknown variables are ignored; invalid values fail at startup."""

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    mysql_host: str = Field(default="localhost", min_length=1)
    mysql_port: int = Field(default=3306, ge=1, le=65535)
    mysql_database: str = Field(default="mini_kyc", min_length=1)
    mysql_user: str = Field(default="mini_kyc", min_length=1)
    mysql_password: SecretStr = SecretStr("")
    db_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    db_pool_max_size: int = Field(default=5, ge=1, le=50)
    allowed_origins: Annotated[tuple[str, ...], NoDecode] = ()

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated list (`ALLOWED_ORIGINS=http://a,http://b`)."""
        if isinstance(value, str):
            return tuple(origin.strip() for origin in value.split(",") if origin.strip())
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _reject_wildcard(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """CORS is an allow-list (RNF-14): a wildcard would accept any site."""
        if "*" in value:
            raise ValueError("ALLOWED_ORIGINS must list explicit origins, not '*'")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()

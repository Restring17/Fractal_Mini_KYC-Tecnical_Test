"""Settings read from environment variables (RNF-24)."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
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
    # Document extraction (RNF-22). The key is checked when the provider is created.
    ocr_provider: Literal["gemini"] = "gemini"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    # FAQ assistant. The similarity is a starting point to calibrate (T-26).
    gemini_embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    faq_min_similarity: float = Field(default=0.6, ge=0, le=1, allow_inf_nan=False)
    # Evaluation thresholds (RF-VER-18, RF-ONB-10). Defaults to calibrate with real photos (T-26).
    score_reject: int = Field(default=60, ge=0, le=100)
    score_verify: int = Field(default=85, ge=0, le=100)
    sharpness_min: float = Field(default=60.0, ge=0, allow_inf_nan=False)
    sharpness_optimal: float = Field(default=120.0, ge=0, allow_inf_nan=False)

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

    @model_validator(mode="after")
    def _check_threshold_order(self) -> Self:
        """A rejection or minimum threshold above its pair would make a status unreachable."""
        if self.score_reject > self.score_verify:
            raise ValueError("SCORE_REJECT must not exceed SCORE_VERIFY")
        if self.sharpness_min > self.sharpness_optimal:
            raise ValueError("SHARPNESS_MIN must not exceed SHARPNESS_OPTIMAL")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()

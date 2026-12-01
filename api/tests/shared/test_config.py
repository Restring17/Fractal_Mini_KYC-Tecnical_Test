import pytest
from pydantic import ValidationError

from app.shared.config import Settings, get_settings


def test_defaults_point_to_local_mysql(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert settings.mysql_host == "localhost"
    assert settings.mysql_port == 3306
    assert settings.mysql_database == "mini_kyc"


def test_reads_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "db.internal")
    monkeypatch.setenv("MYSQL_PORT", "3307")
    monkeypatch.setenv("MYSQL_PASSWORD", "s3cret")

    settings = Settings()

    assert settings.mysql_host == "db.internal"
    assert settings.mysql_port == 3307
    assert settings.mysql_password.get_secret_value() == "s3cret"


def test_password_is_not_shown_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYSQL_PASSWORD", "s3cret")

    assert "s3cret" not in repr(Settings())


@pytest.mark.parametrize(
    ("name", "value"), [("MYSQL_PORT", "0"), ("MYSQL_PORT", "abc"), ("MYSQL_HOST", "")]
)
def test_invalid_values_fail_fast(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()

    assert get_settings() is get_settings()


def test_allowed_origins_default_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)

    assert Settings().allowed_origins == ()


def test_allowed_origins_are_read_as_a_comma_separated_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", " http://localhost:5173 , http://localhost:8080,, ")

    assert Settings().allowed_origins == ("http://localhost:5173", "http://localhost:8080")


def test_allowed_origins_accept_a_sequence() -> None:
    settings = Settings(allowed_origins=("https://web.example",))

    assert settings.allowed_origins == ("https://web.example",)


def test_allowed_origins_reject_a_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173,*")

    with pytest.raises(ValidationError, match="explicit origins"):
        Settings()


THRESHOLD_VARIABLES = ("SCORE_REJECT", "SCORE_VERIFY", "SHARPNESS_MIN", "SHARPNESS_OPTIMAL")


def test_evaluation_thresholds_default_to_the_calibrated_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in THRESHOLD_VARIABLES:
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert (settings.score_reject, settings.score_verify) == (60, 85)
    assert (settings.sharpness_min, settings.sharpness_optimal) == (190.0, 300.0)


def test_evaluation_thresholds_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORE_REJECT", "50")
    monkeypatch.setenv("SCORE_VERIFY", "90")
    monkeypatch.setenv("SHARPNESS_MIN", "40.5")
    monkeypatch.setenv("SHARPNESS_OPTIMAL", "300")

    settings = Settings()

    assert (settings.score_reject, settings.score_verify) == (50, 90)
    assert (settings.sharpness_min, settings.sharpness_optimal) == (40.5, 300.0)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SCORE_REJECT", "-1"),
        ("SCORE_VERIFY", "101"),
        ("SCORE_REJECT", "abc"),
        ("SHARPNESS_MIN", "-0.1"),
        ("SHARPNESS_OPTIMAL", "inf"),
        ("SHARPNESS_OPTIMAL", "nan"),
    ],
)
def test_evaluation_thresholds_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    ("low", "high", "values"),
    [
        ("SCORE_REJECT", "SCORE_VERIFY", ("86", "85")),
        ("SHARPNESS_MIN", "SHARPNESS_OPTIMAL", ("121", "120")),
    ],
)
def test_evaluation_thresholds_must_be_ordered(
    monkeypatch: pytest.MonkeyPatch, low: str, high: str, values: tuple[str, str]
) -> None:
    monkeypatch.setenv(low, values[0])
    monkeypatch.setenv(high, values[1])

    with pytest.raises(ValidationError, match=low):
        Settings()


def test_equal_thresholds_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in zip(THRESHOLD_VARIABLES, ("70", "70", "100", "100"), strict=True):
        monkeypatch.setenv(name, value)

    settings = Settings()

    assert settings.score_reject == settings.score_verify == 70
    assert settings.sharpness_min == settings.sharpness_optimal == 100.0


EXTRACTION_VARIABLES = ("OCR_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL")


def test_extraction_defaults_to_gemini_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in EXTRACTION_VARIABLES:
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert settings.ocr_provider == "gemini"
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.gemini_api_key.get_secret_value() == ""


def test_extraction_settings_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "k3y")
    monkeypatch.setenv("GEMINI_MODEL", "another-model")

    settings = Settings()

    assert settings.gemini_model == "another-model"
    assert settings.gemini_api_key.get_secret_value() == "k3y"
    assert "k3y" not in repr(settings)


@pytest.mark.parametrize(("name", "value"), [("OCR_PROVIDER", "unknown"), ("GEMINI_MODEL", "")])
def test_invalid_extraction_settings_fail_fast(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_faq_settings_default_to_the_calibrated_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_EMBEDDING_MODEL", "FAQ_MIN_SIMILARITY"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert settings.gemini_embedding_model == "gemini-embedding-001"
    assert settings.faq_min_similarity == 0.64


@pytest.mark.parametrize("value", ["0", "0.75", "1"])
def test_faq_settings_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("GEMINI_EMBEDDING_MODEL", "other-model")
    monkeypatch.setenv("FAQ_MIN_SIMILARITY", value)

    settings = Settings()

    assert settings.gemini_embedding_model == "other-model"
    assert settings.faq_min_similarity == float(value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GEMINI_EMBEDDING_MODEL", ""),
        ("FAQ_MIN_SIMILARITY", "-0.01"),
        ("FAQ_MIN_SIMILARITY", "1.01"),
        ("FAQ_MIN_SIMILARITY", "nan"),
    ],
)
def test_faq_settings_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()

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

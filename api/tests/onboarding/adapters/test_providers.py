import pytest
from pydantic import SecretStr

from app.onboarding.adapters.gemini_extractor import GeminiDocumentExtractor
from app.onboarding.adapters.providers import create_document_extractor
from app.shared.config import Settings


def test_creates_the_extractor_of_the_configured_provider() -> None:
    settings = Settings(ocr_provider="gemini", gemini_api_key=SecretStr("test-key"))

    assert isinstance(create_document_extractor(settings), GeminiDocumentExtractor)


def test_gemini_needs_an_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The SDK would silently use another key from the environment."""
    monkeypatch.setenv("GOOGLE_API_KEY", "key-of-another-project")

    with pytest.raises(ValueError, match="GEMINI_API_KEY is required"):
        create_document_extractor(Settings(gemini_api_key=SecretStr("")))

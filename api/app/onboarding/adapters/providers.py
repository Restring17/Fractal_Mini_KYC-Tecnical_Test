"""Chooses the adapters from the settings. The composition root calls it at startup."""

from collections.abc import Callable

from google import genai

from app.onboarding.adapters.gemini_extractor import GeminiDocumentExtractor
from app.onboarding.ports import DocumentExtractor
from app.shared.config import Settings


def _create_gemini(settings: Settings) -> DocumentExtractor:
    api_key = settings.gemini_api_key.get_secret_value()
    if not api_key:
        # Without this check, the SDK would look for another key in the environment.
        raise ValueError("GEMINI_API_KEY is required when OCR_PROVIDER is 'gemini'")
    return GeminiDocumentExtractor(genai.Client(api_key=api_key), settings.gemini_model)


# To add a provider: write its adapter, add it here and allow its name in `Settings.ocr_provider`.
_EXTRACTORS: dict[str, Callable[[Settings], DocumentExtractor]] = {"gemini": _create_gemini}


def create_document_extractor(settings: Settings) -> DocumentExtractor:
    """Create the extractor named by `OCR_PROVIDER` (RNF-22)."""
    return _EXTRACTORS[settings.ocr_provider](settings)

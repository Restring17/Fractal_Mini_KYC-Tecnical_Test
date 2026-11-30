"""Chooses the adapters from the settings. The composition root calls it at startup."""

from collections.abc import Callable

from app.onboarding.adapters.gemini_extractor import GeminiDocumentExtractor
from app.onboarding.ports import DocumentExtractor
from app.shared.config import Settings
from app.shared.gemini import create_client


def _create_gemini(settings: Settings) -> DocumentExtractor:
    return GeminiDocumentExtractor(create_client(settings.gemini_api_key), settings.gemini_model)


# To add a provider: write its adapter, add it here and allow its name in `Settings.ocr_provider`.
_EXTRACTORS: dict[str, Callable[[Settings], DocumentExtractor]] = {"gemini": _create_gemini}


def create_document_extractor(settings: Settings) -> DocumentExtractor:
    """Create the extractor named by `OCR_PROVIDER` (RNF-22)."""
    return _EXTRACTORS[settings.ocr_provider](settings)

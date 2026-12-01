import math
from datetime import date

import pytest

from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis


def test_extracted_document_keeps_the_fields_read() -> None:
    document = ExtractedDocument(
        full_name="ANA MARÍA QUISPE",
        dni="41326541",
        check_digit="5",
        birth_date=date(1990, 1, 31),
        expiry_date=date(2030, 1, 31),
    )

    assert document.dni == "41326541"
    assert document.check_digit == "5"


def test_optional_fields_default_to_not_read() -> None:
    document = ExtractedDocument(full_name="ANA QUISPE", dni="41326541")

    assert document.check_digit is None
    assert document.birth_date is None
    assert document.expiry_date is None


@pytest.mark.parametrize("dni", ["1234567", "123456789", "4132654a", "١٢٣٤٥٦٧٨"])
def test_extracted_document_rejects_an_invalid_dni(dni: str) -> None:
    with pytest.raises(ValueError, match=r"^A DNI number must be exactly 8 digits$"):
        ExtractedDocument(full_name="ANA QUISPE", dni=dni)


@pytest.mark.parametrize("check_digit", ["", "55"])
def test_extracted_document_rejects_a_check_digit_that_is_not_one_character(
    check_digit: str,
) -> None:
    with pytest.raises(ValueError, match=r"^The check digit must be one character$"):
        ExtractedDocument(full_name="ANA QUISPE", dni="41326541", check_digit=check_digit)


def test_extracted_document_is_immutable() -> None:
    document = ExtractedDocument(full_name="ANA QUISPE", dni="41326541")

    with pytest.raises(AttributeError):
        document.dni = "10714515"  # type: ignore[misc]


@pytest.mark.parametrize("sharpness", [0.0, 120.0, 2826.4])
def test_image_analysis_accepts_finite_non_negative_sharpness(sharpness: float) -> None:
    assert ImageAnalysis(sharpness=sharpness, face_detected=True).sharpness == sharpness


@pytest.mark.parametrize("sharpness", [-0.1, math.nan, math.inf])
def test_image_analysis_rejects_invalid_sharpness(sharpness: float) -> None:
    with pytest.raises(ValueError, match=r"^The sharpness must be a finite, non-negative number$"):
        ImageAnalysis(sharpness=sharpness, face_detected=False)

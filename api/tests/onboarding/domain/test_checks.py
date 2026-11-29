import unicodedata

import pytest

from app.onboarding.domain.checks import (
    CheckDigitCheck,
    CheckResult,
    CheckType,
    FaceCheck,
    NameCheck,
    SharpnessCheck,
    default_checks,
    evaluate_checks,
    reading_score,
)
from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis, Reading

OPTIMAL_SHARPNESS = 120.0


def make_reading(
    *,
    full_name: str = "ANA MARÍA QUISPE MAMANI",
    dni: str = "41326541",
    check_digit: str | None = "5",
    sharpness: float = 781.0,
    face_detected: bool = True,
) -> Reading:
    return Reading(
        document=ExtractedDocument(full_name=full_name, dni=dni, check_digit=check_digit),
        image=ImageAnalysis(sharpness=sharpness, face_detected=face_detected),
    )


# --- Check digit (35) -----------------------------------------------------------------------


def test_check_digit_check_passes_with_a_consistent_digit() -> None:
    result = CheckDigitCheck().evaluate(make_reading(dni="41326541", check_digit="5"))

    assert result == CheckResult(CheckType.CHECK_DIGIT, passed=True, max_points=35)
    assert result.points == 35


def test_check_digit_check_fails_on_the_dnie3_specimen() -> None:
    result = CheckDigitCheck().evaluate(make_reading(dni="10714515", check_digit="4"))

    assert not result.passed
    assert result.points == 0


def test_check_digit_check_fails_when_the_digit_was_not_read() -> None:
    assert not CheckDigitCheck().evaluate(make_reading(check_digit=None)).passed


# --- Name (30) --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "full_name",
    [
        "ANA QUISPE",
        "José Ñáñez",
        "MARÍA-JOSÉ D'ANGELO",
        "Ana O\u2019Brien",  # typographic apostrophe
        "  ANA   QUISPE  ",  # extra spaces are not words
        unicodedata.normalize("NFD", "JOSÉ ÑÁÑEZ"),  # decomposed accents
    ],
)
def test_name_check_passes_with_two_or_more_words_of_letters(full_name: str) -> None:
    result = NameCheck().evaluate(make_reading(full_name=full_name))

    assert result == CheckResult(CheckType.NAME, passed=True, max_points=30)


@pytest.mark.parametrize(
    "full_name",
    [
        "",
        "   ",
        "QUISPE",  # one word
        "ANA QU1SPE",  # digit
        "ANA QUISPE.",  # punctuation
        "ANA - QUISPE",  # a word with no letters
        "ANA ''",
        "ANA QUISPE²",  # superscript digit is alphanumeric but not a letter
        "ANA_QUISPE MAMANI",
    ],
)
def test_name_check_fails_when_the_name_is_not_plausible(full_name: str) -> None:
    assert not NameCheck().evaluate(make_reading(full_name=full_name)).passed


# --- Face (20) --------------------------------------------------------------------------------


def test_face_check_passes_when_a_face_was_detected() -> None:
    result = FaceCheck().evaluate(make_reading(face_detected=True))

    assert result == CheckResult(CheckType.FACE, passed=True, max_points=20)


def test_face_check_fails_without_a_face() -> None:
    assert not FaceCheck().evaluate(make_reading(face_detected=False)).passed


# --- Sharpness (15) ---------------------------------------------------------------------------


@pytest.mark.parametrize(("sharpness", "passed"), [(119.9, False), (120.0, True), (120.1, True)])
def test_sharpness_check_passes_from_the_optimal_threshold(sharpness: float, passed: bool) -> None:
    result = SharpnessCheck(OPTIMAL_SHARPNESS).evaluate(make_reading(sharpness=sharpness))

    assert result == CheckResult(CheckType.SHARPNESS, passed=passed, max_points=15)


@pytest.mark.parametrize("threshold", [0.0, 0.5])
def test_sharpness_check_accepts_a_threshold_from_zero(threshold: float) -> None:
    check = SharpnessCheck(threshold)

    assert check.evaluate(make_reading(sharpness=threshold)).passed


@pytest.mark.parametrize("threshold", [-1.0, float("nan"), float("inf")])
def test_sharpness_check_rejects_an_invalid_threshold(threshold: float) -> None:
    with pytest.raises(
        ValueError, match=r"^The optimal sharpness threshold must be finite and non-negative$"
    ):
        SharpnessCheck(threshold)


# --- Result and score -------------------------------------------------------------------------


def test_a_failed_check_awards_no_points_but_keeps_its_maximum() -> None:
    result = CheckResult(CheckType.FACE, passed=False, max_points=20)

    assert result.points == 0
    assert result.max_points == 20


def test_default_checks_follow_the_rf_ver_01_weights_and_add_up_to_100() -> None:
    checks = default_checks(OPTIMAL_SHARPNESS)

    assert [(check.check_type, check.max_points) for check in checks] == [
        (CheckType.CHECK_DIGIT, 35),
        (CheckType.NAME, 30),
        (CheckType.FACE, 20),
        (CheckType.SHARPNESS, 15),
    ]
    assert sum(check.max_points for check in checks) == 100


def test_check_types_match_the_database_enum() -> None:
    assert [member.value for member in CheckType] == ["CHECK_DIGIT", "NAME", "FACE", "SHARPNESS"]


def test_evaluate_checks_returns_one_result_per_check_in_order() -> None:
    results = evaluate_checks(make_reading(), default_checks(OPTIMAL_SHARPNESS))

    assert [result.check_type for result in results] == list(CheckType)
    assert all(result.passed for result in results)


def test_score_is_100_when_every_check_passes() -> None:
    assert reading_score(evaluate_checks(make_reading(), default_checks(OPTIMAL_SHARPNESS))) == 100


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"check_digit": "4"}, 65),  # 100 - 35
        ({"full_name": "QUISPE"}, 70),  # 100 - 30
        ({"face_detected": False}, 80),  # 100 - 20
        ({"sharpness": 60.0}, 85),  # 100 - 15: sharpness alone never blocks Verified
        ({"check_digit": None, "face_detected": False}, 45),
        ({"check_digit": None, "full_name": "X", "face_detected": False, "sharpness": 0.0}, 0),
    ],
)
def test_score_is_the_sum_of_the_passed_checks(overrides: dict[str, object], expected: int) -> None:
    reading = make_reading(**overrides)  # type: ignore[arg-type]

    assert reading_score(evaluate_checks(reading, default_checks(OPTIMAL_SHARPNESS))) == expected


def test_score_of_no_results_is_zero() -> None:
    assert reading_score(()) == 0

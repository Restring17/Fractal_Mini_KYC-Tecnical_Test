import pytest

from app.onboarding.domain.checks import MAX_POINTS, CheckType, default_checks
from app.onboarding.domain.history import RecordedCheck


def test_the_weights_are_the_ones_of_the_checks() -> None:
    assert {check.check_type: check.max_points for check in default_checks(120)} == MAX_POINTS
    assert set(MAX_POINTS) == set(CheckType)
    assert sum(MAX_POINTS.values()) == 100


@pytest.mark.parametrize(
    ("check_type", "max_points"),
    [
        (CheckType.CHECK_DIGIT, 35),
        (CheckType.NAME, 30),
        (CheckType.FACE, 20),
        (CheckType.SHARPNESS, 15),
    ],
)
def test_a_failed_check_still_has_a_maximum(check_type: CheckType, max_points: int) -> None:
    check = RecordedCheck(check_type, passed=False, points=0)

    assert (check.points, check.max_points) == (0, max_points)


def test_the_recorded_points_are_not_recomputed() -> None:
    """They add up to the recorded score, even if the weights change later."""
    check = RecordedCheck(CheckType.NAME, passed=True, points=25)

    assert (check.points, check.max_points) == (25, 30)

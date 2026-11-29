import pytest

from app.onboarding.domain.check_digit import compute_check_digit, matches_check_digit

FULLWIDTH_DIGITS = "\uff11\uff12\uff13\uff14\uff15\uff16\uff17\uff18"  # isdigit() is True
ARABIC_INDIC_DIGITS = "\u0664\u0661\u0663\u0662\u0666\u0665\u0664\u0661"


@pytest.mark.parametrize(
    ("dni", "expected"),
    [
        ("41326541", "5"),  # RENIEC DNIe 2.0 specimen, printed 41326541-5
        ("10714515", "5"),  # RENIEC DNIe 3.0 specimen: same weighted sum (111), prints 4
        ("76543210", "9"),  # synthetic blue DNI sample, printed 76543210-9
        ("45678912", "4"),  # example an AI got wrong (it said 9)
    ],
)
def test_computes_the_digit_printed_on_known_samples(dni: str, expected: str) -> None:
    assert compute_check_digit(dni) == expected


# One DNI per remainder of the weighted sum (mod 11), so every table position is exercised.
# index = 11 - remainder, 11 wraps to 0; table = 6, 7, 8, 9, 0, 1, 1, 2, 3, 4, 5.
@pytest.mark.parametrize(
    ("dni", "expected"),
    [
        ("00000000", "6"),  # remainder 0
        ("00000006", "5"),  # remainder 1
        ("00000001", "4"),  # remainder 2
        ("00000007", "3"),  # remainder 3
        ("00000002", "2"),  # remainder 4
        ("00000008", "1"),  # remainder 5
        ("00000003", "1"),  # remainder 6
        ("00000009", "0"),  # remainder 7
        ("00000004", "9"),  # remainder 8
        ("00000030", "8"),  # remainder 9
        ("00000005", "7"),  # remainder 10
    ],
)
def test_maps_every_remainder_through_the_lookup_table(dni: str, expected: str) -> None:
    assert compute_check_digit(dni) == expected


def test_weights_every_position() -> None:
    # Weights 3, 2, 7, 6, 5, 4, 3, 2: a digit in each position changes the sum differently.
    assert [compute_check_digit(f"{'0' * i}1{'0' * (7 - i)}") for i in range(8)] == [
        "3",  # 3
        "4",  # 2
        "0",  # 7
        "1",  # 6
        "1",  # 5
        "2",  # 4
        "3",  # 3
        "4",  # 2
    ]


@pytest.mark.parametrize(
    "dni", ["1234567", "123456789", "", "1234567a", FULLWIDTH_DIGITS, ARABIC_INDIC_DIGITS]
)
def test_rejects_anything_but_eight_ascii_digits(dni: str) -> None:
    with pytest.raises(ValueError, match=r"^A DNI number must be exactly 8 digits$"):
        compute_check_digit(dni)


def test_matches_when_the_printed_digit_is_consistent() -> None:
    assert matches_check_digit("41326541", "5")


def test_does_not_match_the_inconsistent_dnie3_specimen() -> None:
    assert not matches_check_digit("10714515", "4")


def test_does_not_match_when_the_digit_was_not_read() -> None:
    assert not matches_check_digit("41326541", None)

from app.domain import _round_up_multiple


def test_repeat_rounding_never_undersizes() -> None:
    assert _round_up_multiple(81, 4) == 84
    assert _round_up_multiple(80, 4) == 80
    assert _round_up_multiple(0.2, 12) == 12

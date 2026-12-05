import os


def test_canary_fails() -> None:
    value: int = "not an int"
    assert value == 0

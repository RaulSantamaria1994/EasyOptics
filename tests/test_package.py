import easyoptics
import easyoptics.bootstrap


def test_package_imports() -> None:
    assert easyoptics.__name__ == "easyoptics"
    assert easyoptics.bootstrap.__name__ == "easyoptics.bootstrap"

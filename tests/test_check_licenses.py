import json
from pathlib import Path
from typing import Any

import pytest
from check_licenses import Policy, check_component, load_policy, main

POLICY = Policy(
    accepted=frozenset({"MIT", "BSD-3-Clause", "BSD", "Apache-2.0"}),
    classifiers={
        "License :: OSI Approved :: BSD License": "BSD",
        "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    },
    exceptions={
        "some-pkg": frozenset({"MPL-2.0"}),
        "multi-pkg": frozenset({"PSF-2.0", "Python-2.0"}),
    },
)


def component(name: str, *licenses: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "version": "1.0", "licenses": list(licenses)}


def lic_id(value: str) -> dict[str, Any]:
    return {"license": {"id": value}}


def lic_name(value: str) -> dict[str, Any]:
    return {"license": {"name": value}}


def expression(value: str) -> dict[str, Any]:
    return {"expression": value}


@pytest.mark.parametrize(
    "comp",
    [
        component("a", lic_id("MIT")),
        component("a", lic_name("License :: OSI Approved :: BSD License")),
        component("a", expression("Apache-2.0 OR GPL-3.0-only")),
        component("a", expression("MIT AND BSD-3-Clause")),
        component("a", lic_id("Apache-2.0"), lic_id("MIT")),
        component("Some_Pkg", lic_id("MPL-2.0")),
        component(
            "some-pkg",
            lic_name("License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)"),
        ),
        component("multi-pkg", lic_id("PSF-2.0"), lic_id("Python-2.0")),
    ],
    ids=[
        "spdx-id",
        "classifier",
        "or",
        "and",
        "several",
        "exception",
        "exception-classifier-with-parentheses",
        "exception-multiple-licenses",
    ],
)
def test_allowed(comp: dict[str, Any]) -> None:
    assert check_component(comp, POLICY) is None


@pytest.mark.parametrize(
    ("comp", "decision"),
    [
        (component("a"), "rejected: no license"),
        (component("a", lic_id("GPL-3.0-only")), "requires review: not approved"),
        (component("a", expression("MIT AND GPL-3.0-only")), "requires review"),
        (component("a", expression("(MIT OR GPL-3.0-only)")), "requires review"),
        (component("a", lic_id("MIT"), lic_id("LGPL-3.0")), "requires review"),
        (component("a", lic_name("Some custom license")), "requires review"),
        (component("some-pkg", lic_id("GPL-3.0-only")), "requires review"),
        (
            component("multi-pkg", lic_id("PSF-2.0"), lic_id("GPL-3.0-only")),
            "requires review",
        ),
        (component("other", lic_id("MPL-2.0")), "requires review"),
    ],
    ids=[
        "no-license",
        "not-approved",
        "and-with-review",
        "parentheses",
        "one-of-several",
        "unknown-name",
        "exception-license-changed",
        "exception-multiple-one-unapproved",
        "exception-other-package",
    ],
)
def test_not_allowed(comp: dict[str, Any], decision: str) -> None:
    problem = check_component(comp, POLICY)
    assert problem is not None
    assert problem.decision.startswith(decision)


def test_repository_policy_loads() -> None:
    policy = load_policy(Path(__file__).parent.parent / "license-policy.toml")
    assert {"MIT", "Apache-2.0"} <= policy.accepted
    assert all(name == name.lower() for name in policy.exceptions)


def test_load_policy_multiple_exceptions(tmp_path: Path) -> None:
    policy_path = tmp_path / "policy.toml"
    policy_path.write_text(
        'accepted = ["MIT"]\n\n'
        "[[exceptions]]\n"
        'package = "Dist_Lib"\n'
        'license = "PSF-2.0"\n'
        'approved_in = "#62"\n\n'
        "[[exceptions]]\n"
        'package = "dist-lib"\n'
        'license = "Python-2.0"\n'
        'approved_in = "#62"\n',
        encoding="utf-8",
    )

    policy = load_policy(policy_path)
    assert policy.exceptions == {"dist-lib": frozenset({"PSF-2.0", "Python-2.0"})}


def test_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    policy = tmp_path / "policy.toml"
    policy.write_text('accepted = ["MIT"]\n', encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"components": [component("a", lic_id("MIT"))]}))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"components": [component("b", lic_id("GPL-3.0"))]}))

    assert main(["--sbom", str(good), "--policy", str(policy)]) == 0
    assert main(["--sbom", str(bad), "--policy", str(policy)]) == 1
    assert "b 1.0: requires review" in capsys.readouterr().out

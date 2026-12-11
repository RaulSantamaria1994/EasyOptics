"""Check the licenses of a CycloneDX SBOM against the project's license policy.

The policy is docs/compliance/LICENSING.md, section 2, in machine-readable form in
license-policy.toml. A component passes when every license it declares is accepted,
or when the human approved an exception for that package with that license.
"""

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Policy:
    """License policy read from license-policy.toml."""

    accepted: frozenset[str]
    classifiers: dict[str, str]
    exceptions: dict[str, frozenset[str]]


@dataclass(frozen=True)
class Problem:
    """A component that does not pass the policy."""

    package: str
    version: str
    licenses: tuple[str, ...]
    decision: str


def normalize_name(name: str) -> str:
    """Normalize a package name as PEP 503 does."""
    return re.sub(r"[-_.]+", "-", name).lower()


def load_policy(path: Path) -> Policy:
    """Read the policy file."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    grouped: dict[str, set[str]] = {}
    for entry in data.get("exceptions", []):
        grouped.setdefault(normalize_name(entry["package"]), set()).add(
            entry["license"]
        )
    return Policy(
        accepted=frozenset(data["accepted"]),
        classifiers=dict(data.get("classifiers", {})),
        exceptions={pkg: frozenset(lics) for pkg, lics in grouped.items()},
    )


def component_licenses(component: dict[str, Any]) -> list[str]:
    """Return the license ids, names or expressions a component declares."""
    found: list[str] = []
    for entry in component.get("licenses", []):
        if "expression" in entry:
            found.append(entry["expression"])
            continue
        license_ = entry.get("license", {})
        value = license_.get("id") or license_.get("name")
        if value:
            found.append(value)
    return found


def is_accepted(license_: str, policy: Policy, allowed: frozenset[str]) -> bool:
    """Tell whether one license, classifier or simple expression is allowed."""
    license_ = license_.strip()
    if license_ in policy.classifiers:
        return policy.classifiers[license_] in allowed
    if "(" in license_ or ")" in license_:
        return False
    if " OR " in license_:
        return any(is_accepted(p, policy, allowed) for p in license_.split(" OR "))
    if " AND " in license_:
        return all(is_accepted(p, policy, allowed) for p in license_.split(" AND "))
    return license_ in allowed


def check_component(component: dict[str, Any], policy: Policy) -> Problem | None:
    """Check one component and return its problem, if any."""
    name = component.get("name", "")
    version = component.get("version", "")
    licenses = component_licenses(component)
    if not licenses:
        return Problem(name, version, (), "rejected: no license")
    allowed = policy.accepted
    exception_licenses = policy.exceptions.get(normalize_name(name))
    if exception_licenses is not None:
        allowed = allowed | exception_licenses
    if all(is_accepted(lic, policy, allowed) for lic in licenses):
        return None
    return Problem(name, version, tuple(licenses), "requires review: not approved")


def check_sbom(sbom: dict[str, Any], policy: Policy) -> list[Problem]:
    """Check every component of the SBOM."""
    problems = (check_component(c, policy) for c in sbom.get("components", []))
    return [p for p in problems if p is not None]


def main(argv: list[str] | None = None) -> int:
    """Run the check and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sbom", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=Path("license-policy.toml"))
    args = parser.parse_args(argv)

    sbom = json.loads(args.sbom.read_text(encoding="utf-8"))
    policy = load_policy(args.policy)
    problems = check_sbom(sbom, policy)
    total = len(sbom.get("components", []))
    for p in problems:
        shown = ", ".join(p.licenses) or "none"
        print(f"{p.package} {p.version}: {p.decision} ({shown})")
    print(f"{total} components checked, {len(problems)} not allowed.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

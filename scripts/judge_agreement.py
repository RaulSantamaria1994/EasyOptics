"""Compare the judge's verdicts with the expert's labels (#186, NFR-011).

Reads a calibration file such as eval/calibration/judge-v1.json and reports the
raw agreement and Cohen's kappa, for every claim and for the real claims only,
and how many of the claims the expert marks as unsupported the judge detects.
The expert's label is the reference. Exits with 1 when the judge does not meet
the file's criteria (docs/EVALUATION.md, section 4.1).
"""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Agreement:
    """Agreement between the expert and the judge over a set of claims."""

    claims: int
    raw: float
    kappa: float | None


def agreement(pairs: list[tuple[bool, bool]]) -> Agreement:
    """Return the raw agreement and Cohen's kappa of (expert, judge) pairs.

    Kappa is None when the chance agreement is 1, that is, when both raters
    give the same label to every claim.
    """
    if not pairs:
        raise ValueError("no claims to compare")
    n = len(pairs)
    observed = sum(expert == judge for expert, judge in pairs) / n
    expert_yes = sum(expert for expert, _ in pairs) / n
    judge_yes = sum(judge for _, judge in pairs) / n
    chance = expert_yes * judge_yes + (1 - expert_yes) * (1 - judge_yes)
    kappa = None if chance == 1 else (observed - chance) / (1 - chance)
    return Agreement(claims=n, raw=observed, kappa=kappa)


def detection(pairs: list[tuple[bool, bool]]) -> float | None:
    """Return the share of expert-unsupported claims the judge marks unsupported."""
    unsupported = [judge for expert, judge in pairs if not expert]
    if not unsupported:
        return None
    return sum(not judge for judge in unsupported) / len(unsupported)


def evaluate(data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Compute the calibration result and whether the judge passes."""
    items = data["items"]
    pairs = [(i["human_supported"], i["judge_supported"]) for i in items]
    real = [
        (i["human_supported"], i["judge_supported"])
        for i in items
        if i["kind"] == "real"
    ]
    total = agreement(pairs)
    detected = detection(pairs)
    criteria = data["criteria"]
    passed = (
        total.kappa is not None
        and total.kappa >= criteria["kappa_min"]
        and detected is not None
        and detected >= criteria["detection_min"]
    )
    real_agreement = agreement(real) if real else None
    result = {
        "claims": total.claims,
        "raw_agreement": round(total.raw, 4),
        "kappa": None if total.kappa is None else round(total.kappa, 4),
        "detection": None if detected is None else round(detected, 4),
        "expert_unsupported": sum(not expert for expert, _ in pairs),
        "real": None
        if real_agreement is None
        else {
            "claims": real_agreement.claims,
            "raw_agreement": round(real_agreement.raw, 4),
            "kappa": None
            if real_agreement.kappa is None
            else round(real_agreement.kappa, 4),
        },
        "criteria": criteria,
        "passed": passed,
    }
    return result, passed


def main(argv: list[str] | None = None) -> int:
    """Print the calibration result as JSON; exit 1 if the judge fails."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path("eval/calibration/judge-v1.json"),
        help="calibration file with the expert's and the judge's labels",
    )
    args = parser.parse_args(argv)
    data = json.loads(args.path.read_text(encoding="utf-8"))
    result, passed = evaluate(data)
    print(json.dumps(result, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

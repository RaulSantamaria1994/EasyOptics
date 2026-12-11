import json
from pathlib import Path
from typing import Any

import pytest
from judge_agreement import agreement, detection, evaluate, main

REPO = Path(__file__).resolve().parents[1]


def item(kind: str, human: bool, judge: bool) -> dict[str, Any]:
    return {"kind": kind, "human_supported": human, "judge_supported": judge}


def test_agreement_matches_a_hand_computed_kappa() -> None:
    # 10 claims: 6 agree supported, 2 agree unsupported, 2 disagree.
    pairs = [(True, True)] * 6 + [(False, False)] * 2 + [(True, False), (False, True)]
    result = agreement(pairs)
    # observed 0.8; chance 0.7 * 0.7 + 0.3 * 0.3 = 0.58; kappa 0.22 / 0.42
    assert result.raw == pytest.approx(0.8)
    assert result.kappa == pytest.approx(0.22 / 0.42)


def test_kappa_is_none_when_both_raters_give_one_label() -> None:
    assert agreement([(True, True)] * 3).kappa is None


def test_detection_counts_only_expert_unsupported_claims() -> None:
    pairs = [(False, False), (False, True), (True, False)]
    assert detection(pairs) == pytest.approx(0.5)
    assert detection([(True, True)]) is None


def test_evaluate_needs_both_criteria() -> None:
    criteria = {"kappa_min": 0.61, "detection_min": 0.8}
    good = [item("real", True, True)] * 8 + [item("altered_number", False, False)] * 2
    _, passed = evaluate({"criteria": criteria, "items": good})
    assert passed
    missed = good[:-1] + [item("altered_number", False, True)]
    _, passed = evaluate({"criteria": criteria, "items": missed})
    assert not passed


def test_committed_calibration_passes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(REPO / "eval" / "calibration" / "judge-v1.json")]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["claims"] == 150
    assert result["kappa"] == pytest.approx(0.6135)
    assert result["detection"] == pytest.approx(30 / 31, abs=1e-4)

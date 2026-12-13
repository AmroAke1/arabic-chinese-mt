"""Offline tests for judge/analyze_agreement.py."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "judge"))

import analyze_agreement as aa  # noqa: E402


def test_combine_orders_needs_the_same_system_both_times():
    assert aa.combine_orders("direct", "direct") == "direct"
    assert aa.combine_orders("pivot", "pivot") == "pivot"
    assert aa.combine_orders("direct", "pivot") == "tie"
    assert aa.combine_orders("tie", "tie") == "tie"
    assert aa.combine_orders("direct", "tie") == "tie"


def test_majority_needs_two_of_three_on_a_system():
    assert aa.majority(["direct", "direct", "pivot"]) == "direct"
    assert aa.majority(["pivot", "pivot", "pivot"]) == "pivot"
    assert aa.majority(["direct", "pivot", "tie"]) == "tie"
    assert aa.majority(["tie", "tie", "direct"]) == "tie"


def test_kappa_known_values():
    same = ["direct", "pivot", "tie", "pivot"]
    assert aa.kappa(same, same) == pytest.approx(1.0)
    assert aa.kappa(["direct", "pivot"], ["pivot", "direct"]) == pytest.approx(-1.0)
    assert aa.kappa(["pivot"] * 4, ["pivot"] * 4) is None  # undefined, not a crash
    # 4 of 5 agree; expected agreement 0.5 -> kappa 0.6
    x = ["direct", "direct", "direct", "pivot", "pivot"]
    y = ["direct", "direct", "pivot", "pivot", "pivot"]
    assert aa.kappa(x, y) == pytest.approx(0.615, abs=0.01)


def test_kappa_matches_sklearn():
    sklearn_metrics = pytest.importorskip("sklearn.metrics")
    x = ["direct", "pivot", "tie", "pivot", "direct", "pivot", "tie", "direct"]
    y = ["direct", "pivot", "pivot", "pivot", "tie", "direct", "tie", "direct"]
    assert aa.kappa(x, y) == pytest.approx(sklearn_metrics.cohen_kappa_score(x, y))


def test_last_by_key_ignores_errors_and_keeps_the_latest():
    rows = [{"id": "1", "round": 1, "winner": "error"}, {"id": "1", "round": 1, "winner": "pivot"},
            {"id": "2", "round": 1, "winner": "direct"}, {"id": "2", "round": 1, "winner": "error"}]
    assert aa.last_by_key(rows, ("id", "round")) == {("1", 1): "pivot", ("2", 1): "direct"}

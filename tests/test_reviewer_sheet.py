"""Tests for the reviewer item picker and blind sheet rows."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "judge"))

from make_mapping import build_mapping  # noqa: E402
from make_reviewer_sheet import N_REVIEW, pick_items, sheet_rows  # noqa: E402

MAPPING = build_mapping([str(i) for i in range(1012)])


def test_50_unique_items_per_direction_taken_from_the_judged_150():
    picked = pick_items(MAPPING)
    for direction, entries in picked.items():
        ids = [e["id"] for e in entries]
        judged = {e["id"] for e in MAPPING[direction]}
        assert len(ids) == N_REVIEW == len(set(ids))
        assert set(ids) <= judged
        assert ids == sorted(ids, key=int)


def test_picking_is_deterministic_and_seed_dependent():
    assert pick_items(MAPPING) == pick_items(MAPPING)
    assert pick_items(MAPPING, seed=1) != pick_items(MAPPING, seed=2)


def test_rows_are_blind_and_follow_round_1_order():
    entry = {"id": "3", "round1_a": "pivot"}
    flores = {"3": {"arb_Arab": "SRC_AR", "zho_Hans": "SRC_ZH"}}
    outputs = {"direct": {"3": "DIRECT_TEXT"}, "pivot": {"3": "PIVOT_TEXT"}}
    (row,) = sheet_rows("ar-zh", [entry], flores, outputs)
    assert row["source"] == "SRC_AR"
    assert row["candidate_A"] == "PIVOT_TEXT" and row["candidate_B"] == "DIRECT_TEXT"
    assert not any("direct" in k.lower() or "pivot" in k.lower() for k in row)  # no system labels


def test_too_few_judged_items_is_rejected():
    small = {d: MAPPING[d][:10] for d in MAPPING}
    with pytest.raises(ValueError):
        pick_items(small)

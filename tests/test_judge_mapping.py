"""Tests for the sealed A/B mapping in judge/make_mapping.py."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "judge"))

from make_mapping import (  # noqa: E402
    DIRECTIONS,
    N_ITEMS,
    build_mapping,
    canonical_json,
    mapping_hash,
    round_order,
)

IDS = [str(i) for i in range(1012)]


def test_same_seed_gives_same_mapping_and_hash():
    a = build_mapping(IDS, seed=42)
    b = build_mapping(IDS, seed=42)
    assert a == b
    assert mapping_hash(a) == mapping_hash(b)


def test_different_seed_changes_the_hash():
    assert mapping_hash(build_mapping(IDS, seed=42)) != mapping_hash(build_mapping(IDS, seed=43))


def test_150_unique_items_per_direction_from_frozen_ids():
    mapping = build_mapping(IDS)
    assert set(mapping) == set(DIRECTIONS)
    for direction in DIRECTIONS:
        ids = [e["id"] for e in mapping[direction]]
        assert len(ids) == N_ITEMS == len(set(ids))
        assert set(ids) <= set(IDS)
        assert ids == sorted(ids, key=int)


def test_both_orders_are_used_roughly_evenly():
    mapping = build_mapping(IDS)
    for direction in DIRECTIONS:
        direct_first = sum(e["round1_a"] == "direct" for e in mapping[direction])
        assert 50 < direct_first < 100  # 150 fair coin flips: far from all one way


def test_round2_swaps_round1_and_round3_matches_round1():
    entry = {"id": "7", "round1_a": "pivot"}
    assert round_order(entry, 1) == ("pivot", "direct")
    assert round_order(entry, 2) == ("direct", "pivot")
    assert round_order(entry, 3) == round_order(entry, 1)
    with pytest.raises(ValueError):
        round_order(entry, 4)


def test_mapping_holds_no_text_and_hash_is_order_stable():
    text = canonical_json(build_mapping(IDS))
    assert set(text) <= set(map(chr, range(128)))  # ASCII only: IDs and system names
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})


def test_too_many_items_is_rejected():
    with pytest.raises(ValueError):
        build_mapping(IDS[:10], n=150)

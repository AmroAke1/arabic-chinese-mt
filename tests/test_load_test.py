"""Tests for the test-set freezing logic in src/load_test.py."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from load_test import check, pair_rows, sha256_lines  # noqa: E402


def test_hash_is_order_sensitive():
    assert sha256_lines(["1", "2"]) != sha256_lines(["2", "1"])


def test_pair_rows_joins_on_id_and_sorts():
    rows = pair_rows({2: "ب", 1: "أ"}, {1: "一", 2: "二"})
    assert [r["id"] for r in rows] == [1, 2]
    assert rows[0] == {"id": 1, "arb_Arab": "أ", "zho_Hans": "一"}


def test_pair_rows_rejects_mismatched_ids():
    with pytest.raises(ValueError):
        pair_rows({1: "أ", 2: "ب"}, {1: "一", 3: "三"})


def test_check_detects_changed_text():
    rows = pair_rows({1: "أ"}, {1: "一"})
    manifest = {
        "ids_sha256": sha256_lines(["1"]),
        "arb_Arab_text_sha256": sha256_lines(["أ"]),
        "zho_Hans_text_sha256": sha256_lines(["一"]),
    }
    check(rows, manifest)  # matches: no error
    rows[0]["zho_Hans"] = "二"
    with pytest.raises(ValueError):
        check(rows, manifest)

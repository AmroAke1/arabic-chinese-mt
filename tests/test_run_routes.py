"""Tests for the output format of src/run_routes.py and the checks in src/translate.py (no model needed)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from run_routes import DIRECTIONS, build_records, write_jsonl  # noqa: E402
from translate import check_code, translate  # noqa: E402


def test_direct_records_keep_order_and_meta():
    recs = build_records([3, 1], ["a", "b"], {"route": "direct"})
    assert [r["id"] for r in recs] == ["3", "1"]
    assert recs[0] == {"id": "3", "output": "a", "route": "direct"}
    assert "english_pivot" not in recs[0]


def test_pivot_records_keep_english():
    recs = build_records([1], ["中文"], {"route": "pivot"}, english=["English"])
    assert recs[0]["english_pivot"] == "English"


def test_mismatched_lengths_fail():
    with pytest.raises(ValueError):
        build_records([1, 2], ["a"], {})
    with pytest.raises(ValueError):
        build_records([1], ["a"], {}, english=[])


def test_jsonl_is_readable_by_metrics(tmp_path):
    path = tmp_path / "ar-zh_direct.jsonl"
    write_jsonl(path, build_records([7], ["火车晚点了。"], {"route": "direct"}))
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert row["id"] == "7" and row["output"] == "火车晚点了。"  # Chinese kept as text, not escaped


def test_directions_use_nllb_codes():
    assert DIRECTIONS == {"ar-zh": ("arb_Arab", "zho_Hans"), "zh-ar": ("zho_Hans", "arb_Arab")}
    with pytest.raises(ValueError):
        check_code("cmn_Hans")  # FLORES+ name, not an NLLB code


def test_unknown_route_fails():
    with pytest.raises(ValueError):
        translate("x", "arb_Arab", "zho_Hans", route="teleport")

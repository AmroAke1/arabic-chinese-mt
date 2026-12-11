"""Tests for the evaluation code in src/metrics.py."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from metrics import align, find_outputs, paired_bootstrap, read_outputs, score  # noqa: E402

REFS_ZH = ["今天火车晚点了", "学生去了图书馆", "城市的天气很好"]


def test_perfect_chinese_output_scores_100():
    s = score(REFS_ZH, REFS_ZH, "zh")
    assert s["bleu"] == pytest.approx(100.0)
    assert s["chrf++"] == pytest.approx(100.0)
    assert "tok:zh" in s["bleu_signature"]


def test_arabic_uses_13a_tokenizer():
    refs = ["القطار متأخر اليوم"]
    s = score(refs, refs, "ar")
    assert "tok:13a" in s["bleu_signature"]


def test_worse_output_scores_lower():
    bad = ["火车", "学生", "天气"]
    assert score(bad, REFS_ZH, "zh")["bleu"] < score(REFS_ZH, REFS_ZH, "zh")["bleu"]


def test_align_follows_reference_order_and_rejects_missing():
    refs = {"0": "a", "1": "b"}
    ids, hyps, _ = align({"1": "y", "0": "x"}, refs)
    assert ids == ["0", "1"] and hyps == ["x", "y"]
    with pytest.raises(ValueError):
        align({"0": "x"}, refs)


def test_bootstrap_is_seeded_and_prefers_the_better_system():
    bad = ["火车", "学生", "天气"]
    a = paired_bootstrap(REFS_ZH, bad, REFS_ZH, "zh", n=50, seed=1)
    b = paired_bootstrap(REFS_ZH, bad, REFS_ZH, "zh", n=50, seed=1)
    assert a == b
    assert a["p_a_better_bleu"] > 0.9


def test_find_and_read_outputs(tmp_path):
    good = tmp_path / "ar-zh_direct.jsonl"
    good.write_text(json.dumps({"id": 0, "output": "你好"}, ensure_ascii=False) + "\n", encoding="utf-8")
    (tmp_path / "notes.jsonl").write_text("{}\n", encoding="utf-8")
    found = find_outputs(tmp_path)
    assert list(found) == [("ar-zh", "direct")]
    assert read_outputs(good) == {"0": "你好"}

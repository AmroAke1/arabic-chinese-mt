"""Tests for the data pipeline: src/clean.py rules and src/prepare_raw.py sampling."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from clean import check_pair, fix_markup, norm  # noqa: E402
from prepare_raw import choose_docs, tsv_field  # noqa: E402

GOOD_AR = "القطار متأخر اليوم بسبب الثلج"
GOOD_ZH = "今天火车因为下雪晚点了"


def test_good_pair_passes():
    assert check_pair(GOOD_AR, GOOD_ZH) is None


def test_empty_side_removed():
    assert check_pair("", GOOD_ZH) == "empty"
    assert check_pair(GOOD_AR, "") == "empty"


def test_wrong_script_removed():
    assert check_pair("The train is late today", GOOD_ZH) == "ar_script"
    assert check_pair(GOOD_AR, "The train is late") == "zh_script"
    assert check_pair(GOOD_AR, "今天火车 القطار 晚点了") == "zh_script"


def test_too_long_removed():
    assert check_pair(" ".join(["كلمة"] * 151), GOOD_ZH) == "too_long"


def test_misaligned_ratio_removed():
    # A long Arabic sentence paired with a two-character Chinese line.
    assert check_pair(GOOD_AR + " " + GOOD_AR, "是的") == "bad_ratio"


def test_markup_fixed():
    assert fix_markup("<i>- مرحبا</i>") == "مرحبا"
    assert fix_markup("{\\an8}你好") == "你好"


def test_norm_ignores_spacing_and_width():
    assert norm("  ＡＢＣ  def ") == norm("abc def")


def test_tsv_field_removes_tabs():
    assert tsv_field("a\tb\n") == "a b"


def test_choose_docs_is_seeded_and_reaches_target():
    docs = [(f"doc{i}", 10) for i in range(100)]
    a = choose_docs(docs, 95, seed=42)
    b = choose_docs(docs, 95, seed=42)
    assert a == b
    assert sum(docs[i][1] for i in a) >= 95

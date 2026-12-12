"""Tests for the failure flags in src/trace_pivot.py (no model, no test set needed)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from trace_pivot import broken_step, cut_at_comma, flags, has_loop, latin_names, numbers  # noqa: E402


def test_cut_at_comma_any_script():
    assert cut_at_comma("他警告说,没有人能保证,")
    assert cut_at_comma("قال،")
    assert not cut_at_comma("他补充说。")


def test_loop_in_words_and_characters():
    assert has_loop("ارتداء ملابس ملابس ملابس ملابس ملابس")
    assert has_loop("恐龙宫宫宫宫宫宫宫宫宫")
    assert not has_loop("这部电影获得了提名.")


def test_numbers_ignore_thousands_separator():
    assert numbers("1,012 items in 2020") == {"1012", "2020"}
    assert numbers("في عام ٢٠٢٠") == {"2020"}  # Arabic-Indic digits count as the same number


def test_latin_name_copied_from_english():
    assert latin_names("这部由Ryan Gosling饰演的电影", "Ryan Gosling starred", "瑞恩·高斯林主演") == ["Ryan", "Gosling"]
    assert latin_names("GDP增长", "GDP grew", "GDP增长") == []  # also in the reference: not a failure


def test_flags_and_broken_step():
    ref = "他警告说,没有人能保证,目前在伊拉克的任何行动都能阻止教派战争。"
    out = "他警告说,没有人能保证,"
    english = "He warns that no one can guarantee that any course of action will stop sectarian war."
    f = flags(out, ref, "zho_Hans", english)
    assert "cut_at_comma" in f and "much_shorter" in f
    assert broken_step("source", english, out, ref, f) == "step 2"
    assert broken_step("عام 2020", "In the year", out, ref, f) == "step 1"  # the English already lost 2020

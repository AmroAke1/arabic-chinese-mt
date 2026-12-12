"""Tests for the evaluation code in src/metrics.py."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from metrics import align, find_outputs, normalize, paired_bootstrap, read_outputs, score  # noqa: E402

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


def test_normalize_chinese_punctuation_and_spaces():
    adapter_style = "他补充说, 现在我们有一只老鼠。 但是 现在没有了。"
    base_style = "他补充说,现在我们有一只老鼠.但是现在没有了."
    assert normalize(adapter_style, "zh") == normalize(base_style, "zh")
    assert normalize("全角，标点！", "zh") == "全角,标点!"
    assert normalize("新斯科舍 (Nova Scotia) 大学", "zh") == "新斯科舍(Nova Scotia)大学"


def test_normalize_arabic_punctuation():
    assert normalize("مرحبا، كيف حالك؟", "ar") == "مرحبا, كيف حالك?"


def test_punctuation_only_difference_vanishes_after_normalizing():
    refs = ["今天火车晚点了。", "学生去了图书馆。"]
    hyps = ["今天火车晚点了.", "学生去了图书馆."]
    s = score(hyps, refs, "zh")
    assert s["bleu"] < 100
    assert s["bleu_norm"] == pytest.approx(100.0) and s["chrf++_norm"] == pytest.approx(100.0)


def test_chrf_plus_plus_undercounts_chinese_but_chrf_does_not():
    # One extra character at the end: almost right at character level, but the whole
    # sentence is a single space-free "word", so chrF++'s word part gives no credit.
    refs = ["今天火车因为下雪晚点了", "学生昨天去了市图书馆"]
    hyps = ["今天火车因为下雪晚点了吗", "学生昨天去了市图书馆吗"]
    s = score(hyps, refs, "zh")
    assert s["chrf"] > 85
    assert s["chrf++"] < s["chrf"] - 10


def test_chrf_columns_and_bootstrap_include_plain_chrf():
    s = score(REFS_ZH, REFS_ZH, "zh")
    assert s["chrf"] == pytest.approx(100.0) and s["chrf_norm"] == pytest.approx(100.0)
    p = paired_bootstrap(REFS_ZH, ["火车", "学生", "天气"], REFS_ZH, "zh", n=20, seed=1)
    assert set(p) == {"p_a_better_bleu", "p_a_better_chrf++", "p_a_better_chrf"}


def test_fast_bootstrap_matches_rescoring_each_resample():
    """The bootstrap sums saved per-sentence statistics; it must equal full re-scoring."""
    import random

    from metrics import scorers

    refs = ["今天火车因为下雪晚点了", "学生昨天去了市图书馆", "城市的天气很好", "我们现在有一只老鼠"] * 5
    hyps_a = [r if i % 3 else "火车晚点" for i, r in enumerate(refs)]
    hyps_b = [r if i % 2 else "天气" for i, r in enumerate(refs)]
    n, seed = 30, 7
    metrics = dict(zip(("bleu", "chrf++", "chrf"), scorers("zh")))
    rng = random.Random(seed)
    wins = {k: 0 for k in metrics}
    for _ in range(n):
        idx = [rng.randrange(len(refs)) for _ in range(len(refs))]
        r = [refs[i] for i in idx]
        for k, m in metrics.items():
            if (m.corpus_score([hyps_a[i] for i in idx], [r]).score
                    > m.corpus_score([hyps_b[i] for i in idx], [r]).score):
                wins[k] += 1
    expected = {f"p_a_better_{k}": v / n for k, v in wins.items()}
    assert paired_bootstrap(hyps_a, hyps_b, refs, "zh", n=n, seed=seed) == expected

"""Tests for the data side of src/train_adapter.py (no model needed)."""

import gzip
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from train_adapter import TAGS, both_directions, read_pairs  # noqa: E402


def test_each_pair_gives_both_directions():
    ex = both_directions([{"ar": "مرحبا", "zh": "你好"}])
    assert [(e["src"], e["tgt"]) for e in ex] == [("ar", "zh"), ("zh", "ar")]
    assert ex[0]["src_text"] == ex[1]["tgt_text"] == "مرحبا"


def test_tags_are_nllb_codes():
    assert TAGS == {"ar": "arb_Arab", "zh": "zho_Hans"}


def test_read_pairs_handles_quotes_and_limit(tmp_path):
    path = tmp_path / "t.tsv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("source\tline_no\tar\tzh\n")
        f.write('ted\t1\tقال "نعم"\t他说"是"\n')
        f.write("ted\t2\tلا\t不\n")
    rows = read_pairs(path)
    assert rows[0]["ar"] == 'قال "نعم"' and rows[0]["zh"] == '他说"是"'
    assert len(read_pairs(path, limit=1)) == 1


def test_real_training_file_has_expected_columns():
    rows = read_pairs(Path(__file__).resolve().parent.parent / "data/clean/dev.tsv.gz", limit=5)
    assert set(rows[0]) == {"source", "line_no", "ar", "zh"}

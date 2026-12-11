"""Score name handling: did the name get transliterated, or translated as the ordinary word it also is?

Status per output:
  ok       transliteration found, no literal-meaning word
  literal  literal-meaning word found, transliteration missing   <- the error we are hunting
  both     both found (e.g. "Huang Jin (gold)") - counted as error-ish, reported separately
  missing  neither found - name dropped or mangled; check by hand
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.normalize import norm_ar, zh_strip_dots  # noqa: E402

HERE = Path(__file__).parent
AR_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def load(name):
    with open(HERE / name, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _ar_tokens(text):
    toks = []
    for t in re.findall(r"[؀-ۿ]+", norm_ar(text)):
        toks.append(t)
        for p in AR_PREFIXES:
            if t.startswith(p) and len(t) - len(p) >= 2:
                toks.append(t[len(p):])
    return toks


def ar_trap_hit(text, traps):
    n = norm_ar(text)
    toks = _ar_tokens(text)
    for trap in traps:
        trap = norm_ar(trap)
        if " " in trap:
            if trap in n:
                return trap
        elif any(tok == trap or (tok.startswith(trap) and len(tok) - len(trap) <= 2) for tok in toks):
            return trap
    return None


def score_zh_to_ar(row, output):
    sur = [norm_ar(v) for v in row["ar_surname_variants"].split("|")]
    giv = [norm_ar(v) for v in row["ar_given_variants"].split("|")]
    pat = "(?:%s)[\\s\\-]*(?:%s)" % ("|".join(map(re.escape, sur)), "|".join(map(re.escape, giv)))
    name_ok = re.search(pat, norm_ar(output)) is not None
    trap = ar_trap_hit(output, row["ar_literal_traps"].split("|"))
    return _status(name_ok, trap), trap


def score_ar_to_zh(row, output):
    out = zh_strip_dots(output)
    name_ok = any(zh_strip_dots(v) in out for v in row["zh_variants"].split("|"))
    trap = next((t for t in row["zh_literal_traps"].split("|") if t and t in out), None)
    return _status(name_ok, trap), trap


def _status(name_ok, trap):
    if name_ok and not trap:
        return "ok"
    if name_ok and trap:
        return "both"
    if trap:
        return "literal"
    return "missing"


SETS = [  # (file, src lang, tgt lang, source column, scorer)
    ("zh_names.tsv", "zh", "ar", "src_zh", score_zh_to_ar),
    ("ar_names.tsv", "ar", "zh", "src_ar", score_ar_to_zh),
]

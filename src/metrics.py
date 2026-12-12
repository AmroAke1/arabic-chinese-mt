"""Score every system output with corpus BLEU and chrF++, and test direct vs pivot.

Reads outputs/<src>-<tgt>_<system>.jsonl, where
    <src>-<tgt>  is ar-zh or zh-ar
    <system>     is direct, pivot or adapter
and each line holds at least {"id": <FLORES+ id>, "output": "<translation>"}.
References come from the frozen FLORES+ test set (src/load_test.py).

Writes:
- results/metrics.csv       one row per output file: BLEU, chrF++, item count, each scored
                            twice: raw, and punctuation-normalized (bleu_norm, chrf++_norm)
- results/significance.csv  paired bootstrap, direct vs pivot (and adapter vs
                            direct), per direction

BLEU tokenizer: "zh" for Chinese output (Chinese has no spaces), "13a" for
Arabic output. chrF++ = chrF with word bigrams (word_order=2).

Why two scores: the LoRA adapter learned Chinese punctuation (。) and spaces after commas from
the training data, while base NLLB writes ASCII "." and never 。. FLORES+ uses Chinese
punctuation, so raw BLEU/chrF++ can reward the adapter for punctuation alone. The normalized
score applies normalize() to hypotheses AND references: full-width and ASCII punctuation are
unified, and spaces next to Chinese characters are removed. Report both.

Usage:
    python src/metrics.py
    python src/metrics.py --bootstrap 1000
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

from sacrebleu.metrics import BLEU, CHRF

SEED = 42
ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
RESULTS = ROOT / "results"
FILE_RE = re.compile(r"^(ar-zh|zh-ar)_(direct|pivot|adapter)\.jsonl$")
REF_FIELD = {"zh": "zho_Hans", "ar": "arb_Arab"}
BLEU_TOKENIZER = {"zh": "zh", "ar": "13a"}
COMPARISONS = [("direct", "pivot"), ("adapter", "direct")]

CJK = r"\u3400-\u4dbf\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
# NFKC already maps full-width ，！？：；（） to ASCII; these marks it leaves alone
ZH_PUNCT = str.maketrans({"。": ".", "、": ",", "“": '"', "”": '"', "‘": "'", "’": "'",
                          "「": '"', "」": '"', "『": '"', "』": '"', "《": '"', "》": '"'})
AR_PUNCT = str.maketrans({"،": ",", "؛": ";", "؟": "?"})
SPACE_NEXT_TO_CJK = re.compile(rf"(?<=[{CJK}])\s+|\s+(?=[{CJK}])")


def normalize(text: str, target: str) -> str:
    """Punctuation-neutral form of a sentence, used for the *_norm scores.

    zh: NFKC (full-width -> ASCII), 。、“” etc. -> ASCII, spaces before/after any Chinese
        character or Chinese punctuation removed (Latin words keep their spaces).
    ar: NFKC, Arabic comma/semicolon/question mark -> ASCII.
    Both: runs of whitespace collapsed.
    """
    import unicodedata

    t = unicodedata.normalize("NFKC", text)
    if target == "zh":
        t = SPACE_NEXT_TO_CJK.sub("", t.translate(ZH_PUNCT))
    else:
        t = t.translate(AR_PUNCT)
    return re.sub(r"\s+", " ", t).strip()


def find_outputs(folder: Path = OUTPUTS) -> dict[tuple[str, str], Path]:
    """Map (direction, system) -> file, for files that follow the naming rule."""
    found = {}
    for path in sorted(folder.glob("*.jsonl")):
        m = FILE_RE.match(path.name)
        if m:
            found[(m.group(1), m.group(2))] = path
        else:
            print(f"Skipping {path.name}: name does not match <ar-zh|zh-ar>_<direct|pivot|adapter>.jsonl")
    return found


def read_outputs(path: Path) -> dict[str, str]:
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out[str(row["id"])] = row["output"]
    return out


def align(hyps: dict[str, str], refs: dict[str, str]) -> tuple[list[str], list[str], list[str]]:
    """Return ids, hypotheses and references in frozen-ID order. Fails if any ID is missing."""
    missing = [i for i in refs if i not in hyps]
    if missing:
        raise ValueError(f"{len(missing)} test IDs have no output, e.g. {missing[:5]}")
    ids = list(refs)
    return ids, [hyps[i] for i in ids], [refs[i] for i in ids]


def scorers(target: str) -> tuple[BLEU, CHRF]:
    return BLEU(tokenize=BLEU_TOKENIZER[target]), CHRF(word_order=2)


def score(hyps: list[str], refs: list[str], target: str) -> dict[str, float]:
    bleu, chrf = scorers(target)
    nh = [normalize(h, target) for h in hyps]
    nr = [normalize(x, target) for x in refs]
    return {
        "bleu": bleu.corpus_score(hyps, [refs]).score,
        "chrf++": chrf.corpus_score(hyps, [refs]).score,
        "bleu_norm": bleu.corpus_score(nh, [nr]).score,
        "chrf++_norm": chrf.corpus_score(nh, [nr]).score,
        "bleu_signature": str(bleu.get_signature()),
        "chrf_signature": str(chrf.get_signature()),
    }


def paired_bootstrap(hyps_a: list[str], hyps_b: list[str], refs: list[str], target: str,
                     n: int, seed: int = SEED, normalized: bool = False) -> dict[str, float]:
    """Resample sentence indices with replacement; count how often A beats B.

    Both systems are scored on the same resampled items every time.
    normalized=True scores the punctuation-normalized texts instead.
    """
    if normalized:
        hyps_a = [normalize(h, target) for h in hyps_a]
        hyps_b = [normalize(h, target) for h in hyps_b]
        refs = [normalize(x, target) for x in refs]
    bleu, chrf = scorers(target)
    rng = random.Random(seed)
    size = len(refs)
    wins = {"bleu": 0, "chrf++": 0}
    for _ in range(n):
        idx = [rng.randrange(size) for _ in range(size)]
        r = [refs[i] for i in idx]
        a = [hyps_a[i] for i in idx]
        b = [hyps_b[i] for i in idx]
        if bleu.corpus_score(a, [r]).score > bleu.corpus_score(b, [r]).score:
            wins["bleu"] += 1
        if chrf.corpus_score(a, [r]).score > chrf.corpus_score(b, [r]).score:
            wins["chrf++"] += 1
    return {f"p_a_better_{k}": v / n for k, v in wins.items()}


def references() -> dict[str, dict[str, str]]:
    sys.path.insert(0, str(ROOT / "src"))
    from load_test import load_frozen  # noqa: E402

    rows = load_frozen()
    return {lang: {str(r["id"]): r[field] for r in rows} for lang, field in REF_FIELD.items()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap", type=int, default=1000, help="bootstrap samples (0 to skip)")
    args = parser.parse_args()

    files = find_outputs()
    if not files:
        sys.exit("No output files in outputs/ yet.")
    refs_by_lang = references()
    RESULTS.mkdir(exist_ok=True)

    aligned = {}
    rows = []
    for (direction, system), path in files.items():
        target = direction.split("-")[1]
        ids, hyps, refs = align(read_outputs(path), refs_by_lang[target])
        aligned[(direction, system)] = (hyps, refs, target)
        s = score(hyps, refs, target)
        rows.append({"direction": direction, "system": system, "n_items": len(ids),
                     "bleu": round(s["bleu"], 2), "chrf++": round(s["chrf++"], 2),
                     "bleu_norm": round(s["bleu_norm"], 2), "chrf++_norm": round(s["chrf++_norm"], 2),
                     "bleu_signature": s["bleu_signature"], "chrf_signature": s["chrf_signature"]})
        print(f"{direction} {system:8s} BLEU {s['bleu']:6.2f}  chrF++ {s['chrf++']:6.2f}   "
              f"normalized: BLEU {s['bleu_norm']:6.2f}  chrF++ {s['chrf++_norm']:6.2f}")

    with open(RESULTS / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    sig_rows = []
    if args.bootstrap:
        for direction in ("ar-zh", "zh-ar"):
            for a, b in COMPARISONS:
                if (direction, a) in aligned and (direction, b) in aligned:
                    hyps_a, refs, target = aligned[(direction, a)]
                    hyps_b = aligned[(direction, b)][0]
                    for norm in (False, True):
                        p = paired_bootstrap(hyps_a, hyps_b, refs, target, args.bootstrap, normalized=norm)
                        sig_rows.append({"direction": direction, "system_a": a, "system_b": b,
                                         "scoring": "normalized" if norm else "raw",
                                         "samples": args.bootstrap, "seed": SEED, **p})
                        print(f"{direction} {a} beats {b} ({'normalized' if norm else 'raw'}): "
                              f"BLEU {p['p_a_better_bleu']:.3f} chrF++ {p['p_a_better_chrf++']:.3f} of resamples")
    if sig_rows:
        with open(RESULTS / "significance.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(sig_rows[0]))
            w.writeheader()
            w.writerows(sig_rows)
    print("Wrote results/metrics.csv" + (" and results/significance.csv" if sig_rows else ""))


if __name__ == "__main__":
    main()

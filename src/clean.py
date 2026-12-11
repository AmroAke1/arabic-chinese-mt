"""Clean the raw OPUS Arabic-Chinese data and build the LoRA training set.

Reads data/raw/<corpus>.tsv.gz (made by prepare_raw.py) and writes:
- data/clean/train.tsv.gz       training pairs (columns: source, line_no, ar, zh)
- data/clean/dev.tsv.gz         1,000 held-out pairs for early stopping
- data/clean/stats.json         counts per corpus and per reason
- data/cleaning_log.csv.gz      one row per removed or fixed pair, with the reason

Every check finds a real problem in the data. Reformatting (splitting,
joining, converting) is not counted as cleaning. Rules, in order:
  1. markup        remove subtitle markup: HTML tags, {\\an8}-style codes,
                   leading dialogue dashes (pair is FIXED, not removed)
  2. empty         one side is empty
  3. ar_script     Arabic side is not mostly Arabic letters
  4. zh_script     Chinese side is not mostly Han characters, or contains Arabic
  5. too_long      Arabic > 150 words or Chinese > 300 characters
  6. bad_ratio     character-length ratio ar/zh outside [0.7, 7] (likely misaligned)
  7. test_overlap  either side appears in the FLORES+ test set (leakage)
  8. duplicate     exact duplicate pair
  9. dup_source    same Arabic sentence already kept with another translation
 10. low_labse     LaBSE similarity < 0.6 (only with --labse; checks alignment)

Usage:
    python src/clean.py            # rules 1-9
    python src/clean.py --labse    # also rule 10 (needs sentence-transformers)
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

SEED = 42
# Training-set size per corpus (total 50,000). News is closest to FLORES+.
QUOTA = {"news_commentary": 25_000, "ted2020": 20_000, "opensubtitles": 5_000}
DEV_QUOTA = {"news_commentary": 500, "ted2020": 500}
LABSE_MODEL = "sentence-transformers/LaBSE"
LABSE_MIN = 0.6
RATIO_MIN, RATIO_MAX = 0.7, 7.0
MAX_AR_WORDS, MAX_ZH_CHARS = 150, 300

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
LOG = ROOT / "data" / "cleaning_log.csv.gz"

MARKUP = re.compile(r"<[^>]+>|\{\\[^}]*\}")
LEADING_DASH = re.compile(r"^\s*[-–—]\s*")
SPACES = re.compile(r"\s+")


def is_arabic(ch: str) -> bool:
    o = ord(ch)
    return 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF


def is_han(ch: str) -> bool:
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF


def letter_share(text: str, test) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(test(c) for c in letters) / len(letters)


def fix_markup(text: str) -> str:
    text = MARKUP.sub(" ", text)
    text = LEADING_DASH.sub("", text)
    return SPACES.sub(" ", text).strip()


def norm(text: str) -> str:
    """Normalised form for duplicate and overlap checks."""
    return SPACES.sub(" ", unicodedata.normalize("NFKC", text)).strip().lower()


def check_pair(ar: str, zh: str) -> str | None:
    """Return the name of the first rule (2-6) the pair breaks, or None."""
    if not ar or not zh:
        return "empty"
    if letter_share(ar, is_arabic) < 0.6:
        return "ar_script"
    if letter_share(zh, is_han) < 0.6 or any(is_arabic(c) for c in zh):
        return "zh_script"
    if len(ar.split()) > MAX_AR_WORDS or len(zh) > MAX_ZH_CHARS:
        return "too_long"
    ar_len, zh_len = len(ar.replace(" ", "")), len(zh.replace(" ", ""))
    if max(ar_len, zh_len) >= 10:
        ratio = ar_len / max(zh_len, 1)
        if not RATIO_MIN <= ratio <= RATIO_MAX:
            return "bad_ratio"
    return None


def read_raw(name: str):
    with gzip.open(RAW / f"{name}.tsv.gz", "rt", encoding="utf-8", newline="\n") as f:
        header = f.readline()
        assert header.startswith("source\tline_no"), f"unexpected header in {name}"
        for line in f:
            source, line_no, _doc, ar, zh = line.rstrip("\n").split("\t")
            yield source, int(line_no), ar, zh


def flores_test_set() -> set[str]:
    """Normalised FLORES+ devtest sentences, if the local cache exists."""
    sys.path.insert(0, str(ROOT / "src"))
    from load_test import CACHE_DIR, SPLIT  # noqa: E402

    cache = CACHE_DIR / f"{SPLIT}.jsonl"
    if not cache.exists():
        print("WARNING: FLORES+ cache missing; run `python src/load_test.py verify` "
              "first so test overlap can be removed.")
        return set()
    out = set()
    for line in cache.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        out.add(norm(row["arb_Arab"]))
        out.add(norm(row["zho_Hans"]))
    return out


def labse_scores(pairs: list[dict]) -> list[float]:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(LABSE_MODEL)
    a = model.encode([p["ar"] for p in pairs], batch_size=64, normalize_embeddings=True,
                     show_progress_bar=True)
    z = model.encode([p["zh"] for p in pairs], batch_size=64, normalize_embeddings=True,
                     show_progress_bar=True)
    return [float((x * y).sum()) for x, y in zip(a, z)]


def gz_text_writer(path: Path):
    raw = open(path, "wb")
    gz = gzip.GzipFile(fileobj=raw, mode="wb", mtime=0)
    return raw, gz, io.TextIOWrapper(gz, encoding="utf-8", newline="\n")


def write_tsv(path: Path, rows: list[dict]) -> None:
    raw, gz, out = gz_text_writer(path)
    out.write("source\tline_no\tar\tzh\n")
    for r in rows:
        out.write(f"{r['source']}\t{r['line_no']}\t{r['ar']}\t{r['zh']}\n")
    out.close(); gz.close(); raw.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labse", action="store_true", help="also filter by LaBSE similarity")
    args = parser.parse_args()

    test_set = flores_test_set()
    CLEAN.mkdir(parents=True, exist_ok=True)
    log_raw, log_gz, log_txt = gz_text_writer(LOG)
    log = csv.writer(log_txt, lineterminator="\n")
    log.writerow(["source", "line_no", "action", "reason"])

    stats: dict[str, Counter] = {}
    survivors: dict[str, list[dict]] = {}
    seen_pairs: set[tuple[str, str]] = set()
    seen_ar: set[str] = set()

    for name in QUOTA:
        c = stats.setdefault(name, Counter())
        kept = survivors.setdefault(name, [])
        for source, line_no, ar, zh in read_raw(name):
            c["raw"] += 1
            new_ar, new_zh = fix_markup(ar), fix_markup(zh)
            if (new_ar, new_zh) != (ar.strip(), zh.strip()):
                c["fixed_markup"] += 1
                log.writerow([source, line_no, "fixed", "markup"])
            ar, zh = new_ar, new_zh
            reason = check_pair(ar, zh)
            if reason is None and (norm(ar) in test_set or norm(zh) in test_set):
                reason = "test_overlap"
            if reason is None:
                key = (norm(ar), norm(zh))
                if key in seen_pairs:
                    reason = "duplicate"
                elif key[0] in seen_ar:
                    reason = "dup_source"
                else:
                    seen_pairs.add(key)
                    seen_ar.add(key[0])
            if reason:
                c[f"removed_{reason}"] += 1
                log.writerow([source, line_no, "removed", reason])
                continue
            c["kept_after_rules"] += 1
            kept.append({"source": source, "line_no": line_no, "ar": ar, "zh": zh})
        print(f"{name}: {c['raw']:,} raw -> {c['kept_after_rules']:,} after rules")

    rng = random.Random(SEED)
    train, dev = [], []
    for name, rows in survivors.items():
        rng.shuffle(rows)
        n_dev = DEV_QUOTA.get(name, 0)
        need = QUOTA[name]
        pool = rows[n_dev: n_dev + (int(need * 1.25) if args.labse else need)]
        if args.labse:
            scores = labse_scores(pool)
            good = []
            for row, s in zip(pool, scores):
                if s < LABSE_MIN:
                    stats[name]["removed_low_labse"] += 1
                    log.writerow([row["source"], row["line_no"], "removed", "low_labse"])
                else:
                    good.append(row)
            pool = good
        chosen = pool[:need]
        if len(chosen) < need:
            print(f"WARNING: {name} has only {len(chosen):,} usable pairs (quota {need:,}).")
        stats[name]["train"] = len(chosen)
        stats[name]["dev"] = len(rows[:n_dev])
        train.extend(chosen)
        dev.extend(rows[:n_dev])

    log_txt.close(); log_gz.close(); log_raw.close()
    train.sort(key=lambda r: (r["source"], r["line_no"]))
    dev.sort(key=lambda r: (r["source"], r["line_no"]))
    write_tsv(CLEAN / "train.tsv.gz", train)
    write_tsv(CLEAN / "dev.tsv.gz", dev)

    summary = {
        "seed": SEED,
        "labse_filter": args.labse,
        "flores_overlap_checked": bool(test_set),
        "train_pairs": len(train),
        "dev_pairs": len(dev),
        "per_corpus": {k: dict(v) for k, v in stats.items()},
    }
    (CLEAN / "stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Train: {len(train):,} pairs, dev: {len(dev):,} pairs. Details in data/clean/stats.json")


if __name__ == "__main__":
    main()

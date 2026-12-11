"""Turn the OPUS Moses downloads into raw files small enough to commit.

The full OPUS downloads live in data/opus_download/ (git-ignored, too large for
GitHub). This script writes data/raw/<corpus>.tsv.gz, which IS committed. The
text is not changed: each line pair is copied as it is, with only tab
characters replaced by spaces so the TSV format stays valid.

- News-Commentary v16 (ar-zh): every pair.
- TED2020 v1 (ar-zh_cn): every pair.
- OpenSubtitles v2018 (ar-zh_cn): 7.8M pairs is too large, so we keep whole
  movies (documents) chosen at random with a fixed seed until we reach
  OS_TARGET_PAIRS. Whole movies keep scenes intact for the subtitle bonus.

Output columns: source, line_no (1-based line in the OPUS file), doc (movie
file for OpenSubtitles, empty otherwise), ar, zh.

Usage:
    python src/prepare_raw.py
"""

from __future__ import annotations

import gzip
import io
import random
from pathlib import Path

SEED = 42
OS_TARGET_PAIRS = 300_000

ROOT = Path(__file__).resolve().parent.parent
DOWNLOAD = ROOT / "data" / "opus_download"
RAW = ROOT / "data" / "raw"

CORPORA = {
    "news_commentary": ("news_commentary/News-Commentary.ar-zh.ar",
                        "news_commentary/News-Commentary.ar-zh.zh"),
    "ted2020": ("ted2020/TED2020.ar-zh_cn.ar",
                "ted2020/TED2020.ar-zh_cn.zh_cn"),
    "opensubtitles": ("opensubtitles/OpenSubtitles.ar-zh_cn.ar",
                      "opensubtitles/OpenSubtitles.ar-zh_cn.zh_cn"),
}
OS_IDS = "opensubtitles/OpenSubtitles.ar-zh_cn.ids"


def open_gz_writer(path: Path):
    """gzip writer with a fixed timestamp, so the same input gives the same bytes."""
    raw = open(path, "wb")
    gz = gzip.GzipFile(fileobj=raw, mode="wb", mtime=0)
    return raw, gz, io.TextIOWrapper(gz, encoding="utf-8", newline="\n")


def tsv_field(text: str) -> str:
    return text.rstrip("\n").replace("\r", " ").replace("\t", " ")


def os_docs(ids_path: Path) -> list[tuple[str, int]]:
    """Return [(doc, n_lines)] in file order, from the first column of the .ids file."""
    docs: list[tuple[str, int]] = []
    with open(ids_path, encoding="utf-8") as f:
        for line in f:
            doc = line.split("\t", 1)[0]
            if docs and docs[-1][0] == doc:
                docs[-1] = (doc, docs[-1][1] + 1)
            else:
                docs.append((doc, 1))
    return docs


def choose_docs(docs: list[tuple[str, int]], target: int, seed: int) -> set[int]:
    """Pick document indices at random until their line count reaches the target."""
    order = list(range(len(docs)))
    random.Random(seed).shuffle(order)
    chosen, total = set(), 0
    for i in order:
        if total >= target:
            break
        chosen.add(i)
        total += docs[i][1]
    return chosen


def write_corpus(name: str) -> int:
    ar_path, zh_path = (DOWNLOAD / p for p in CORPORA[name])
    keep_lines = None  # None = keep every line
    doc_of_line: list[str] = []
    if name == "opensubtitles":
        docs = os_docs(DOWNLOAD / OS_IDS)
        chosen = choose_docs(docs, OS_TARGET_PAIRS, SEED)
        keep_lines = []
        for i, (doc, n) in enumerate(docs):
            keep_lines.extend([i in chosen] * n)
            doc_of_line.extend([doc] * n)

    out_path = RAW / f"{name}.tsv.gz"
    raw, gz, out = open_gz_writer(out_path)
    written = 0
    with open(ar_path, encoding="utf-8") as fa, open(zh_path, encoding="utf-8") as fz:
        out.write("source\tline_no\tdoc\tar\tzh\n")
        for n, (ar, zh) in enumerate(zip(fa, fz), start=1):
            if keep_lines is not None and not keep_lines[n - 1]:
                continue
            doc = doc_of_line[n - 1] if doc_of_line else ""
            out.write(f"{name}\t{n}\t{doc}\t{tsv_field(ar)}\t{tsv_field(zh)}\n")
            written += 1
    out.close()
    gz.close()
    raw.close()
    size_mb = out_path.stat().st_size / 1e6
    print(f"{name}: {written:,} pairs -> {out_path.relative_to(ROOT)} ({size_mb:.1f} MB)")
    if size_mb > 95:
        print(f"  WARNING: {out_path.name} is close to GitHub's 100 MB limit.")
    return written


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name in CORPORA:
        write_corpus(name)


if __name__ == "__main__":
    main()

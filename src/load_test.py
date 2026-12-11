"""Freeze and load the FLORES+ Arabic-Chinese test set.

FLORES+ is a gated dataset whose terms forbid re-hosting it where web crawlers
can reach it, so this repository commits only the frozen sentence IDs, the
dataset revision and SHA-256 hashes. The text itself is downloaded from
Hugging Face (after accepting the dataset terms) and cached in
data/test/flores_cache/, which is git-ignored.

Usage:
    python src/load_test.py freeze   # run once, before anyone sees model output
    python src/load_test.py verify   # check a local download matches the frozen set
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

DATASET = "openlanguagedata/flores_plus"
SPLIT = "devtest"
# FLORES+ config names. NLLB calls Mandarin zho_Hans; FLORES+ calls it cmn_Hans.
FLORES_CONFIGS = {"arb_Arab": "arb_Arab", "zho_Hans": "cmn_Hans"}

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "data" / "test"
CACHE_DIR = TEST_DIR / "flores_cache"
IDS_FILE = TEST_DIR / "frozen_ids.txt"
MANIFEST_FILE = TEST_DIR / "manifest.json"


def sha256_lines(lines: list[str]) -> str:
    """Hash a list of strings joined by newlines. Order matters."""
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def pair_rows(arabic: dict[int, str], chinese: dict[int, str]) -> list[dict]:
    """Join two {id: text} maps on id. Fails loudly if the ID sets differ."""
    if set(arabic) != set(chinese):
        missing = sorted(set(arabic) ^ set(chinese))[:10]
        raise ValueError(f"Arabic and Chinese ID sets differ, e.g. {missing}")
    return [
        {"id": i, "arb_Arab": arabic[i], "zho_Hans": chinese[i]}
        for i in sorted(arabic)
    ]


def download() -> tuple[list[dict], str]:
    """Download both sides of the split and return paired rows + dataset revision."""
    from datasets import load_dataset
    from huggingface_hub import HfApi

    revision = HfApi().dataset_info(DATASET).sha
    sides = {}
    for nllb_code, flores_config in FLORES_CONFIGS.items():
        ds = load_dataset(DATASET, flores_config, split=SPLIT, revision=revision)
        sides[nllb_code] = {int(r["id"]): r["text"] for r in ds}
    return pair_rows(sides["arb_Arab"], sides["zho_Hans"]), revision


def write_cache(rows: list[dict]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(CACHE_DIR / f"{SPLIT}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def freeze() -> None:
    if IDS_FILE.exists():
        sys.exit(f"{IDS_FILE} already exists. The test set is frozen; do not re-freeze.")
    rows, revision = download()
    ids = [str(r["id"]) for r in rows]
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    IDS_FILE.write_text("\n".join(ids) + "\n", encoding="utf-8")
    manifest = {
        "dataset": DATASET,
        "revision": revision,
        "split": SPLIT,
        "configs": FLORES_CONFIGS,
        "n_items": len(rows),
        "ids_sha256": sha256_lines(ids),
        "arb_Arab_text_sha256": sha256_lines([r["arb_Arab"] for r in rows]),
        "zho_Hans_text_sha256": sha256_lines([r["zho_Hans"] for r in rows]),
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    write_cache(rows)
    print(f"Froze {len(rows)} items at revision {revision}.")
    print(f"Commit {IDS_FILE.relative_to(ROOT)} and {MANIFEST_FILE.relative_to(ROOT)} now.")


def load_frozen() -> list[dict]:
    """Return the frozen test rows, downloading them if the cache is missing.

    Every other script should get test data through this function.
    """
    manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    cache = CACHE_DIR / f"{SPLIT}.jsonl"
    if cache.exists():
        rows = [json.loads(line) for line in cache.read_text(encoding="utf-8").splitlines()]
    else:
        rows, _ = download()
        write_cache(rows)
    frozen_ids = IDS_FILE.read_text(encoding="utf-8").split()
    by_id = {str(r["id"]): r for r in rows}
    rows = [by_id[i] for i in frozen_ids]
    check(rows, manifest)
    return rows


def check(rows: list[dict], manifest: dict) -> None:
    """Raise if the rows do not match the frozen manifest."""
    got = {
        "ids_sha256": sha256_lines([str(r["id"]) for r in rows]),
        "arb_Arab_text_sha256": sha256_lines([r["arb_Arab"] for r in rows]),
        "zho_Hans_text_sha256": sha256_lines([r["zho_Hans"] for r in rows]),
    }
    for key, value in got.items():
        if value != manifest[key]:
            raise ValueError(f"Test set does not match the frozen manifest ({key}).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["freeze", "verify"])
    args = parser.parse_args()
    if args.command == "freeze":
        freeze()
    else:
        rows = load_frozen()
        print(f"OK: {len(rows)} items match the frozen manifest.")


if __name__ == "__main__":
    main()

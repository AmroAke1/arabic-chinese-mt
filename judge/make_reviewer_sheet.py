"""Pick 50 held-out items per direction for the bilingual reviewers and write blind sheets.

The 50 items per direction are a seeded random subset of the 150 judged items, so every reviewer
label can be compared with the judge's round 1 verdict on the same item (calibration kappa).

Files written:
    judge/reviewer_items.json                 IDs only, safe to commit
    judge/reviewer_sheet_ar-zh.csv            source + candidates A and B, BLIND, contains FLORES+ text
    judge/reviewer_sheet_zh-ar.csv            same for the other direction
The two sheets hold FLORES+ text, so they are git-ignored. Send them to the reviewers privately
(or inside the password-protected zip). Candidates A and B use the round 1 order from the
mapping, and the sheets never say which one is direct or pivot.

Usage:
    py -3.12 judge/make_reviewer_sheet.py
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "judge"))

from make_mapping import DIRECTIONS, SEED, load_secret, round_order  # noqa: E402

N_REVIEW = 50
ITEMS_FILE = ROOT / "judge" / "reviewer_items.json"
LANGS = {"ar-zh": ("arb_Arab", "zho_Hans"), "zh-ar": ("zho_Hans", "arb_Arab")}


def pick_items(mapping: dict, seed: int = SEED, n: int = N_REVIEW) -> dict[str, list[dict]]:
    """Seeded random subset of each direction's judged items, sorted by numeric ID."""
    picked = {}
    for direction in DIRECTIONS:
        entries = mapping[direction]
        if n > len(entries):
            raise ValueError(f"Cannot pick {n} reviewer items from {len(entries)} judged items")
        rng = random.Random(f"{seed}:reviewer:{direction}")
        picked[direction] = sorted(rng.sample(entries, n), key=lambda e: int(e["id"]))
    return picked


def sheet_rows(direction: str, entries: list[dict], flores: dict, outputs: dict) -> list[dict]:
    """One blind row per item: source and candidates A and B in the round 1 order."""
    src_code, _ = LANGS[direction]
    rows = []
    for entry in entries:
        a_system, b_system = round_order(entry, 1)
        item = entry["id"]
        rows.append({
            "id": item,
            "source": flores[item][src_code],
            "candidate_A": outputs[a_system][item],
            "candidate_B": outputs[b_system][item],
            "your_choice (A, B or tie)": "",
        })
    return rows


def main() -> None:
    from load_test import load_frozen
    from run_judge import load_outputs

    flores = {str(r["id"]): r for r in load_frozen()}
    picked = pick_items(load_secret())
    ITEMS_FILE.write_text(
        json.dumps({d: [e["id"] for e in picked[d]] for d in picked}, indent=1) + "\n", encoding="utf-8"
    )
    for direction, entries in picked.items():
        outputs = {s: load_outputs(direction, s) for s in ("direct", "pivot")}
        rows = sheet_rows(direction, entries, flores, outputs)
        path = ROOT / "judge" / f"reviewer_sheet_{direction}.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel reads Arabic/Chinese
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Wrote {path.relative_to(ROOT)} ({len(rows)} items)")
    print(f"Wrote {ITEMS_FILE.relative_to(ROOT)} (IDs only, safe to commit).")
    print("The two reviewer_sheet_*.csv files contain FLORES+ text: do NOT commit them.")


if __name__ == "__main__":
    main()

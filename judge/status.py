"""Summarize judge/judgments.jsonl: how many items are done, why some failed, and who wins.

Uses the LAST line for each (direction, item, round), so retried items count once.
Contains no FLORES+ text: the file only holds IDs, system names and verdicts.

Usage:
    py -3.12 judge/status.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

JUDGMENTS = Path(__file__).resolve().parent / "judgments.jsonl"


def latest(path: Path | None = None) -> dict[tuple, dict]:
    path = path or JUDGMENTS
    last: dict[tuple, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line:
            r = json.loads(line)
            last[(r["direction"], r["id"], r["round"])] = r
    return last


def main() -> None:
    last = latest()
    errors = [r for r in last.values() if r["winner"] == "error"]
    print(f"{len(last)} items judged, {len(errors)} still failing")
    if errors:
        reasons = Counter((r.get("stop_reason"), r.get("error")) for r in errors)
        print("why (stop_reason, exception):", dict(reasons))
        per_cell = Counter((r["direction"], r["round"]) for r in errors)
        print("failing per (direction, round):", dict(sorted(per_cell.items())))
    print()
    print(f"{'direction':9} {'round':5} {'direct':>6} {'pivot':>6} {'tie':>4} {'error':>5}")
    for direction in ("ar-zh", "zh-ar"):
        for round_no in (1, 2, 3):
            counts = Counter(r["winner"] for r in last.values()
                             if r["direction"] == direction and r["round"] == round_no)
            print(f"{direction:9} {round_no:5} {counts['direct']:6} {counts['pivot']:6} "
                  f"{counts['tie']:4} {counts['error']:5}")


if __name__ == "__main__":
    main()

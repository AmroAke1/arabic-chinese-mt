"""Agreement between judges (pairwise kappa) and calibration against the human reviewers.

Judges: claude (the baseline, rounds 1 and 2), llama, gptoss, mistral (the council members) and
council (their majority vote). Only the items that all of them judged are used (the 50 reviewer
items per direction).

Rules, fixed before looking at any results:
  * Each judge sees every item in two orders. Its verdict for the item is "direct" or "pivot" only
    if both orders pick the same system; if the two orders disagree, or either says tie, the
    verdict is "tie" (no stable preference). Claude uses its rounds 1 and 2 (rounds 1 and 3 have
    the same order and round 3 shows the reference, so it is left out here).
  * Council verdict for one order: the system at least 2 of the 3 models chose; otherwise "tie".
    Then the two orders are combined with the rule above. The number of council ties is reported.
  * Cohen's kappa over the labels direct / pivot / tie, per direction.
  * Reviewer labels: judge/reviewer_labels_ar-zh.csv and judge/reviewer_labels_zh-ar.csv, the
    returned reviewer sheets with the column "your_choice (A, B or tie)" filled in. A and B are
    turned back into systems with the round 1 order from the mapping. If a file is missing, the
    calibration part is skipped.

Output: judge/agreement.json (numbers only, no FLORES+ text) and a printed summary.

Usage:  py -3.12 judge/analyze_agreement.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "judge"))

CLAUDE_FILE = ROOT / "judge" / "judgments.jsonl"
COUNCIL_FILE = ROOT / "judge" / "council_judgments.jsonl"
OUT_FILE = ROOT / "judge" / "agreement.json"
DIRECTIONS = ("ar-zh", "zh-ar")
MEMBERS = ("llama", "gptoss", "mistral")
LABELS = ("direct", "pivot", "tie")
CHOICE_COLUMN = "your_choice (A, B or tie)"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def combine_orders(first: str, second: str) -> str:
    """Stable verdict across the two orders, else tie."""
    return first if first == second and first in ("direct", "pivot") else "tie"


def majority(votes: list[str]) -> str:
    """At least 2 of 3 agree on direct or pivot, else tie."""
    label, count = Counter(votes).most_common(1)[0]
    return label if count >= 2 and label in ("direct", "pivot") else "tie"


def kappa(x: list[str], y: list[str]) -> float | None:
    """Cohen's kappa; None when it is undefined (both judges always give the same single label)."""
    n = len(x)
    if n == 0:
        return None
    observed = sum(a == b for a, b in zip(x, y)) / n
    cx, cy = Counter(x), Counter(y)
    expected = sum(cx[k] * cy[k] for k in LABELS) / (n * n)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def last_by_key(rows: list[dict], key_fields: tuple[str, ...]) -> dict:
    latest = {}
    for r in rows:
        if r["winner"] != "error":
            latest[tuple(r[k] for k in key_fields)] = r["winner"]
    return latest


def judge_verdicts(direction: str, ids: list[str]) -> tuple[dict[str, dict[str, str]], int]:
    """judge name -> item id -> verdict. Also returns how many council order-verdicts were ties."""
    claude = last_by_key([r for r in read_jsonl(CLAUDE_FILE) if r["direction"] == direction],
                         ("id", "round"))
    council_rows = [r for r in read_jsonl(COUNCIL_FILE) if r["direction"] == direction]
    member = last_by_key(council_rows, ("id", "order", "model"))
    verdicts: dict[str, dict[str, str]] = {name: {} for name in ("claude", *MEMBERS, "council")}
    council_order_ties = 0
    for item in ids:
        r1, r2 = claude.get((item, 1)), claude.get((item, 2))
        if r1 and r2:
            verdicts["claude"][item] = combine_orders(r1, r2)
        per_order = {}
        for order in (1, 2):
            votes = [member.get((item, order, m)) for m in MEMBERS]
            if all(votes):
                per_order[order] = majority(votes)
                council_order_ties += per_order[order] == "tie"
        for m in MEMBERS:
            a, b = member.get((item, 1, m)), member.get((item, 2, m))
            if a and b:
                verdicts[m][item] = combine_orders(a, b)
        if len(per_order) == 2:
            verdicts["council"][item] = combine_orders(per_order[1], per_order[2])
    return verdicts, council_order_ties


def reviewer_verdicts(direction: str, mapping: dict) -> dict[str, str]:
    from make_mapping import round_order

    path = ROOT / "judge" / f"reviewer_labels_{direction}.csv"
    if not path.exists():
        return {}
    by_id = {e["id"]: e for e in mapping[direction]}
    labels = {}
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            choice = (row.get(CHOICE_COLUMN) or "").strip().lower()
            entry = by_id.get(str(row["id"]))
            if entry is None or choice not in ("a", "b", "tie"):
                continue
            a_system, b_system = round_order(entry, 1)
            labels[str(row["id"])] = {"a": a_system, "b": b_system, "tie": "tie"}[choice]
    return labels


def pairwise(verdicts: dict[str, dict[str, str]]) -> dict[str, dict]:
    out = {}
    for first, second in combinations(verdicts, 2):
        shared = sorted(set(verdicts[first]) & set(verdicts[second]))
        k = kappa([verdicts[first][i] for i in shared], [verdicts[second][i] for i in shared])
        agree = sum(verdicts[first][i] == verdicts[second][i] for i in shared)
        out[f"{first} vs {second}"] = {"items": len(shared), "agree": agree,
                                       "kappa": None if k is None else round(k, 3)}
    return out


def main() -> None:
    from make_mapping import load_secret

    mapping = load_secret()
    ids_file = json.loads((ROOT / "judge" / "reviewer_items.json").read_text(encoding="utf-8"))
    report = {}
    for direction in DIRECTIONS:
        ids = [str(i) for i in ids_file[direction]]
        verdicts, council_ties = judge_verdicts(direction, ids)
        reviewers = reviewer_verdicts(direction, mapping)
        complete = set(ids)
        for name in verdicts:
            complete &= set(verdicts[name])
        verdicts = {name: {i: v for i, v in d.items() if i in complete} for name, d in verdicts.items()}
        section = {
            "items_judged_by_all": len(complete),
            "council_order_verdicts_that_were_ties": council_ties,
            "label_counts": {n: dict(Counter(d.values())) for n, d in verdicts.items()},
            "judge_pairs": pairwise(verdicts),
        }
        if reviewers:
            with_reviewer = {n: {i: v for i, v in d.items() if i in reviewers} for n, d in verdicts.items()}
            with_reviewer["reviewer"] = {i: v for i, v in reviewers.items() if i in complete}
            section["reviewer_label_counts"] = dict(Counter(with_reviewer["reviewer"].values()))
            section["calibration_vs_reviewer"] = {
                pair: stats for pair, stats in pairwise(with_reviewer).items() if "reviewer" in pair}
        report[direction] = section
        print(f"\n== {direction}: {len(complete)} items judged by every judge ==")
        for pair, stats in section["judge_pairs"].items():
            print(f"  {pair:20} agree {stats['agree']}/{stats['items']}  kappa {stats['kappa']}")
        for pair, stats in section.get("calibration_vs_reviewer", {}).items():
            print(f"  [reviewer] {pair:20} agree {stats['agree']}/{stats['items']}  kappa {stats['kappa']}")
        if not reviewers:
            print("  (no reviewer labels yet, calibration skipped)")
    OUT_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote {OUT_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

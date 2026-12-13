"""List the items where Claude and the council disagree, for reading (step 7).

Writes judge/disagreements_ar-zh.csv and judge/disagreements_zh-ar.csv (UTF-8 with BOM, open them
in Excel). Each row has the item id, the verdicts (Claude, council, the three members, and the
reviewer label if judge/reviewer_labels_*.csv exists), the source sentence, the direct translation,
the pivot translation and the English pivot sentence. The files contain FLORES+ text, so they are
git-ignored and stay on this computer.

Rows are sorted with the strongest disagreements first: Claude says direct and the council says
pivot or the other way round, then the ones where one side says tie.

Usage:  py -3.12 judge/list_disagreements.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "judge"))
sys.path.insert(0, str(ROOT / "src"))

import analyze_agreement as aa  # noqa: E402
from run_judge import DIRECTIONS as CODES  # noqa: E402


def read_outputs(direction: str, system: str) -> dict[str, dict]:
    path = ROOT / "outputs" / f"{direction}_{system}.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {str(r["id"]): r for r in rows}


def severity(claude: str, council: str) -> int:
    """0 = they chose opposite systems (most interesting), 1 = one of them said tie."""
    return 0 if "tie" not in (claude, council) else 1


def main() -> None:
    from load_test import load_frozen
    from make_mapping import load_secret

    flores = {str(r["id"]): r for r in load_frozen()}
    mapping = load_secret()
    ids_file = json.loads((ROOT / "judge" / "reviewer_items.json").read_text(encoding="utf-8"))
    for direction in aa.DIRECTIONS:
        ids = [str(i) for i in ids_file[direction]]
        verdicts, _ = aa.judge_verdicts(direction, ids)
        reviewers = aa.reviewer_verdicts(direction, mapping)
        direct, pivot = read_outputs(direction, "direct"), read_outputs(direction, "pivot")
        src_code = CODES[direction][0]
        rows = []
        for item in ids:
            claude, council = verdicts["claude"].get(item), verdicts["council"].get(item)
            if claude is None or council is None or claude == council:
                continue
            rows.append({
                "severity": severity(claude, council), "id": item, "claude": claude, "council": council,
                "llama": verdicts["llama"].get(item, ""), "gptoss": verdicts["gptoss"].get(item, ""),
                "mistral": verdicts["mistral"].get(item, ""), "reviewer": reviewers.get(item, ""),
                "source": flores[item][src_code], "direct_translation": direct[item]["output"],
                "pivot_translation": pivot[item]["output"],
                "english_pivot": pivot[item].get("english_pivot", ""),
            })
        rows.sort(key=lambda r: (r["severity"], int(r["id"])))
        path = ROOT / "judge" / f"disagreements_{direction}.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["id"])
            writer.writeheader()
            writer.writerows(rows)
        kinds = Counter((r["claude"], r["council"]) for r in rows)
        print(f"{direction}: {len(rows)} disagreements out of {len(ids)} items -> {path.name}")
        for (claude, council), count in kinds.most_common():
            print(f"   Claude {claude:6} / council {council:6}: {count}")


if __name__ == "__main__":
    main()

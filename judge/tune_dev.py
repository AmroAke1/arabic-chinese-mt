"""Check the judge prompt on FLORES+ DEV only (never devtest).

For each direction it builds 20 pairs from the human references of 20 dev sentences. One side is
the intact reference. The other side is deliberately broken:
  - 10 pairs: cut in half (a lot of meaning missing)
  - 10 pairs: the reference of a different sentence (wrong meaning, fluent text)
The intact reference should always win. The script reports accuracy per kind of break and how
often the judge picked position A, which shows position bias.

Usage:
    py -3.12 judge/tune_dev.py            # 80 API calls (20 pairs x 2 directions x 2 orders)
    py -3.12 judge/tune_dev.py --dry-run  # print one pair, no API calls

Only item IDs and counts are saved (judge/dev_tuning_<version>.json), never text.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "judge"))

from cf_check import load_env  # noqa: E402
from run_judge import (  # noqa: E402
    DIRECTIONS, MODEL, PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt, call_judge,
)

SEED = 42
N_PAIRS = 20
MANIFEST = ROOT / "data" / "test" / "manifest.json"


def load_dev() -> dict[str, dict[int, str]]:
    from datasets import load_dataset

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sides = {}
    for code, config in manifest["configs"].items():
        ds = load_dataset(manifest["dataset"], config, split="dev", revision=manifest["revision"])
        sides[code] = {int(r["id"]): r["text"] for r in ds}
    return sides


def make_pairs(dev: dict, direction: str, rng: random.Random) -> list[dict]:
    """20 pairs: good = intact reference, bad = broken version. Position of good is random."""
    src_code, tgt_code = DIRECTIONS[direction]
    ids = sorted(dev[src_code])
    chosen = rng.sample(ids, N_PAIRS)
    pairs = []
    for n, item in enumerate(chosen):
        good = dev[tgt_code][item]
        if n < N_PAIRS // 2:
            kind, bad = "cut_in_half", good[: max(1, len(good) // 2)]
        else:
            other = rng.choice([i for i in ids if i != item])
            kind, bad = "wrong_sentence", dev[tgt_code][other]
        pairs.append({"id": item, "kind": kind, "source": dev[src_code][item], "good": good, "bad": bad})
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    dev = load_dev()
    rng = random.Random(SEED)
    plan = {d: make_pairs(dev, d, rng) for d in DIRECTIONS}
    if args.dry_run:
        pair = plan["ar-zh"][0]
        src_code, tgt_code = DIRECTIONS["ar-zh"]
        print(SYSTEM_PROMPT + "\n")
        print(build_user_prompt(src_code, tgt_code, pair["source"], pair["good"], pair["bad"]))
        return

    env = load_env()
    if not env.get("ANTHROPIC_API_KEY"):
        sys.exit(".env has no ANTHROPIC_API_KEY line.")
    import anthropic

    client = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], max_retries=5)
    summary = {"prompt_version": PROMPT_VERSION, "model": MODEL, "results": {}}
    for direction, pairs in plan.items():
        src_code, tgt_code = DIRECTIONS[direction]
        stats = {"cut_in_half": [0, 0], "wrong_sentence": [0, 0]}  # [correct, total]
        a_picks = total = errors = 0
        for pair in pairs:
            for good_first in (True, False):
                a, b = (pair["good"], pair["bad"]) if good_first else (pair["bad"], pair["good"])
                raw, *_ = call_judge(client, build_user_prompt(src_code, tgt_code, pair["source"], a, b))
                total += 1
                if raw == "ERROR":
                    errors += 1
                    continue
                a_picks += raw == "A"
                correct = raw == ("A" if good_first else "B")
                stats[pair["kind"]][0] += correct
                stats[pair["kind"]][1] += 1
        summary["results"][direction] = {
            "accuracy": {k: f"{c}/{t}" for k, (c, t) in stats.items()},
            "picked_A": f"{a_picks}/{total - errors}", "errors": errors,
            "ids": [p["id"] for p in pairs],
        }
        print(direction, summary["results"][direction]["accuracy"],
              "picked A:", summary["results"][direction]["picked_A"], "errors:", errors)
    out = ROOT / "judge" / f"dev_tuning_{PROMPT_VERSION}.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

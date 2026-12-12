"""Run the NLLB baselines on the frozen FLORES+ test set: both directions, direct and pivot (and adapter).

Writes outputs/<ar-zh|zh-ar>_<direct|pivot|adapter>.jsonl, one line per test item:
    {"id", "output", "english_pivot" (pivot files only), plus the settings, revision and date}
This is the format src/metrics.py and src/comet_score.py read.

Usage:
    python src/run_routes.py                       # all 4 files
    python src/run_routes.py --limit 20 --out-dir outputs/smoke   # quick check, not for results
    python src/run_routes.py --routes adapter      # the LoRA adapter (direct route), after src/train_adapter.py
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_test import load_frozen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIRECTIONS = {"ar-zh": ("arb_Arab", "zho_Hans"), "zh-ar": ("zho_Hans", "arb_Arab")}
ROUTES = ("direct", "pivot")


def build_records(ids: list, outputs: list[str], meta: dict, english: list[str] | None = None) -> list[dict]:
    """One record per test item, in test-set order. Fails if the lists don't line up."""
    if len(ids) != len(outputs) or (english is not None and len(english) != len(ids)):
        raise ValueError("ids, outputs and english_pivot must have the same length")
    records = []
    for k, (i, out) in enumerate(zip(ids, outputs)):
        rec = {"id": str(i), "output": out}
        if english is not None:
            rec["english_pivot"] = english[k]
        rec.update(meta)
        records.append(rec)
    return records


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--directions", default="ar-zh,zh-ar")
    p.add_argument("--routes", default="direct,pivot")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--limit", type=int, default=0, help="first N items only (smoke test)")
    p.add_argument("--out-dir", default=str(ROOT / "outputs"))
    args = p.parse_args()

    import torch
    import transformers

    from translate import SETTINGS, load, pivot_batch, translate_batch

    rows = load_frozen()  # checks the frozen IDs and text hashes
    if args.limit:
        rows = rows[:args.limit]
        if Path(args.out_dir).resolve() == (ROOT / "outputs").resolve():
            sys.exit("--limit writes partial files; use --out-dir outputs/smoke")
    _, _, revision, device = load()
    hardware = torch.cuda.get_device_name(0) if device == "cuda" else platform.processor() or "CPU"
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for direction in args.directions.split(","):
        src, tgt = DIRECTIONS[direction]
        ids = [r["id"] for r in rows]
        texts = [r[src] for r in rows]
        for route in args.routes.split(","):
            meta = {"route": route, "src": src, "tgt": tgt, **SETTINGS, "revision": revision,
                    "transformers": transformers.__version__, "hardware": hardware, "date": date}
            if route == "direct":
                outputs, hit = translate_batch(texts, src, tgt, batch_size=args.batch_size)
                records = build_records(ids, outputs, meta)
            elif route == "adapter":
                outputs, hit = translate_batch(texts, src, tgt, adapter=True, batch_size=args.batch_size)
                meta["lora_rank"] = json.loads((ROOT / "adapter" / "adapter_config.json").read_text())["r"]
                records = build_records(ids, outputs, meta)
            elif route == "pivot":
                english, outputs, hit = pivot_batch(texts, src, tgt, batch_size=args.batch_size)
                records = build_records(ids, outputs, meta, english)
            else:
                sys.exit(f"Unknown route {route}")
            path = Path(args.out_dir) / f"{direction}_{route}.jsonl"
            write_jsonl(path, records)
            empty = sum(1 for o in outputs if not o)
            print(f"{path.name}: {len(records)} items, {empty} empty, {hit} hit max_new_tokens")
            if hit:
                print(f"  WARNING: {hit} outputs reached max_new_tokens and may be cut off; check them")


if __name__ == "__main__":
    main()

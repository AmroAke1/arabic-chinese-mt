"""Trace pivot failures through the saved English string, and count the failure types per route.

For every test item it puts the source, the English pivot, the pivot output, the direct output and
the reference side by side, and flags these failure types:

    cut_at_comma      the output ends with a comma: the decoder stopped mid-sentence
    latin_name        Latin-script words from the English copied into the Chinese output
    number_lost       a number in one step is missing from the next (step 1: source -> English,
                      step 2: English -> target)
    loop              the same token or chunk repeated over and over
    much_shorter      the output has under 60% of the reference's characters (content dropped)

For pivot outputs it also says which step broke: step 1 (the English is already wrong or short) or
step 2 (the English is complete, the final output is not). The flags only find candidates; a person
who reads both languages decides which ones are real failures (docs/pivot_failures.md).

Writes results/pivot_trace.csv (one row per flagged item) and results/pivot_trace_summary.csv
(counts per direction, route and flag). Needs the FLORES+ test set (Hugging Face login), no GPU.

Usage:  python src/trace_pivot.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
DIRECTIONS = {"ar-zh": ("arb_Arab", "zho_Hans"), "zh-ar": ("zho_Hans", "arb_Arab")}
ROUTES = ("direct", "pivot", "adapter")
COMMAS = (",", "，", "،", "、")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z.\-']+")


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")


def numbers(text: str) -> set[str]:
    """Digit strings in a text, with Arabic-Indic digits written as 0-9 and no thousands separator."""
    return {n.replace(",", "") for n in NUMBER.findall(text.translate(ARABIC_DIGITS))}


def cut_at_comma(text: str) -> bool:
    return text.rstrip().endswith(COMMAS)


def has_loop(text: str, min_repeats: int = 4) -> bool:
    """A word, or a 1-4 character chunk (for Chinese), repeated min_repeats times in a row."""
    words = text.split()
    for i in range(len(words) - min_repeats + 1):
        if len(set(words[i:i + min_repeats])) == 1:
            return True
    return bool(re.search(r"(.{1,4})\1{%d,}" % (min_repeats * 2 - 1), text.replace(" ", "")))


def latin_names(output: str, english: str, reference: str) -> list[str]:
    """Latin words in a Chinese output that come from the English but not from the reference."""
    return [w for w in LATIN_WORD.findall(output)
            if w in english and w not in reference and len(w) > 1]


def flags(output: str, reference: str, tgt: str, english: str = "", source: str = "") -> list[str]:
    found = []
    if cut_at_comma(output):
        found.append("cut_at_comma")
    if tgt == "zho_Hans" and english and latin_names(output, english, reference):
        found.append("latin_name")
    if has_loop(output):
        found.append("loop")
    if len(output) < 0.6 * len(reference):
        found.append("much_shorter")
    before = numbers(english) if english else numbers(source)
    if before - numbers(output):
        found.append("number_lost")
    return found


def broken_step(source: str, english: str, output: str, reference: str, out_flags: list[str]) -> str:
    """For a pivot failure: did the English already lose it (step 1) or only the target step (step 2)?"""
    step1 = cut_at_comma(english) or has_loop(english) or bool(numbers(source) - numbers(english))
    if step1:
        return "step 1"
    return "step 2" if out_flags else ""


def load_outputs(direction: str, route: str) -> dict[str, dict]:
    path = ROOT / "outputs" / f"{direction}_{route}.jsonl"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {str(json.loads(line)["id"]): json.loads(line) for line in f}


def main() -> None:
    from load_test import load_frozen

    rows = load_frozen()
    trace, summary = [], []
    for direction, (src, tgt) in DIRECTIONS.items():
        outs = {route: load_outputs(direction, route) for route in ROUTES}
        counts = {route: {} for route in ROUTES if outs[route]}
        for r in rows:
            i, source, reference = str(r["id"]), r[src], r[tgt]
            per_route = {}
            for route in counts:
                o = outs[route][i]
                english = o.get("english_pivot", "")
                per_route[route] = flags(o["output"], reference, tgt, english, source)
                for fl in per_route[route]:
                    counts[route][fl] = counts[route].get(fl, 0) + 1
            pf = per_route.get("pivot", [])
            if pf:
                p = outs["pivot"][i]
                trace.append({
                    "direction": direction, "id": i, "pivot_flags": " ".join(pf),
                    "broken_step": broken_step(source, p["english_pivot"], p["output"], reference, pf),
                    "direct_flags": " ".join(per_route.get("direct", [])),
                    "source": source, "english_pivot": p["english_pivot"], "pivot_output": p["output"],
                    "direct_output": outs["direct"][i]["output"], "reference": reference,
                })
        for route, c in counts.items():
            for fl in ("cut_at_comma", "latin_name", "number_lost", "loop", "much_shorter"):
                summary.append({"direction": direction, "route": route, "flag": fl,
                                "items": c.get(fl, 0), "of": len(rows)})

    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    for name, data in (("pivot_trace.csv", trace), ("pivot_trace_summary.csv", summary)):
        with open(out_dir / name, "w", newline="", encoding="utf-8-sig") as f:  # -sig: opens in Excel
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    for s in summary:
        print(f"{s['direction']} {s['route']:8} {s['flag']:13} {s['items']:4} / {s['of']}")
    print(f"Wrote results/pivot_trace.csv ({len(trace)} flagged pivot items) and results/pivot_trace_summary.csv")


if __name__ == "__main__":
    main()

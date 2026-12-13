"""Baseline LLM judge: compares the direct and pivot translations, three rounds, both directions.

Round 1: blind. The judge sees the source and two candidates (A and B). No reference.
Round 2: swapped. The same items with A and B exchanged. Every API call is a fresh, stateless
         request, so no earlier answer can leak into a later one.
Round 3: with reference. Round 1 order, plus the human reference translation.

Which system is A comes from the sealed mapping (judge/mapping_secret.json, made by
make_mapping.py). Results are appended to judge/judgments.jsonl. A line holds only IDs, system
names and the verdict, never FLORES+ text. The script can be stopped and restarted: finished
items are skipped.

Usage:
    py -3.12 judge/run_judge.py --dry-run          # print one prompt per round, no API calls
    py -3.12 judge/run_judge.py                    # run all rounds, both directions
    py -3.12 judge/run_judge.py --rounds 1 --directions ar-zh

Needs ANTHROPIC_API_KEY in .env.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "judge"))

from cf_check import load_env  # noqa: E402
from make_mapping import load_secret, round_order  # noqa: E402

PROMPT_VERSION = "v1"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 1500  # v1 used 20, then 400: the judge writes its reasoning before the verdict and was cut off
WORKERS = 6
JUDGMENTS = ROOT / "judge" / "judgments.jsonl"

LANG_NAME = {"arb_Arab": "Modern Standard Arabic", "zho_Hans": "Simplified Chinese"}
DIRECTIONS = {"ar-zh": ("arb_Arab", "zho_Hans"), "zh-ar": ("zho_Hans", "arb_Arab")}

SYSTEM_PROMPT = (
    "You are an expert bilingual translation evaluator for Modern Standard Arabic and "
    "Simplified Chinese. You compare two candidate translations of the same source sentence "
    "and decide which one is the better translation.\n\n"
    "Judge meaning first: who did what to whom, names, numbers, dates, negation, quantities, "
    "and anything added or missing. Then judge fluency and grammar in the target language. "
    "Ignore differences in punctuation style, spacing, and full-width versus ASCII punctuation. "
    "Do not prefer a candidate because of its position (A or B) or its length. "
    "If both are equally good or equally bad, answer TIE.\n\n"
    'Reply with only a JSON object and nothing else: {"winner": "A"} or {"winner": "B"} '
    'or {"winner": "TIE"}.'
)


def build_user_prompt(src_code: str, tgt_code: str, source: str, a: str, b: str,
                      reference: str | None = None) -> str:
    parts = [f"Source ({LANG_NAME[src_code]}):\n{source}\n"]
    if reference is not None:
        parts.append(
            f"Reference translation ({LANG_NAME[tgt_code]}, written by a human translator). "
            "Use it as evidence of the intended meaning. A candidate can still be correct if "
            f"it is worded differently:\n{reference}\n"
        )
    parts.append(f"Candidate A ({LANG_NAME[tgt_code]}):\n{a}\n")
    parts.append(f"Candidate B ({LANG_NAME[tgt_code]}):\n{b}\n")
    parts.append("Which candidate is the better translation? Reply with the JSON object only.")
    return "\n".join(parts)


def parse_winner(text: str) -> str:
    """Return 'A', 'B', 'TIE' or 'ERROR' from the judge's reply."""
    matches = re.findall(r'"winner"\s*:\s*"(A|B|TIE)"', text or "", flags=re.IGNORECASE)
    return matches[-1].upper() if matches else "ERROR"  # the last one is the final answer


def resolve_system(raw: str, a_system: str, b_system: str) -> str:
    """Turn the judge's A/B/TIE into a system name: direct, pivot, tie or error."""
    return {"A": a_system, "B": b_system, "TIE": "tie"}.get(raw, "error")


def load_outputs(direction: str, system: str) -> dict[str, str]:
    path = ROOT / "outputs" / f"{direction}_{system}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {str(r["id"]): r["output"] for r in rows}


def build_tasks(rounds: list[int], directions: list[str]) -> list[dict]:
    """One task per (direction, item, round). Needs the sealed mapping and the local FLORES+ text."""
    from load_test import load_frozen

    flores = {str(r["id"]): r for r in load_frozen()}
    mapping = load_secret()
    tasks = []
    for direction in directions:
        src_code, tgt_code = DIRECTIONS[direction]
        outputs = {s: load_outputs(direction, s) for s in ("direct", "pivot")}
        for entry in mapping[direction]:
            item = entry["id"]
            for round_no in rounds:
                a_system, b_system = round_order(entry, round_no)
                tasks.append({
                    "direction": direction, "id": item, "round": round_no,
                    "a": a_system, "b": b_system, "src_code": src_code, "tgt_code": tgt_code,
                    "prompt": build_user_prompt(
                        src_code, tgt_code, flores[item][src_code],
                        outputs[a_system][item], outputs[b_system][item],
                        reference=flores[item][tgt_code] if round_no == 3 else None,
                    ),
                })
    return tasks


def done_keys() -> set[tuple]:
    if not JUDGMENTS.exists():
        return set()
    keys = set()
    for line in JUDGMENTS.read_text(encoding="utf-8").splitlines():
        if line:
            r = json.loads(line)
            if r["winner"] != "error":
                keys.add((r["direction"], r["id"], r["round"]))
    return keys


def call_judge(client, prompt: str):
    """One stateless request. Returns (raw verdict, reply model id, in tokens, out tokens, stop reason)."""
    kwargs = dict(model=MODEL, max_tokens=MAX_TOKENS, system=SYSTEM_PROMPT,
                  messages=[{"role": "user", "content": prompt}])
    try:
        response = client.messages.create(temperature=0, **kwargs)
    except Exception as error:  # some models refuse a temperature setting
        if "temperature" not in str(error).lower():
            raise
        response = client.messages.create(**kwargs)
    text = "".join(block.text for block in response.content if getattr(block, "text", None))
    stop = getattr(response, "stop_reason", None)
    return (parse_winner(text), response.model, response.usage.input_tokens,
            response.usage.output_tokens, stop)


def run_task(client, task: dict) -> dict:
    record = {k: task[k] for k in ("direction", "id", "round", "a", "b")}
    record.update(prompt_version=PROMPT_VERSION, date=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        raw, model, tokens_in, tokens_out, stop = call_judge(client, task["prompt"])
        record.update(raw=raw, winner=resolve_system(raw, task["a"], task["b"]), model=model,
                      input_tokens=tokens_in, output_tokens=tokens_out)
        if raw == "ERROR":
            record["stop_reason"] = stop  # why there was no verdict (never the reply text)
    except Exception as error:
        record.update(raw="ERROR", winner="error", model=MODEL, error=type(error).__name__)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rounds", type=int, nargs="+", default=[1, 2, 3], choices=[1, 2, 3])
    parser.add_argument("--directions", nargs="+", default=list(DIRECTIONS), choices=list(DIRECTIONS))
    parser.add_argument("--dry-run", action="store_true", help="print one prompt per round, no API calls")
    args = parser.parse_args()

    tasks = build_tasks(args.rounds, args.directions)
    if args.dry_run:
        print(f"{len(tasks)} tasks. System prompt:\n{SYSTEM_PROMPT}\n")
        for round_no in args.rounds:
            sample = next(t for t in tasks if t["round"] == round_no)
            print(f"--- round {round_no}, {sample['direction']}, id {sample['id']} (A={sample['a']}) ---")
            print(sample["prompt"] + "\n")
        return

    env = load_env()
    if not env.get("ANTHROPIC_API_KEY"):
        sys.exit(".env has no ANTHROPIC_API_KEY line.")
    import anthropic

    client = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], max_retries=5)
    finished = done_keys()
    todo = [t for t in tasks if (t["direction"], t["id"], t["round"]) not in finished]
    print(f"{len(tasks)} tasks, {len(finished)} already done, {len(todo)} to run.")
    errors = tokens_in = tokens_out = 0
    with open(JUDGMENTS, "a", encoding="utf-8") as out, ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(run_task, client, t) for t in todo]
        for n, future in enumerate(as_completed(futures), 1):
            record = future.result()
            out.write(json.dumps(record, ensure_ascii=True) + "\n")
            out.flush()
            errors += record["winner"] == "error"
            tokens_in += record.get("input_tokens", 0)
            tokens_out += record.get("output_tokens", 0)
            if n % 25 == 0 or n == len(todo):
                print(f"  {n}/{len(todo)} done, {errors} errors, {tokens_in} in / {tokens_out} out tokens")
    print("Finished." if not errors else f"Finished with {errors} errors. Run the script again to retry them.")


if __name__ == "__main__":
    main()

"""Jev and the three-model council, all through one Cloudflare Workers AI account.

Items: by default the 50 reviewer items per direction (judge/reviewer_items.json), so the same
items have reviewer labels, Claude verdicts, Jev and council votes. Use --all for all 150 judged
items per direction. Every item is judged in two orders, like Claude rounds 1 and 2: the round 1
order, then A and B swapped. No reference text (blind).

Council (three different model families, as the professor required):
    llama    @cf/meta/llama-3.3-70b-instruct-fp8-fast
    gptoss   @cf/openai/gpt-oss-120b
    mistral  @cf/mistralai/mistral-small-3.1-24b-instruct
All three get the same system prompt and the same input, temperature 0. Jev (typesafe/jev-1.14.0,
pinned version) answers one Choice question with the options A, B, tie, review.

Tie rule for the council vote (fixed before any run): for each item and each order, the council
verdict is the option that at least 2 of the 3 models chose. If no option has 2 votes (a 1-1-1
split, or a model gave no verdict), the council verdict is "tie". The analysis reports how often
that happens. The vote itself is counted in the analysis step, not in this script.

The free quota is 10,000 Neurons per day, shared by all models, reset at 00:00 UTC. The script
logs the estimated Neurons of every call, stops cleanly when Cloudflare refuses for quota, and
resumes next time. Results go to judge/council_judgments.jsonl (IDs and verdicts, no text).

Usage:
    py -3.12 judge/run_council.py --limit 3 --models llama     # small test, check the Neurons
    py -3.12 judge/run_council.py --status                     # what is done, Neurons used today
    py -3.12 judge/run_council.py                              # everything left
    py -3.12 judge/run_council.py --models jev                 # only Jev

Needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "judge"))

from cf_check import load_env  # noqa: E402
from make_mapping import load_secret, round_order  # noqa: E402
from run_judge import (  # noqa: E402
    DIRECTIONS, LANG_NAME, SYSTEM_PROMPT, build_user_prompt, load_outputs, parse_winner, resolve_system,
)

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai"
OUT_FILE = ROOT / "judge" / "council_judgments.jsonl"
ITEMS_FILE = ROOT / "judge" / "reviewer_items.json"
WORKERS = 3
JEV_MODEL = "typesafe/jev-1.14.0"

# name -> (model id, Neurons per million input tokens, Neurons per million output tokens)
COUNCIL = {
    "llama": ("@cf/meta/llama-3.3-70b-instruct-fp8-fast", 26668, 204805),
    "gptoss": ("@cf/openai/gpt-oss-120b", 31818, 68182),
    "mistral": ("@cf/mistralai/mistral-small-3.1-24b-instruct", 31876, 50488),
}
ALL_MODELS = list(COUNCIL) + ["jev"]

JEV_INSTRUCTIONS = (
    "Two candidate translations of the same source sentence are given. Decide which is the better "
    "translation. Judge meaning first (who did what to whom, names, numbers, negation, anything "
    "added or missing), then fluency and grammar. Ignore punctuation style and spacing. Do not "
    "prefer a candidate for its position or length."
)
JEV_CRITERIA = {
    "A": "Candidate A is the better translation.",
    "B": "Candidate B is the better translation.",
    "tie": "Both candidates are equally good or equally bad.",
    "review": "It is unclear which is better and a human should check.",
}


class QuotaStop(Exception):
    """Cloudflare refused because the daily free quota is used up (or the rate limit was hit)."""


def estimate_neurons(model: str, tokens_in: int, tokens_out: int) -> float:
    _, rate_in, rate_out = COUNCIL[model]
    return tokens_in * rate_in / 1e6 + tokens_out * rate_out / 1e6


def post(url: str, token: str, body: dict, retries: int = 2) -> dict:
    data = json.dumps(body).encode("utf-8")
    for attempt in range(retries + 1):
        request = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", errors="replace")
            lowered = text.lower()
            if error.code == 429 or "neuron" in lowered or "daily" in lowered or "allocation" in lowered:
                raise QuotaStop(f"HTTP {error.code}: {text[:120]}")
            if error.code >= 500 and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {error.code}: {text[:120]}")
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"network: {error}")
    raise RuntimeError("unreachable")


def extract_text(data: dict) -> str:
    """Pull the reply text out of the different shapes Workers AI returns."""
    result = data.get("result", data) if isinstance(data, dict) else {}
    if isinstance(result.get("response"), str):
        return result["response"]
    for choice in result.get("choices") or []:
        content = (choice.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
    parts = []
    for item in result.get("output") or []:
        if item.get("type") == "message":
            for block in item.get("content") or []:
                if isinstance(block.get("text"), str):
                    parts.append(block["text"])
    return "".join(parts)


def extract_usage(data: dict) -> tuple[int, int]:
    result = data.get("result", data) if isinstance(data, dict) else {}
    usage = result.get("usage") or data.get("usage") or {}
    return (int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0),
            int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0))


def ask_council(account: str, token: str, model: str, prompt: str) -> dict:
    model_id = COUNCIL[model][0]
    if model == "gptoss":  # reasoning model: Responses API, low reasoning effort to save Neurons
        data = post(f"{API.format(account=account)}/v1/responses", token, {
            "model": model_id, "instructions": SYSTEM_PROMPT, "input": prompt,
            "reasoning": {"effort": "low"}, "max_output_tokens": 1500,
        })
    else:
        data = post(f"{API.format(account=account)}/run/{model_id}", token, {
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "max_tokens": 400, "temperature": 0,
        })
    tokens_in, tokens_out = extract_usage(data)
    return {"raw": parse_winner(extract_text(data)), "model_id": model_id,
            "input_tokens": tokens_in, "output_tokens": tokens_out,
            "neurons_est": round(estimate_neurons(model, tokens_in, tokens_out), 2)}


def jev_state(task: dict) -> str:
    src, tgt = LANG_NAME[task["src_code"]], LANG_NAME[task["tgt_code"]]
    return (f"Source ({src}):\n{task['source']}\n\nCandidate A ({tgt}):\n{task['cand_a']}\n\n"
            f"Candidate B ({tgt}):\n{task['cand_b']}")


def ask_jev(account: str, token: str, task: dict) -> dict:
    data = post(f"{API.format(account=account)}/run", token, {
        "model": JEV_MODEL,
        "input": {"state": jev_state(task), "questions": {
            "better": {"type": "choice", "instructions": JEV_INSTRUCTIONS, "criteria": JEV_CRITERIA}}},
    })
    result = data.get("result", data)
    answer = result["answers"]["better"]
    probabilities = answer.get("probabilities", {})
    choice = answer.get("choice")
    raw = {"A": "A", "B": "B", "tie": "TIE"}.get(choice, "REVIEW")
    usage = result.get("usage") or {}
    return {"raw": raw, "model_id": result.get("model", JEV_MODEL), "confidence": answer.get("confidence"),
            "probabilities": probabilities, "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0)}


def reviewer_ids() -> dict[str, list[str]]:
    return json.loads(ITEMS_FILE.read_text(encoding="utf-8"))


def build_tasks(models: list[str], use_all: bool, limit: int | None) -> list[dict]:
    from load_test import load_frozen

    flores = {str(r["id"]): r for r in load_frozen()}
    mapping = load_secret()
    wanted = None if use_all else reviewer_ids()
    tasks = []
    for direction, (src_code, tgt_code) in DIRECTIONS.items():
        outputs = {s: load_outputs(direction, s) for s in ("direct", "pivot")}
        entries = [e for e in mapping[direction] if wanted is None or e["id"] in set(wanted[direction])]
        for entry in entries[:limit] if limit else entries:
            item = entry["id"]
            for order in (1, 2):
                a_sys, b_sys = round_order(entry, order)
                source, cand_a, cand_b = flores[item][src_code], outputs[a_sys][item], outputs[b_sys][item]
                for model in models:
                    tasks.append({
                        "direction": direction, "id": item, "order": order, "model": model,
                        "a": a_sys, "b": b_sys, "src_code": src_code, "tgt_code": tgt_code,
                        "source": source, "cand_a": cand_a, "cand_b": cand_b,
                        "prompt": build_user_prompt(src_code, tgt_code, source, cand_a, cand_b),
                    })
    return tasks


def run_task(account: str, token: str, task: dict, stop: threading.Event) -> dict | None:
    if stop.is_set():
        return None
    record = {k: task[k] for k in ("direction", "id", "order", "model", "a", "b")}
    record["date"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        reply = (ask_jev(account, token, task) if task["model"] == "jev"
                 else ask_council(account, token, task["model"], task["prompt"]))
    except QuotaStop as error:
        stop.set()
        print(f"\nQuota or rate limit reached: {error}")
        return None
    except Exception as error:
        record.update(raw="ERROR", winner="error", error=str(error)[:100])
        return record
    record.update(reply)
    record["winner"] = resolve_system(reply["raw"], task["a"], task["b"]) if reply["raw"] != "REVIEW" else "review"
    return record


def done_keys() -> set[tuple]:
    if not OUT_FILE.exists():
        return set()
    keys = set()
    for line in OUT_FILE.read_text(encoding="utf-8").splitlines():
        if line:
            r = json.loads(line)
            if r["winner"] != "error":
                keys.add((r["direction"], r["id"], r["order"], r["model"]))
    return keys


def show_status() -> None:
    if not OUT_FILE.exists():
        print("Nothing run yet.")
        return
    rows = [json.loads(x) for x in OUT_FILE.read_text(encoding="utf-8").splitlines() if x]
    today = datetime.now(timezone.utc).date().isoformat()
    used = sum(r.get("neurons_est", 0) for r in rows if r["date"].startswith(today))
    print(f"Estimated Neurons used today (UTC {today}): {used:.0f} of 10000")
    last = {}
    for r in rows:
        last[(r["direction"], r["id"], r["order"], r["model"])] = r
    for model in ALL_MODELS:
        counts = Counter(r["winner"] for r in last.values() if r["model"] == model)
        if counts:
            print(f"{model:8} {dict(counts)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="+", default=ALL_MODELS, choices=ALL_MODELS)
    parser.add_argument("--all", action="store_true", help="all 150 judged items per direction")
    parser.add_argument("--limit", type=int, help="only the first N items per direction (test)")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    if args.status:
        return show_status()

    env = load_env()
    account, token = env.get("CLOUDFLARE_ACCOUNT_ID"), env.get("CLOUDFLARE_API_TOKEN")
    if not account or not token:
        sys.exit(".env needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.")
    finished = done_keys()
    todo = [t for t in build_tasks(args.models, args.all, args.limit)
            if (t["direction"], t["id"], t["order"], t["model"]) not in finished]
    print(f"{len(todo)} calls to run ({len(finished)} already done).")
    stop, errors, neurons = threading.Event(), 0, 0.0
    with open(OUT_FILE, "a", encoding="utf-8") as out, ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(run_task, account, token, t, stop) for t in todo]
        for n, future in enumerate(as_completed(futures), 1):
            record = future.result()
            if record is None:
                continue
            out.write(json.dumps(record, ensure_ascii=True) + "\n")
            out.flush()
            errors += record["winner"] == "error"
            neurons += record.get("neurons_est", 0)
            if record["winner"] == "error" and errors <= 3:
                print("  error:", record.get("error"))
            if n % 20 == 0:
                print(f"  {n}/{len(todo)} done, {errors} errors, about {neurons:.0f} Neurons so far")
    print(f"Finished this run: about {neurons:.0f} Neurons, {errors} errors.")
    if stop.is_set():
        print("Stopped early because of the quota. Run the same command again after 00:00 UTC.")


if __name__ == "__main__":
    main()

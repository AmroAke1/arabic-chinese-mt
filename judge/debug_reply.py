"""Show what the judge actually says for ONE call that failed earlier. Local console only.

Takes the first failed (error) line in judge/judgments.jsonl, rebuilds its prompt, asks the judge
with a roomy token limit, and prints the reply, the stop reason and the parsed verdict.
Nothing is written to any file.

Usage:
    py -3.12 judge/debug_reply.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "judge"))

import run_judge  # noqa: E402
from cf_check import load_env  # noqa: E402


def main() -> None:
    lines = [json.loads(x) for x in run_judge.JUDGMENTS.read_text(encoding="utf-8").splitlines() if x]
    failed = next((r for r in lines if r["winner"] == "error"), None)
    if failed is None:
        sys.exit("No failed lines in judgments.jsonl.")
    key = (failed["direction"], failed["id"], failed["round"])
    task = next(t for t in run_judge.build_tasks([failed["round"]], [failed["direction"]])
                if (t["direction"], t["id"], t["round"]) == key)
    import anthropic

    client = anthropic.Anthropic(api_key=load_env()["ANTHROPIC_API_KEY"], max_retries=3)
    response = client.messages.create(
        model=run_judge.MODEL, max_tokens=400, system=run_judge.SYSTEM_PROMPT,
        messages=[{"role": "user", "content": task["prompt"]}],
    )
    text = "".join(b.text for b in response.content if getattr(b, "text", None))
    print("item:", key, "| earlier output tokens:", failed.get("output_tokens"))
    print("stop_reason:", response.stop_reason, "| output tokens now:", response.usage.output_tokens)
    print("parsed verdict:", run_judge.parse_winner(text))
    print("--- reply ---")
    print(text)


if __name__ == "__main__":
    main()

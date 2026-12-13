"""Check that the Cloudflare Workers AI token in .env works. Sends one harmless English sentence.

Usage:
    py -3.12 judge/cf_check.py                                  # default council model
    py -3.12 judge/cf_check.py @cf/meta/llama-3.3-70b-instruct-fp8-fast

Reads CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN from the .env file in the project root.
It never prints the token. It sends no FLORES+ text.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


def load_env(path: Path = ROOT / ".env") -> dict[str, str]:
    """Read KEY=VALUE lines. Ignores blanks and # comments. Strips spaces and quotes."""
    if not path.exists():
        sys.exit(f"{path} not found. Create it in the project folder.")
    env = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip("'\"")
    return env


def run_model(account_id: str, token: str, model: str, prompt: str) -> dict:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    body = json.dumps(
        {"messages": [{"role": "user", "content": prompt}], "max_tokens": 20, "temperature": 0}
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    env = load_env()
    missing = [k for k in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN") if not env.get(k)]
    if missing:
        sys.exit(f".env is missing: {', '.join(missing)}")
    print(f"Account ID length: {len(env['CLOUDFLARE_ACCOUNT_ID'])} (should be 32)")
    print(f"Token length: {len(env['CLOUDFLARE_API_TOKEN'])}")
    print(f"Model: {model}")
    try:
        data = run_model(
            env["CLOUDFLARE_ACCOUNT_ID"], env["CLOUDFLARE_API_TOKEN"], model, "Reply with exactly: OK"
        )
    except urllib.error.HTTPError as error:
        print(f"FAILED: HTTP {error.code}")
        print(error.read().decode("utf-8", errors="replace")[:600])
        sys.exit(1)
    except urllib.error.URLError as error:
        sys.exit(f"FAILED: could not reach Cloudflare ({error.reason})")
    result = data.get("result", {})
    text = result.get("response")
    if text is None and result.get("choices"):
        text = result["choices"][0].get("message", {}).get("content")
    print("success:", data.get("success"))
    print("reply:", text)
    print("usage:", result.get("usage"))
    if data.get("errors"):
        print("errors:", data["errors"])


if __name__ == "__main__":
    main()

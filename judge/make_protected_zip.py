"""Put the FLORES+ items used by the judge into a password protected zip (professor's request).

The zip holds one CSV with the id, the Arabic sentence and the Chinese sentence of every devtest
item that was judged (the union of the 150 items per direction). The password is typed when the
script runs. It is never stored, never printed and never written to any file: send it to the
professor privately (not in the repo and not in the group chat).

Usage:  py -3.12 judge/make_protected_zip.py
Needs:  py -3.12 -m pip install pyzipper
Output: judge/flores_items_used.zip  (safe to commit, it is AES encrypted)
"""

from __future__ import annotations

import csv
import getpass
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "judge"))

OUT_FILE = ROOT / "judge" / "flores_items_used.zip"
MIN_LENGTH = 12


def judged_ids(mapping: dict) -> dict[str, list[str]]:
    """item id -> the directions in which it was judged."""
    used: dict[str, list[str]] = {}
    for direction, entries in mapping.items():
        for entry in entries:
            used.setdefault(str(entry["id"]), []).append(direction)
    return used


def build_csv(rows: list[dict], used: dict[str, list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "judged_in", "arb_Arab", "zho_Hans"])
    for item in sorted(used, key=int):
        row = next(r for r in rows if str(r["id"]) == item)
        writer.writerow([item, " ".join(sorted(used[item])), row["arb_Arab"], row["zho_Hans"]])
    return buffer.getvalue()


def main() -> None:
    import pyzipper
    from load_test import load_frozen
    from make_mapping import load_secret

    used = judged_ids(load_secret())
    text = build_csv(list(load_frozen()), used)
    password = getpass.getpass(f"Choose a password (at least {MIN_LENGTH} characters, not shown): ")
    if len(password) < MIN_LENGTH or password != getpass.getpass("Type it again: "):
        sys.exit("Password too short or the two entries differ. Nothing was written.")
    with pyzipper.AESZipFile(OUT_FILE, "w", compression=pyzipper.ZIP_DEFLATED,
                             encryption=pyzipper.WZ_AES) as archive:
        archive.setpassword(password.encode("utf-8"))
        archive.writestr("flores_items_used.csv", text.encode("utf-8"))
    print(f"Wrote {OUT_FILE.relative_to(ROOT)} with {len(used)} items.")
    print("Send the password to the professor privately. Do not put it in the repo or the group chat.")


if __name__ == "__main__":
    main()

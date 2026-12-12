"""Seeded A/B assignment for the judge: 150 FLORES+ devtest items per direction.

The judge compares two systems, direct and pivot, without knowing which is which. For each item
this script decides which system is shown as "A" in round 1. Round 2 swaps the order (the other
system is "A"). Round 3 (with reference) uses the round 1 order.

The mapping is sealed: the full mapping is written to judge/mapping_secret.json, which is
git-ignored. Only its SHA-256 hash is committed (judge/mapping.sha256). After all rounds are done,
the mapping is revealed and anyone can check that it still matches the committed hash.

Usage:
    python judge/make_mapping.py create   # run once; writes the secret mapping and the hash
    python judge/make_mapping.py verify   # check the secret mapping against the committed hash

The mapping holds only item IDs and system names, never FLORES+ text.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

SEED = 42  # the project seed, used everywhere
N_ITEMS = 150
DIRECTIONS = ("ar-zh", "zh-ar")
SYSTEMS = ("direct", "pivot")

ROOT = Path(__file__).resolve().parent.parent
IDS_FILE = ROOT / "data" / "test" / "frozen_ids.txt"
SECRET_FILE = ROOT / "judge" / "mapping_secret.json"
HASH_FILE = ROOT / "judge" / "mapping.sha256"


def load_ids(path: Path = IDS_FILE) -> list[str]:
    return path.read_text(encoding="utf-8").split()


def build_mapping(ids: list[str], seed: int = SEED, n: int = N_ITEMS) -> dict:
    """Return {direction: [{"id": ..., "round1_a": system}, ...]}, items sorted by numeric ID.

    Each direction has its own random stream, so adding a direction never changes the other.
    Round 1 shows `round1_a` as A and the other system as B. Round 2 swaps them.
    """
    if n > len(ids):
        raise ValueError(f"Cannot pick {n} items from {len(ids)}")
    mapping = {}
    for direction in DIRECTIONS:
        rng = random.Random(f"{seed}:{direction}")
        chosen = sorted(rng.sample(ids, n), key=int)
        mapping[direction] = [{"id": i, "round1_a": rng.choice(SYSTEMS)} for i in chosen]
    return mapping


def canonical_json(mapping: dict) -> str:
    """One exact text form, so the same mapping always gives the same hash."""
    return json.dumps(mapping, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def mapping_hash(mapping: dict) -> str:
    return hashlib.sha256(canonical_json(mapping).encode("utf-8")).hexdigest()


def round_order(entry: dict, round_no: int) -> tuple[str, str]:
    """Return (system shown as A, system shown as B) for round 1, 2 or 3."""
    if round_no not in (1, 2, 3):
        raise ValueError("round_no must be 1, 2 or 3")
    first = entry["round1_a"]
    second = SYSTEMS[1] if first == SYSTEMS[0] else SYSTEMS[0]
    return (second, first) if round_no == 2 else (first, second)


def create() -> None:
    if HASH_FILE.exists() or SECRET_FILE.exists():
        sys.exit(f"{HASH_FILE.name} or {SECRET_FILE.name} already exists. The mapping is sealed; do not re-create it.")
    mapping = build_mapping(load_ids())
    SECRET_FILE.write_text(canonical_json(mapping) + "\n", encoding="utf-8")
    digest = mapping_hash(mapping)
    HASH_FILE.write_text(digest + "\n", encoding="utf-8")
    print(f"Wrote {SECRET_FILE.relative_to(ROOT)} (do NOT commit it) and {HASH_FILE.relative_to(ROOT)}.")
    print(f"SHA-256: {digest}")
    print(f"Commit only {HASH_FILE.relative_to(ROOT)} until all three rounds are done.")


def load_secret() -> dict:
    return json.loads(SECRET_FILE.read_text(encoding="utf-8"))


def verify() -> None:
    if not HASH_FILE.exists():
        sys.exit(f"{HASH_FILE} is missing. Run `create` first.")
    mapping = load_secret()
    got = mapping_hash(mapping)
    want = HASH_FILE.read_text(encoding="utf-8").strip()
    if got != want:
        sys.exit(f"MISMATCH: mapping hash {got} does not match committed hash {want}")
    print("OK: the mapping matches the committed hash.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["create", "verify"])
    args = parser.parse_args()
    create() if args.command == "create" else verify()


if __name__ == "__main__":
    main()

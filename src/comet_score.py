"""Score every system output with COMET (Unbabel/wmt22-comet-da).

Runs in the separate COMET environment (requirements-comet.txt), because COMET
needs older transformers and numpy than the rest of the project. It reads the
same outputs/<src>-<tgt>_<system>.jsonl files as src/metrics.py and writes
results/comet.csv. COMET uses the source sentence as well as the reference.

A GPU is much faster; on CPU expect several minutes per output file.

Usage:
    .venv-comet\\Scripts\\python src/comet_score.py            (Windows)
    .venv-comet/bin/python src/comet_score.py                  (macOS / Linux)
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from load_test import load_frozen  # noqa: E402
from metrics import FILE_RE, REF_FIELD, RESULTS, align, find_outputs, read_outputs  # noqa: E402

MODEL = "Unbabel/wmt22-comet-da"
SEED = 42


def main() -> None:
    from comet import download_model, load_from_checkpoint
    import pytorch_lightning as pl

    pl.seed_everything(SEED)
    files = find_outputs()
    if not files:
        sys.exit("No output files in outputs/ yet.")
    rows = load_frozen()
    text = {lang: {str(r["id"]): r[field] for r in rows} for lang, field in REF_FIELD.items()}
    model = load_from_checkpoint(download_model(MODEL))

    results = []
    for (direction, system), path in files.items():
        src_lang, tgt_lang = direction.split("-")
        ids, hyps, refs = align(read_outputs(path), text[tgt_lang])
        data = [{"src": text[src_lang][i], "mt": h, "ref": r} for i, h, r in zip(ids, hyps, refs)]
        out = model.predict(data, batch_size=16, gpus=1 if _has_gpu() else 0, progress_bar=True)
        results.append({"direction": direction, "system": system, "n_items": len(ids),
                        "comet": round(float(out.system_score), 4), "model": MODEL})
        print(f"{direction} {system:8s} COMET {out.system_score:.4f}")

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "comet.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    print("Wrote results/comet.csv")


def _has_gpu() -> bool:
    import torch
    return torch.cuda.is_available()


if __name__ == "__main__":
    main()

"""Train a LoRA adapter on frozen NLLB-200-distilled-600M for Arabic <-> Chinese, both directions.

The base model stays frozen; only small low-rank matrices added to the attention projections are
trained. Every training pair is used twice, once per direction, with NLLB's own language tags:
the source tag (arb_Arab or zho_Hans) starts the input and the target tag starts the output, so one
adapter serves ar->zh and zh->ar (a tagged many-to-many model, as in the course bonus).

Data: data/clean/train.tsv.gz (train) and data/clean/dev.tsv.gz (early stopping on dev loss).
The FLORES+ test set is never read here.

Writes:
    adapter/adapter_model.safetensors, adapter/adapter_config.json   the adapter (a few MB)
    adapter/train_log.json                                           settings, best step, losses
Checkpoints go to adapter_runs/ (git-ignored).

Usage:
    python src/train_adapter.py                  # full run (GPU)
    python src/train_adapter.py --limit 200 --max-steps 20 --out-dir adapter_smoke   # smoke test
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from translate import MODEL, SEED, set_seed  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TAGS = {"ar": "arb_Arab", "zh": "zho_Hans"}


def read_pairs(path: Path, limit: int = 0) -> list[dict]:
    """Read a cleaned TSV (columns: source, line_no, ar, zh)."""
    csv.field_size_limit(10**7)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    return rows[:limit] if limit else rows


def both_directions(pairs: list[dict]) -> list[dict]:
    """Every pair becomes two examples: ar->zh and zh->ar."""
    out = []
    for p in pairs:
        out.append({"src": "ar", "tgt": "zh", "src_text": p["ar"], "tgt_text": p["zh"]})
        out.append({"src": "zh", "tgt": "ar", "src_text": p["zh"], "tgt_text": p["ar"]})
    return out


def encode(examples: list[dict], tok, max_len: int) -> list[dict]:
    """Tokenize with the right language tags for each example's direction."""
    encoded = []
    for ex in examples:
        tok.src_lang, tok.tgt_lang = TAGS[ex["src"]], TAGS[ex["tgt"]]
        enc = tok(ex["src_text"], text_target=ex["tgt_text"], max_length=max_len, truncation=True)
        encoded.append({"input_ids": enc["input_ids"], "attention_mask": enc["attention_mask"],
                        "labels": enc["labels"]})
    return encoded


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--epochs", type=float, default=1, help="1 epoch = every pair once in each direction")
    p.add_argument("--max-steps", type=int, default=-1)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--grad-accum", type=int, default=2)
    p.add_argument("--max-len", type=int, default=128, help="tokens per side; longer pairs are cut")
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--alpha", type=int, default=32)
    p.add_argument("--dropout", type=float, default=0.05)
    p.add_argument("--eval-steps", type=int, default=500)
    p.add_argument("--patience", type=int, default=3, help="evaluations without dev improvement")
    p.add_argument("--limit", type=int, default=0, help="first N pairs only (smoke test)")
    p.add_argument("--out-dir", default=str(ROOT / "adapter"))
    args = p.parse_args()

    import torch
    from datasets import Dataset
    from huggingface_hub import HfApi
    from peft import LoraConfig, get_peft_model
    from transformers import (AutoModelForSeq2SeqLM, AutoTokenizer, DataCollatorForSeq2Seq,
                              EarlyStoppingCallback, Seq2SeqTrainer, Seq2SeqTrainingArguments)

    set_seed(SEED)
    revision = HfApi().model_info(MODEL).sha
    tok = AutoTokenizer.from_pretrained(MODEL, revision=revision)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL, revision=revision)
    lora = LoraConfig(r=args.rank, lora_alpha=args.alpha, lora_dropout=args.dropout,
                      target_modules=["q_proj", "k_proj", "v_proj", "out_proj"],
                      task_type="SEQ_2_SEQ_LM")
    model = get_peft_model(model, lora)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    print(f"Trainable parameters: {trainable:,} of {total:,} ({100 * trainable / total:.2f}%)")

    train_pairs = read_pairs(ROOT / "data/clean/train.tsv.gz", args.limit)
    dev_pairs = read_pairs(ROOT / "data/clean/dev.tsv.gz", args.limit and max(args.limit // 10, 20))
    train = Dataset.from_list(encode(both_directions(train_pairs), tok, args.max_len)).shuffle(seed=SEED)
    dev = Dataset.from_list(encode(both_directions(dev_pairs), tok, args.max_len))
    print(f"Train examples: {len(train):,} ({len(train_pairs):,} pairs x 2 directions); dev: {len(dev):,}")

    run_dir = ROOT / "adapter_runs"
    targs = Seq2SeqTrainingArguments(
        output_dir=str(run_dir), num_train_epochs=args.epochs, max_steps=args.max_steps,
        learning_rate=args.lr, warmup_steps=200, lr_scheduler_type="linear",
        per_device_train_batch_size=args.batch_size, per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum, fp16=torch.cuda.is_available(),
        eval_strategy="steps", eval_steps=args.eval_steps, save_strategy="steps",
        save_steps=args.eval_steps, save_total_limit=2, load_best_model_at_end=True,
        metric_for_best_model="eval_loss", greater_is_better=False, logging_steps=50,
        seed=SEED, data_seed=SEED, report_to="none")
    trainer = Seq2SeqTrainer(
        model=model, args=targs, train_dataset=train, eval_dataset=dev, processing_class=tok,
        data_collator=DataCollatorForSeq2Seq(tok, model=model, label_pad_token_id=-100),
        callbacks=[EarlyStoppingCallback(early_stopping_patience=args.patience)])
    trainer.train()

    out = Path(args.out_dir)
    model.save_pretrained(out)  # only the adapter weights and config
    evals = [h for h in trainer.state.log_history if "eval_loss" in h]
    log = {
        "base_model": MODEL, "base_revision": revision, "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "hardware": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        "settings": vars(args) | {"target_modules": ["q_proj", "k_proj", "v_proj", "out_proj"], "seed": SEED},
        "trainable_parameters": trainable, "train_examples": len(train), "dev_examples": len(dev),
        "best_checkpoint": trainer.state.best_model_checkpoint, "best_dev_loss": trainer.state.best_metric,
        "steps_run": trainer.state.global_step,
        "dev_loss_by_step": [{"step": h["step"], "eval_loss": round(h["eval_loss"], 4)} for h in evals],
    }
    (out / "train_log.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    size = sum(f.stat().st_size for f in out.glob("*")) / 1e6
    print(f"Saved adapter to {out} ({size:.1f} MB); best dev loss {trainer.state.best_metric:.4f}")


if __name__ == "__main__":
    main()

"""Shared NLLB translation code for every route: direct, pivot through English, and adapter.

One checkpoint, facebook/nllb-200-distilled-600M, runs all routes, so the route is the only thing
that changes. Decoding is the same everywhere: beam search with 4 beams, no sampling, the target
language forced as the first generated token (forced_bos_token_id), seed 42.

Main functions:
    translate_batch(texts, src, tgt)    one decoder call per sentence, batched on the GPU
    pivot_batch(texts, src, tgt)        src -> eng_Latn -> tgt; returns the English too
    translate(text, src, tgt, route)    one sentence, any route (used by the bonus scripts)

Language codes are NLLB codes: arb_Arab, zho_Hans, eng_Latn. FLORES+ calls Mandarin cmn_Hans;
src/load_test.py already maps it to zho_Hans.
"""

from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

MODEL = "facebook/nllb-200-distilled-600M"
PIVOT = "eng_Latn"
LANGS = {"arb_Arab", "zho_Hans", "eng_Latn"}
SEED = 42
NUM_BEAMS = 4
MAX_NEW_TOKENS = 256  # long enough for every FLORES+ sentence; outputs that hit it are reported
BATCH_SIZE = 16
ADAPTER_DIR = Path(__file__).resolve().parent.parent / "adapter"  # written by src/train_adapter.py

SETTINGS = {
    "model": MODEL,
    "num_beams": NUM_BEAMS,
    "do_sample": False,
    "max_new_tokens": MAX_NEW_TOKENS,
    "seed": SEED,
    "forced_bos_token": True,
}


def set_seed(seed: int = SEED) -> None:
    """Seed Python, NumPy and PyTorch. Beam search is deterministic, but we record it anyway."""
    import numpy as np
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def check_code(code: str) -> None:
    if code not in LANGS:
        raise ValueError(f"Unknown language code {code!r}; use one of {sorted(LANGS)}")


@lru_cache(maxsize=2)
def load(adapter: bool = False):
    """Load tokenizer and model once (with the LoRA adapter on top if adapter=True).

    Returns (tokenizer, model, revision, device). The revision is the exact Hub commit hash.
    """
    import torch
    from huggingface_hub import HfApi
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    set_seed()
    revision = HfApi().model_info(MODEL).sha
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL, revision=revision)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL, revision=revision)
    if adapter:
        from peft import PeftModel

        if not ADAPTER_DIR.exists():
            raise FileNotFoundError(f"No adapter in {ADAPTER_DIR}; train it with src/train_adapter.py")
        model = PeftModel.from_pretrained(model, ADAPTER_DIR)
    model.to(device).eval()
    return tok, model, revision, device


def translate_batch(texts: list[str], src: str, tgt: str, adapter: bool = False,
                    batch_size: int = BATCH_SIZE) -> tuple[list[str], int]:
    """Translate a list of sentences from src to tgt in one decoder pass each.

    Returns (outputs in input order, number of outputs that reached MAX_NEW_TOKENS).
    Sentences are batched by length for speed; the order is restored before returning.
    """
    import torch

    check_code(src)
    check_code(tgt)
    tok, model, _, device = load(adapter)
    tok.src_lang = src
    target_id = tok.convert_tokens_to_ids(tgt)
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    outputs: list[str] = [""] * len(texts)
    hit_limit = 0
    for start in range(0, len(order), batch_size):
        idx = order[start:start + batch_size]
        batch = tok([texts[i] for i in idx], return_tensors="pt", padding=True).to(device)
        with torch.no_grad():
            ids = model.generate(**batch, forced_bos_token_id=target_id, num_beams=NUM_BEAMS,
                                 do_sample=False, max_new_tokens=MAX_NEW_TOKENS)
        # generated length without the decoder start token; equal to the cap means it may be cut off
        lengths = (ids != tok.pad_token_id).sum(dim=1) - 1
        hit_limit += int((lengths >= MAX_NEW_TOKENS).sum())
        for i, text in zip(idx, tok.batch_decode(ids, skip_special_tokens=True)):
            outputs[i] = text.strip()
    return outputs, hit_limit


def pivot_batch(texts: list[str], src: str, tgt: str,
                batch_size: int = BATCH_SIZE) -> tuple[list[str], list[str], int]:
    """src -> English -> tgt with the same checkpoint and settings.

    Returns (English strings, final outputs, outputs that hit the length cap in either step).
    The English is kept so we can see which step made an error.
    """
    english, hit1 = translate_batch(texts, src, PIVOT, batch_size=batch_size)
    final, hit2 = translate_batch(english, PIVOT, tgt, batch_size=batch_size)
    return english, final, hit1 + hit2


def translate(text: str, src: str, tgt: str, route: str = "direct") -> str:
    """Translate one sentence. route is "direct", "pivot" or "adapter"."""
    if route == "direct":
        return translate_batch([text], src, tgt)[0][0]
    if route == "pivot":
        return pivot_batch([text], src, tgt)[1][0]
    if route == "adapter":
        return translate_batch([text], src, tgt, adapter=True)[0][0]
    raise ValueError(f"Unknown route {route!r}; use direct, pivot or adapter")


if __name__ == "__main__":
    # Quick check from the lecture: python src/translate.py
    print(translate("القطار متأخر.", "arb_Arab", "zho_Hans"))
    print(translate("القطار متأخر.", "arb_Arab", "zho_Hans", route="pivot"))

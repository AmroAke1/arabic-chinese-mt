"""Thin wrapper around Rafik's translate() so every bonus script calls it the same way.

Configure with environment variables (or edit the defaults below once you've looked at Rafik's code):

  TRANSLATE_FN   module path + function, e.g. "src.translate:translate"   (default below)
  ROUTES         comma-separated route names passed through, e.g. "direct,pivot"
  LANG_AR / LANG_ZH   language codes his function expects (default "arb_Arab" / "zho_Hans")

The adapter inspects translate()'s signature and maps our (text, src, tgt, route) onto
whatever parameter names it actually uses. If it can't, it raises with the signature so you
only have to edit `_call()` below.

Every call is cached in outputs/bonus/translations.jsonl so re-running scoring never re-translates.
"""
import hashlib
import importlib
import inspect
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

TRANSLATE_FN = os.environ.get("TRANSLATE_FN", "src.translate:translate")
ROUTES = [r.strip() for r in os.environ.get("ROUTES", "direct,pivot").split(",") if r.strip()]
# NLLB-200 codes, as in the repo README
LANG = {"ar": os.environ.get("LANG_AR", "arb_Arab"), "zh": os.environ.get("LANG_ZH", "zho_Hans"),
        "fa": os.environ.get("LANG_FA", "pes_Arab"), "ko": os.environ.get("LANG_KO", "kor_Hang")}

CACHE = REPO_ROOT / "outputs" / "bonus" / "translations.jsonl"   # every bonus model output
_cache = None
_fn = None

SRC_NAMES = ("src", "src_lang", "source", "source_lang", "from_lang", "sl")
TGT_NAMES = ("tgt", "tgt_lang", "target", "target_lang", "to_lang", "tl")
ROUTE_NAMES = ("route", "mode", "strategy", "via", "path", "method")
TEXT_NAMES = ("text", "src_text", "sentence", "source_text", "x", "inp", "input")


def _load():
    global _fn
    if _fn is None:
        if TRANSLATE_FN == "mock":
            _fn = _mock
        else:
            mod, name = TRANSLATE_FN.split(":")
            _fn = getattr(importlib.import_module(mod), name)
    return _fn


def _mock(text, src, tgt, route="direct"):
    """Identity 'translation' so the pipeline can be smoke-tested without the model."""
    return f"[{route}:{src}->{tgt}] {text}"


def _call(fn, text, src, tgt, route):
    params = inspect.signature(fn).parameters
    kw = {}
    names = list(params)
    pick = lambda opts: next((n for n in names if n in opts), None)
    t, s, g, r = pick(TEXT_NAMES), pick(SRC_NAMES), pick(TGT_NAMES), pick(ROUTE_NAMES)
    if not (s and g):
        raise RuntimeError(
            f"Can't map onto translate{inspect.signature(fn)} - edit _call() in {__file__}")
    kw[s], kw[g] = LANG[src], LANG[tgt]
    if r:
        kw[r] = route
    elif len(ROUTES) > 1:
        raise RuntimeError(f"translate{inspect.signature(fn)} has no route parameter; "
                           "set ROUTES=direct or edit _call()")
    if t:
        kw[t] = text
        return fn(**kw)
    return fn(text, **kw)


def _key(text, src, tgt, route):
    return hashlib.sha1(f"{TRANSLATE_FN}|{route}|{src}|{tgt}|{text}".encode()).hexdigest()


def translate(text: str, src: str, tgt: str, route: str) -> str:
    global _cache
    if _cache is None:
        _cache = {}
        if CACHE.exists():
            for line in CACHE.read_text(encoding="utf-8").splitlines():
                d = json.loads(line)
                _cache[d["k"]] = d["out"]
    k = _key(text, src, tgt, route)
    if k in _cache:
        return _cache[k]
    out = _call(_load(), text, src, tgt, route)
    if isinstance(out, (list, tuple)):
        out = out[0]
    if isinstance(out, dict):
        out = out.get("translation") or out.get("text") or next(iter(out.values()))
    out = str(out)
    _cache[k] = out
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with CACHE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"k": k, "route": route, "src": src, "tgt": tgt, "in": text, "out": out},
                           ensure_ascii=False) + "\n")
    return out

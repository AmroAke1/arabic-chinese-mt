"""Did the reveal stay on the last line?

Each scene is translated as ONE block (lines joined with \\n) so the model is free to reorder.
Output is split back on newlines, then:
  kept     reveal term(s) appear on the last output line only
  leaked   reveal appears on the last line AND earlier (spoiled early)
  moved    reveal appears only on an earlier line
  lost     reveal term not found anywhere
line_mismatch flags outputs whose line count differs from the source (alignment is then approximate).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.normalize import norm_ar, zh_strip_dots  # noqa: E402

HERE = Path(__file__).parent


def load():
    p = HERE / "scenes.jsonl"
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


AR_PREFIXES = ("وال", "بال", "فال", "لل", "ال", "و", "ف", "ب", "ل")


def _ar_hit(line, terms):
    n = norm_ar(line)
    toks = re.findall(r"[\u0600-\u06FF]+", n)
    toks += [t[len(p):] for t in toks for p in AR_PREFIXES if t.startswith(p) and len(t) - len(p) >= 2]
    for t in terms:
        if " " in t:
            if t in n:
                return True
        elif any(k == t or (k.startswith(t) and len(k) - len(t) <= 2) for k in toks):
            return True
    return False


def check(scene, output, tgt):
    out_lines = [l for l in output.split("\n") if l.strip()]
    src_n = len(scene["zh" if tgt == "ar" else "ar"])
    if tgt == "ar":
        terms = [norm_ar(t) for t in scene["reveal_ar"]]
        hit = [_ar_hit(l, terms) for l in out_lines]
    else:
        terms = [zh_strip_dots(t) for t in scene["reveal_zh"]]
        hit = [any(t in zh_strip_dots(l) for t in terms) for l in out_lines]
    if not out_lines or not any(hit):
        status = "lost"
    elif hit[-1] and not any(hit[:-1]):
        status = "kept"
    elif hit[-1]:
        status = "leaked"
    else:
        status = "moved"
    return {"status": status, "src_lines": src_n, "out_lines": len(out_lines),
            "line_mismatch": src_n != len(out_lines), "repeat_loop": repeat_loop(output)}


def repeat_loop(text, min_len=4, times=4):
    """True if some chunk of >= min_len characters repeats >= times in a row (decoder stuck in a loop)."""
    t = re.sub(r"\s+", "", text)
    return re.search(r"(.{%d,}?)\1{%d,}" % (min_len, times - 1), t) is not None

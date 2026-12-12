"""Check each hand-built entity-relation graph against a translation.

Forward  (ar->zh): entities/cues looked up with their Chinese aliases.
Round trip (ar->zh->ar): the Chinese output is translated back and checked with Arabic aliases,
so both directions of the system get exercised on the same graph.

Per relation:
  missing   head or tail entity absent from the output
  no_cue    both entities present but no relation word found      -> review
  ok        both entities + cue present, order consistent
  suspect   asymmetric relation whose direction looks reversed       -> review (possible flip)

Direction heuristic (Chinese output only):
  - ordinary cue (击败, 位于, 发明 ...): head should come before tail, unless 被 (passive) is used
  - possessive cue, marked "~" in the data (~儿子, ~首都, ~老师 ...): the TAIL must be the possessor,
    i.e. the entity right before "(的/之/其)cue". "哈伦的儿子马蒙" ok, "马蒙的儿子哈伦" suspect.
Automatic checks are only a filter. Final counts come from the hand-review labels in
bonus/facts_graph/verdicts.csv (ok / flipped / missing), merged in by bonus/run_all.py.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.normalize import norm_ar, zh_strip_dots  # noqa: E402

HERE = Path(__file__).parent
ORDER_FREE = {"between", "won_in_year", "event"}


def load():
    return [json.loads(l) for l in (HERE / "facts_ar.jsonl").read_text(encoding="utf-8").splitlines() if l]


def _norm(s, lang):
    return norm_ar(s) if lang == "ar" else zh_strip_dots(s)


def _spans(text, aliases, lang):
    t = _norm(text, lang)
    out = []
    for a in aliases:
        a = _norm(a.lstrip("~"), lang)
        if a:
            out += [(m.start(), m.end()) for m in re.finditer(re.escape(a), t)]
    return sorted(out)


def _possessor(t, cue_start, hs, ts):
    """Which entity ends right before the possessive cue (gap may be 的/之/其)?"""
    best = None
    for who, spans in (("head", hs), ("tail", ts)):
        for s, e in spans:
            gap = t[e:cue_start]
            if e <= cue_start and len(gap) <= 3 and re.fullmatch(r"[的之其]*", gap):
                if best is None or e > best[1]:
                    best = (who, e)
    return best[0] if best else None


def check(fact, output, lang):
    """lang = language of `output` ('zh' or 'ar'). Returns list of per-relation dicts."""
    rows = []
    t = _norm(output, lang)
    for rel in fact["relations"]:
        h = fact["entities"][rel["head"]]
        tl = fact["entities"][rel["tail"]]
        hs, ts = _spans(output, h[lang], lang), _spans(output, tl[lang], lang)
        cues = rel[f"cue_{lang}"]
        cue_hits = [(s, c.startswith("~")) for c in cues for s, _ in _spans(output, [c], lang)]
        if not hs or not ts:
            status = "missing"
        elif not cue_hits:
            status = "no_cue"
        elif lang != "zh" or not rel["asymmetric"] or rel["rel"] in ORDER_FREE:
            status = "ok"
        else:
            status = "ok"
            poss = [s for s, p in cue_hits if p]
            if poss:
                owners = {_possessor(t, s, hs, ts) for s in poss} - {None}
                if owners == {"head"}:
                    status = "suspect"
            elif hs[0][0] > ts[0][0] and "被" not in output:
                status = "suspect"
        rows.append({"fact": fact["id"], "relation": f'{h["en"]} --{rel["rel"]}--> {tl["en"]}',
                     "auto_status": status})
    return rows

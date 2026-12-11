"""Find candidate subtitle scenes that END on a reveal, from data/raw/opensubtitles.tsv.gz.

    python bonus/subtitles/mine_scenes.py                 # default path, 60 candidates
    python bonus/subtitles/mine_scenes.py --path X --top 100

Writes bonus/subtitles/candidates.md (to read) and candidates.jsonl (to copy from).
Pick 6-8, paste them into scenes.jsonl and add the reveal terms by hand:
    "reveal_zh": [...]  words that carry the reveal in Chinese  (checked in ar->zh output)
    "reveal_ar": [...]  same in Arabic                         (checked in zh->ar output)

Scenes never cross a `doc` boundary, so each scene comes from one movie.
"""
import argparse
import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
REPO = HERE.parents[1]

CUES_AR = ["أنا والدك", "أنا أبوك", "أنا أمك", "الحقيقة", "في الحقيقة", "كان أنت", "إنه أنت", "كنت أنا",
           "كان هو", "هو القاتل", "القاتل", "لم يكن", "لست", "اكتشفت", "السر", "سر", "أخي", "أختي",
           "ابني", "ابنتي", "ميت", "مات", "على قيد الحياة", "حي", "أنا هو", "اسمي", "كذبت", "خدعتك"]
CUES_ZH = ["其实", "原来", "真相", "就是你", "是你", "是我", "我是你", "凶手", "根本不是", "从来没有",
           "秘密", "死了", "还活着", "我的名字", "我叫", "就是他", "不是别人", "骗了", "我爸", "我妈",
           "你爸", "你妈", "儿子", "女儿", "哥哥", "姐姐"]

AR_RE = re.compile(r"[؀-ۿ]")
ZH_RE = re.compile(r"[一-鿿]")


def detect_columns(df):
    sample = df.head(500)
    score = {}
    for c in df.columns:
        s = sample[c].astype(str)
        score[c] = (s.str.count(AR_RE).sum(), s.str.count(ZH_RE).sum())
    ar = max(score, key=lambda c: score[c][0])
    zh = max(score, key=lambda c: score[c][1])
    doc = next((c for c in df.columns if str(c).lower() in ("doc", "document", "doc_id", "movie")), None)
    if doc is None:
        raise SystemExit(f"No doc column in {list(df.columns)} - pass --doc-col")
    return doc, ar, zh


def cue_hits(text, cues):
    return [c for c in cues if c in str(text)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=str(REPO / "data/raw/opensubtitles.tsv.gz"))
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--min-lines", type=int, default=4)
    ap.add_argument("--max-lines", type=int, default=8)
    ap.add_argument("--doc-col")
    a = ap.parse_args()

    df = pd.read_csv(a.path, sep="\t", compression="infer", quoting=3, dtype=str,
                     on_bad_lines="skip").fillna("")
    doc, ar, zh = (a.doc_col, None, None) if a.doc_col else detect_columns(df)
    if a.doc_col:
        _, ar, zh = detect_columns(df.rename(columns={a.doc_col: "doc"}))
    print(f"columns: doc={doc} ar={ar} zh={zh}  rows={len(df):,}  docs={df[doc].nunique():,}")

    cands = []
    for d, g in df.groupby(doc, sort=False):
        g = g.reset_index(drop=True)
        for i in range(a.min_lines - 1, len(g)):
            hz, ha = cue_hits(g.at[i, zh], CUES_ZH), cue_hits(g.at[i, ar], CUES_AR)
            if not (hz and ha):          # require the cue on BOTH sides -> better-aligned reveals
                continue
            start = max(0, i - a.max_lines + 1)
            lines = g.iloc[start:i + 1]
            # lines ending in '?' right before the reveal make better scenes
            q = sum(str(x).strip().endswith(("?", "？", "؟")) for x in lines[zh])
            avg_len = lines[zh].str.len().mean()
            score = 2 * len(hz) + 2 * len(ha) + q - abs(avg_len - 12) / 10
            cands.append({"doc": d, "start": int(start), "end": int(i), "score": round(score, 2),
                          "cues_zh": hz, "cues_ar": ha,
                          "ar": lines[ar].tolist(), "zh": lines[zh].tolist()})
    cands.sort(key=lambda c: -c["score"])
    seen, top = set(), []
    for c in cands:                      # one scene per movie so the set is varied
        if c["doc"] in seen:
            continue
        seen.add(c["doc"])
        top.append(c)
        if len(top) == a.top:
            break

    with open(HERE / "candidates.jsonl", "w", encoding="utf-8") as f:
        for i, c in enumerate(top):
            f.write(json.dumps({"cand": i, **c}, ensure_ascii=False) + "\n")
    with open(HERE / "candidates.md", "w", encoding="utf-8") as f:
        for i, c in enumerate(top):
            f.write(f"## cand {i}  doc={c['doc']} lines {c['start']}-{c['end']}  score={c['score']}\n\n")
            for x, y in zip(c["ar"], c["zh"]):
                f.write(f"- {y}  ||  {x}\n")
            f.write("\n")
    print(f"wrote {len(top)} candidates -> {HERE/'candidates.md'}")


if __name__ == "__main__":
    main()

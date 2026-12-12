"""Run every bonus set through Rafik's translate(), both routes, both directions, and score it.

    python bonus/run_all.py                         # uses TRANSLATE_FN / ROUTES env vars
    TRANSLATE_FN=mock python bonus/run_all.py       # smoke test without the model
    python bonus/run_all.py --extra path/to/ultron_test.tsv   # also run Ultron's test on ar<->zh

Outputs (results/bonus/):
  names.csv  facts.csv  facts_review.csv  subtitles.csv  names_numbers.csv  [extra_*.csv]
  summary.md   <- the numbers for the report / contributions file
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "cross_group"))

from common.translate_adapter import ROUTES, translate  # noqa: E402
from names import score_names  # noqa: E402
from facts_graph import score_facts  # noqa: E402
from subtitles import score_reveals  # noqa: E402
import names_numbers_test as nnt  # noqa: E402

RES = HERE.parent / "results" / "bonus"   # tables written by scripts only


def load_verdicts(path, keys):
    """Hand-review labels live in bonus/ (results/ is script-only); keyed by the given columns."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {tuple(r[k] for k in keys): r for r in csv.DictReader(f)}


def write(rows, name):
    if not rows:
        return
    RES.mkdir(parents=True, exist_ok=True)
    with open(RES / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run_names():
    rows = []
    hv = load_verdicts(HERE / "names" / "verdicts.csv", ("id", "route"))
    for fname, src, tgt, col, scorer in score_names.SETS:
        for r in score_names.load(fname):
            for route in ROUTES:
                out = translate(r[col], src, tgt, route)
                status, trap = scorer(r, out)
                rows.append({"id": r["id"], "direction": f"{src}->{tgt}", "route": route,
                             "name": r.get("name_zh") or r.get("name_ar"), "literal": r["literal_meaning"],
                             "src": r[col], "gloss_en": r["gloss_en"], "output": out,
                             "status": status, "trap_hit": trap or "",
                             "human_verdict": hv.get((r["id"], route), {}).get("verdict", ""),
                             "note": hv.get((r["id"], route), {}).get("note", "")})
    write(rows, "names.csv")
    return rows


def run_facts():
    rows, review = [], []
    hv = load_verdicts(HERE / "facts_graph" / "verdicts.csv", ("fact", "route", "relation"))
    for fact in score_facts.load():
        for route in ROUTES:
            zh = translate(fact["ar"], "ar", "zh", route)
            back = translate(zh, "zh", "ar", route)
            for direction, out, lang in (("ar->zh", zh, "zh"), ("ar->zh->ar", back, "ar")):
                for c in score_facts.check(fact, out, lang):
                    v = hv.get((c["fact"], route, c["relation"]), {}) if direction == "ar->zh" else {}
                    r = {"fact": c["fact"], "route": route, "direction": direction, "relation": c["relation"],
                         "src_ar": fact["ar"], "gloss_en": fact["gloss_en"], "output": out,
                         "auto_status": c["auto_status"], "human_verdict": v.get("verdict", ""),
                         "note": v.get("note", "")}
                    rows.append(r)
                    review.append(r)
    write(review, "facts_review.csv")
    return rows


def run_subtitles():
    rows = []
    for sc in score_reveals.load():
        for route in ROUTES:
            for src, tgt in (("ar", "zh"), ("zh", "ar")):
                out = translate("\n".join(sc[src]), src, tgt, route)
                rows.append({"scene": sc["id"], "direction": f"{src}->{tgt}", "route": route,
                             "src": " / ".join(sc[src]), "gloss_en": sc.get("gloss_en", ""),
                             "output": out.replace("\n", " / "), **score_reveals.check(sc, out, tgt)})
    write(rows, "subtitles.csv")
    return rows


def run_nn(path, outname):
    res = nnt.run(nnt.load_test(path), translate, ROUTES)
    write(res, outname)
    return res


def table(rows, key, statuses, group=("direction", "route")):
    c = Counter((tuple(r[g] for g in group), r[key]) for r in rows)
    groups = sorted({k for k, _ in c})
    out = ["| " + " | ".join(group) + " | " + " | ".join(statuses) + " | n |",
           "|" + "---|" * (len(group) + len(statuses) + 1)]
    for g in groups:
        n = sum(c[(g, s)] for s in statuses)
        out.append("| " + " | ".join(g) + " | " + " | ".join(str(c[(g, s)]) for s in statuses) + f" | {n} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", action="append", default=[], help="another names/numbers test TSV (e.g. Ultron's)")
    ap.add_argument("--only", choices=["names", "facts", "subtitles", "nn"], action="append")
    a = ap.parse_args()
    todo = set(a.only or ["names", "facts", "subtitles", "nn"])
    md = [f"# Bonus experiments - results\n\nRoutes: {', '.join(ROUTES)}\n"]

    if "names" in todo:
        r = run_names()
        md += ["## 1. Names that are also words (50 per direction)\n",
               "Hand-reviewed (`bonus/names/verdicts.csv`). `literal` = translated as the ordinary word; "
               "`english` = meaning put into English, then spelled out (e.g. 白云 → 'White Cloud', شريف → 警长 sheriff); "
               "`latin` = name kept in Latin letters; `garbled` = wrong or mangled spelling; `dropped` = name left out.\n",
               table(r, "human_verdict", ["ok", "latin", "literal", "english", "garbled", "dropped"]), "",
               "Automatic first pass (spelling lists only, for reference):\n",
               table(r, "status", ["ok", "literal", "both", "missing"]), ""]
    if "facts" in todo:
        r = run_facts()
        has_h = any(x["human_verdict"] for x in r)
        md += ["## 2. Fact graphs (25 sentences, 39 relations)\n"]
        if has_h:
            md += ["Hand-reviewed, ar→zh (`bonus/facts_graph/verdicts.csv`). `missing` = an entity was dropped, "
                   "mistranslated as a common word or respelled beyond recognition, so the relation is gone:\n",
                   table([x for x in r if x["human_verdict"]], "human_verdict", ["ok", "flipped", "missing"]), ""]
        md += ["Automatic check (filter only; the round trip ar→zh→ar is automatic only):\n",
               table(r, "auto_status", ["ok", "suspect", "no_cue", "missing"]), ""]
    if "subtitles" in todo:
        r = run_subtitles()
        md += ["## 3. Subtitle reveals\n"]
        md += [table(r, "status", ["kept", "leaked", "moved", "lost"]), "",
               "Each scene is sent as one 8-line block. NLLB translates sentence by sentence: "
               f"{sum(x['out_lines'] == 1 for x in r)}/{len(r)} outputs came back as a single line, "
               f"and {sum(x['repeat_loop'] for x in r)}/{len(r)} got stuck repeating a phrase. "
               "`lost` therefore mostly means the model stopped before the last line, so the reveal never appeared.", ""] if r else \
              ["_No scenes yet: run subtitles/mine_scenes.py and fill subtitles/scenes.jsonl._\n"]
    if "nn" in todo:
        r = run_nn(HERE / "cross_group" / "arzh_20.tsv", "names_numbers.csv")
        md += ["## 4. Names & numbers survive (our 20 items)\n", "```", nnt.summarise(r), "```", ""]
        for p in a.extra:
            r = run_nn(p, f"extra_{Path(p).stem}.csv")
            md += [f"## 6. External test on our pair: {Path(p).name}\n", "```", nnt.summarise(r), "```", ""]

    RES.mkdir(parents=True, exist_ok=True)
    (RES / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()

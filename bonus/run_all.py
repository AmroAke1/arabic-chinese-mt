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
    for fname, src, tgt, col, scorer in score_names.SETS:
        for r in score_names.load(fname):
            for route in ROUTES:
                out = translate(r[col], src, tgt, route)
                status, trap = scorer(r, out)
                rows.append({"id": r["id"], "direction": f"{src}->{tgt}", "route": route,
                             "name": r.get("name_zh") or r.get("name_ar"), "literal": r["literal_meaning"],
                             "src": r[col], "gloss_en": r["gloss_en"], "output": out,
                             "status": status, "trap_hit": trap or ""})
    write(rows, "names.csv")
    return rows


def run_facts():
    rows, review = [], []
    old = {}
    rp = RES / "facts_review.csv"
    if rp.exists():  # keep any human verdicts already filled in
        for r in csv.DictReader(open(rp, encoding="utf-8")):
            old[(r["fact"], r["route"], r["direction"], r["relation"])] = r.get("human_verdict", "")
    for fact in score_facts.load():
        for route in ROUTES:
            zh = translate(fact["ar"], "ar", "zh", route)
            back = translate(zh, "zh", "ar", route)
            for direction, out, lang in (("ar->zh", zh, "zh"), ("ar->zh->ar", back, "ar")):
                for c in score_facts.check(fact, out, lang):
                    key = (c["fact"], route, direction, c["relation"])
                    r = {"fact": c["fact"], "route": route, "direction": direction, "relation": c["relation"],
                         "src_ar": fact["ar"], "gloss_en": fact["gloss_en"], "output": out,
                         "auto_status": c["auto_status"], "human_verdict": old.get(key, "")}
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
               "`literal` = name translated as the word (the error). `both` = name + its meaning.\n",
               table(r, "status", ["ok", "literal", "both", "missing"]), ""]
    if "facts" in todo:
        r = run_facts()
        has_h = any(x["human_verdict"] for x in r)
        md += ["## 2. Fact graphs (25 sentences, 39 relations)\n",
               "Auto check (filter only):\n", table(r, "auto_status", ["ok", "suspect", "no_cue", "missing"]), ""]
        if has_h:
            md += ["Hand-checked verdicts:\n", table([x for x in r if x["human_verdict"]], "human_verdict",
                                                     ["ok", "flipped", "missing"]), ""]
        else:
            md += ["_Fill `human_verdict` (ok / flipped / missing) in results/bonus/facts_review.csv for every row "
                   "not auto-`ok`, then re-run with `--only facts`._\n"]
    if "subtitles" in todo:
        r = run_subtitles()
        md += ["## 3. Subtitle reveals\n"]
        md += [table(r, "status", ["kept", "leaked", "moved", "lost"]), ""] if r else \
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

"""Cross-group test: "names and numbers survive".

Language-agnostic. Works for any pair as long as the test file follows template_20.tsv:

  id  src_lang  tgt_lang  src  names  numbers

  names    target-language forms of every name in `src`.
           ';' separates names, '|' separates accepted spellings of one name.
  numbers  every number in `src` in plain digits ('1200', '3.5').
           ';' separates numbers, '|' gives alternatives (e.g. '3600000|3.6' for "3.6 million").

The checker normalises Arabic-Indic / Persian digits, thousands separators, Chinese numerals
(三百五十, 1.2万) and Sino-Korean numerals (삼백, 3만) before comparing.

Usage
  python names_numbers_test.py TEST.tsv --translate mypkg.mt:translate [--routes direct,pivot]
  python names_numbers_test.py TEST.tsv --outputs outputs.tsv      # score pre-computed outputs
       (outputs.tsv columns: id, route, output)

translate() is called as translate(text, src_lang, tgt_lang, route) - wrap yours if it differs.
Only needs Python 3.8+ and normalize.py from this folder.
"""
import argparse
import csv
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from normalize import SPELLED_NUMBER_HINTS, extract_numbers, norm_any, zh_strip_dots  # noqa: E402


def _norm(s, lang):
    return zh_strip_dots(s) if lang == "zh" else norm_any(s, lang).replace(" ", "").replace("\u200c", "").lower()


def score_item(row, output):
    tgt = row["tgt_lang"]
    out_n = _norm(output, tgt)
    names = [n for n in row["names"].split(";") if n.strip()]
    names_ok = [any(_norm(v, tgt) in out_n for v in n.split("|") if v.strip()) for n in names]

    found = set(extract_numbers(output, tgt))
    nums = [n for n in row["numbers"].split(";") if n.strip()]
    nums_ok = [any(v.strip() in found for v in n.split("|")) for n in nums]
    spelled = any(h in norm_any(output, tgt) for h in SPELLED_NUMBER_HINTS.get(tgt, []))
    return {
        "names_total": len(names), "names_kept": sum(names_ok),
        "names_lost": ";".join(n.split("|")[0] for n, ok in zip(names, names_ok) if not ok),
        "numbers_total": len(nums), "numbers_kept": sum(nums_ok),
        "numbers_lost": ";".join(n.split("|")[0] for n, ok in zip(nums, nums_ok) if not ok),
        "review": (not all(nums_ok)) and spelled,  # a lost number may just be spelled out
    }


def load_test(path):
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t") if r.get("src", "").strip() and not r["id"].startswith("ex")]


def run(test_rows, translate, routes):
    out = []
    for route in routes:
        for r in test_rows:
            o = translate(r["src"], r["src_lang"], r["tgt_lang"], route)
            out.append({"id": r["id"], "route": route, "src_lang": r["src_lang"], "tgt_lang": r["tgt_lang"],
                        "src": r["src"], "output": o, **score_item(r, o)})
    return out


def summarise(results):
    lines = []
    for route in dict.fromkeys(r["route"] for r in results):
        rs = [r for r in results if r["route"] == route]
        nt, nk = sum(r["names_total"] for r in rs), sum(r["names_kept"] for r in rs)
        mt, mk = sum(r["numbers_total"] for r in rs), sum(r["numbers_kept"] for r in rs)
        perfect = sum(r["names_kept"] == r["names_total"] and r["numbers_kept"] == r["numbers_total"] for r in rs)
        lines.append(f"{route}: names {nk}/{nt} ({nk/max(nt,1):.0%}), numbers {mk}/{mt} ({mk/max(mt,1):.0%}), "
                     f"items fully intact {perfect}/{len(rs)}, needs review {sum(r['review'] for r in rs)}")
    return "\n".join(lines)


def write_csv(results, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("test")
    ap.add_argument("--translate", help="module:function")
    ap.add_argument("--outputs", help="TSV id/route/output instead of calling a model")
    ap.add_argument("--routes", default="direct")
    ap.add_argument("--out", default="names_numbers_results.csv")
    a = ap.parse_args()
    rows = load_test(a.test)
    if a.outputs:
        by = {r["id"]: r for r in rows}
        with open(a.outputs, encoding="utf-8") as f:
            res = [{"id": o["id"], "route": o["route"], "output": o["output"], **score_item(by[o["id"]], o["output"])}
                   for o in csv.DictReader(f, delimiter="\t")]
    else:
        mod, fn = a.translate.split(":")
        res = run(rows, getattr(importlib.import_module(mod), fn), a.routes.split(","))
    write_csv(res, a.out)
    print(summarise(res))


if __name__ == "__main__":
    main()

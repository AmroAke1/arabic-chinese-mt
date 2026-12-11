"""Build one example slide per bonus from results/bonus/*.csv  ->  results/bonus/bonus_slides.pptx

    python bonus/make_slides.py

Each slide: up to 3 examples (errors first, then one clean case) with
original | English gloss | output per route | verdict, and a one-line count at the bottom.
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

RES = Path(__file__).resolve().parents[1] / "results" / "bonus"
BAD = {"literal", "both", "missing", "suspect", "no_cue", "moved", "leaked", "lost", "flipped"}


def read(name):
    p = RES / name
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []


def pick(rows, key, status_col, n=3):
    by = defaultdict(list)
    for r in rows:
        by[r[key]].append(r)
    bad = [v for v in by.values() if any(r[status_col] in BAD for r in v)]
    good = [v for v in by.values() if all(r[status_col] == "ok" or r[status_col] == "kept" for r in v)]
    return bad[: n - 1] + good[:1] if good else bad[:n]


def slide(prs, title, groups, src_col, status_col, footer):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    s.shapes.title.text_frame.paragraphs[0].font.size = Pt(28)
    routes = sorted({r["route"] for g in groups for r in g})
    cols = ["Original", "Gloss"] + [f"{r} output" for r in routes] + ["Verdict"]
    rows = sum(1 for _ in groups) + 1
    tbl = s.shapes.add_table(rows, len(cols), Inches(0.3), Inches(1.3), Inches(12.7), Inches(5.0)).table
    for j, c in enumerate(cols):
        tbl.cell(0, j).text = c
    for i, g in enumerate(groups, 1):
        r0 = g[0]
        by_route = {r["route"]: r for r in g}
        vals = [r0[src_col], r0.get("gloss_en", "")] + [by_route.get(rt, {}).get("output", "") for rt in routes]
        vals.append(" / ".join(f"{rt}: {by_route[rt][status_col]}" for rt in routes if rt in by_route))
        for j, v in enumerate(vals):
            tbl.cell(i, j).text = v[:220]
    for row in tbl.rows:
        for c in row.cells:
            for p in c.text_frame.paragraphs:
                p.font.size = Pt(12)
    tb = s.shapes.add_textbox(Inches(0.3), Inches(6.6), Inches(12.7), Inches(0.6)).text_frame
    tb.text = footer
    tb.paragraphs[0].font.size = Pt(14)
    tb.paragraphs[0].font.color.rgb = RGBColor(0x44, 0x44, 0x44)


def counts(rows, col):
    c = Counter((r["route"], r[col]) for r in rows)
    out = []
    for rt in sorted({r["route"] for r in rows}):
        out.append(rt + ": " + ", ".join(f"{s} {n}" for (r, s), n in sorted(c.items()) if r == rt))
    return " | ".join(out)


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    names = read("names.csv")
    if names:
        g = pick([r for r in names if r["direction"] == "zh->ar"], "id", "status", 2) + \
            pick([r for r in names if r["direction"] == "ar->zh"], "id", "status", 2)
        slide(prs, "Bonus 1 - Names that are also words (zh<->ar)", g[:4], "src", "status",
              "Per route, 100 names (50 each direction) - " + counts(names, "status"))

    facts = read("facts_review.csv")
    if facts:
        col = "human_verdict" if any(r["human_verdict"] for r in facts) else "auto_status"
        fz = [dict(r, src=r["src_ar"]) for r in facts if r["direction"] == "ar->zh"]
        for r in fz:
            r[col] = r[col] or r["auto_status"]
        slide(prs, "Bonus 2 - Do facts survive? Entity-relation graphs (ar->zh)", pick(fz, "fact", col), "src", col,
              "Relations (39 per route) - " + counts(fz, col))

    subs = read("subtitles.csv")
    if subs:
        slide(prs, "Bonus 3 - Does the reveal stay at the end? (subtitle scenes)", pick(subs, "scene", "status"),
              "src", "status", "Scenes - " + counts(subs, "status"))

    nn = read("names_numbers.csv")
    if nn:
        for r in nn:
            r["status"] = "ok" if r["names_lost"] == "" and r["numbers_lost"] == "" else "missing"
            r["gloss_en"] = f"lost: {r['names_lost'] or '-'} / {r['numbers_lost'] or '-'}"
        slide(prs, "Cross-group test - Names and numbers survive (ar<->zh)", pick(nn, "id", "status"), "src", "status",
              "Items fully intact - " + counts(nn, "status"))

    RES.mkdir(parents=True, exist_ok=True)
    prs.save(RES / "bonus_slides.pptx")
    print("saved", RES / "bonus_slides.pptx", "-", len(prs.slides), "slides")


if __name__ == "__main__":
    main()

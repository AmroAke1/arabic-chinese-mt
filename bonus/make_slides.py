"""One example slide per bonus, from results/bonus/*.csv  ->  results/bonus/bonus_slides.pptx

    python bonus/make_slides.py

Each slide: hand-picked examples (EXAMPLES below) with original | English gloss | output per route |
verdict, and the counts from the same CSVs at the bottom. Run bonus/run_all.py first.
"""
import csv
from collections import Counter
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

RES = Path(__file__).resolve().parents[1] / "results" / "bonus"

EXAMPLES = {
    "names": ["zh05", "zh01", "ar21", "ar31", "ar47"],     # White Cloud, Kingdom, sheriff, Hope, moon
    "facts": ["f24", "f19", "f09", "f16"],                 # flip, 'the safe one', 'excellent shop', 'motherland'
    "subtitles": [("s04", "pivot"), ("s07", "direct"), ("s01", "direct")],  # kept, loop, reveal cut off
}
GREY = RGBColor(0x55, 0x55, 0x55)


def read(name):
    p = RES / name
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []


def counts(rows, col, order):
    c = Counter((r["route"], r[col]) for r in rows if r[col])
    return " | ".join(f"{rt}: " + ", ".join(f"{s} {c[(rt, s)]}" for s in order if c[(rt, s)])
                      for rt in sorted({r["route"] for r in rows}))


def slide(prs, title, header, rows, footer):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    s.shapes.title.text_frame.paragraphs[0].font.size = Pt(26)
    tbl = s.shapes.add_table(len(rows) + 1, len(header), Inches(0.3), Inches(1.25),
                             Inches(12.7), Inches(5.1)).table
    for j, h in enumerate(header):
        tbl.cell(0, j).text = h
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row):
            tbl.cell(i, j).text = (v or "")[:230]
    for row in tbl.rows:
        for c in row.cells:
            for p in c.text_frame.paragraphs:
                p.font.size = Pt(11)
    tb = s.shapes.add_textbox(Inches(0.3), Inches(6.55), Inches(12.7), Inches(0.8)).text_frame
    tb.word_wrap = True
    tb.text = footer
    for p in tb.paragraphs:
        p.font.size = Pt(12)
        p.font.color.rgb = GREY


def by_route(rows, key, ids):
    out = {}
    for r in rows:
        if r[key] in ids:
            out.setdefault(r[key], {})[r["route"]] = r
    return [out[i] for i in ids if i in out]


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    names = read("names.csv")
    if names:
        rows = []
        for g in by_route(names, "id", EXAMPLES["names"]):
            d, p = g.get("direct", {}), g.get("pivot", {})
            rows.append([d.get("src"), f'{d.get("name")} = "{d.get("literal")}"', d.get("output"), p.get("output"),
                         f'direct: {d.get("human_verdict")}\npivot: {p.get("human_verdict")}\n{p.get("note") or d.get("note")}'])
        slide(prs, "Bonus 1: Names that are also words",
              ["Original", "Name = meaning", "Direct output", "Pivot output (via English)", "Verdict"], rows,
              "50 zh→ar + 50 ar→zh names. Hand-reviewed counts per route: "
              + counts(names, "human_verdict", ["ok", "latin", "literal", "english", "garbled", "dropped"])
              + ".  english = meaning put into English, then spelled out (pivot only, almost).")

    facts = [r for r in read("facts_review.csv") if r["direction"] == "ar->zh"]
    if facts:
        rows, seen = [], set()
        for fid in EXAMPLES["facts"]:
            g = {r["route"]: r for r in facts if r["fact"] == fid and (fid, r["route"]) not in seen}
            d, p = g.get("direct", {}), g.get("pivot", {})
            notes = "; ".join(n for n in (d.get("note"), p.get("note")) if n)
            rows.append([d.get("src_ar"), d.get("gloss_en"), d.get("output"), p.get("output"),
                         f'direct: {d.get("human_verdict")}\npivot: {p.get("human_verdict")}\n{notes}'])
        slide(prs, "Bonus 2: Do facts survive the translation?",
              ["Arabic", "Gloss", "Direct output", "Pivot output", "Verdict"], rows,
              "25 Arabic sentences, 39 relations, ar→zh. Hand-reviewed per route: " + counts(facts, "human_verdict", ["ok", "flipped", "missing"])
              + ".  Most losses: names read as common words (Ibn Sina → 'Sina's son', Umayyad → 'motherland').")

    subs = read("subtitles.csv")
    if subs:
        rows = []
        for sid, route in EXAMPLES["subtitles"]:
            for r in subs:
                if r["scene"] == sid and r["route"] == route and r["direction"] == "ar->zh":
                    rows.append([r["src"][-160:], r["gloss_en"], r["output"][-200:],
                                 f'{route}: {r["status"]}{" (loop)" if r["repeat_loop"] == "True" else ""}'])
        loops = sum(r["repeat_loop"] == "True" for r in subs)
        single = sum(r["out_lines"] == "1" for r in subs)
        slide(prs, "Bonus 3: Does the reveal stay at the end?",
              ["Arabic scene (end)", "What happens", "Output ar→zh (end)", "Reveal"], rows,
              "8 scenes × 2 directions. Reveal per route: " + counts(subs, "status", ["kept", "leaked", "moved", "lost"])
              + f".  {single}/{len(subs)} outputs merged 8 lines into one; {loops}/{len(subs)} got stuck in a loop. "
              "NLLB is sentence-level, so it stops before the last line.")

    RES.mkdir(parents=True, exist_ok=True)
    prs.save(RES / "bonus_slides.pptx")
    print("saved", RES / "bonus_slides.pptx", "-", len(prs.slides), "slides")


if __name__ == "__main__":
    main()

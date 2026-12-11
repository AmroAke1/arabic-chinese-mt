# Contributions: Mohamed (Muhammed Isa Loonat), bonus experiments

## What I built

- **Names set** (`bonus/names/`): 50 Chinese names that are also common words and 50 Arabic names that are also ordinary words, each with its standard transliteration in the other language. Each name has a list of "literal-meaning" trap words and sits in an unambiguous person context.
- **Fact graphs** (`bonus/facts_graph/`): 25 factual Arabic sentences, each with a hand-checked entity–relation graph (62 entities, 39 relations). The sentences target comparatives, kinship, winner/loser, VSO/VOS word order and case marking.
- **Subtitle reveals** (`bonus/subtitles/`): a scene miner over `data/raw/opensubtitles.tsv.gz` that keeps each scene inside one movie (`doc`). I picked 8 scenes that end on a reveal.
- **Cross-group test** (`bonus/cross_group/`): the "names and numbers survive" script and a 20-item template, which handles Arabic, Persian, Chinese and Korean numerals. I offered it to Ultron (Persian–Korean).
- **Runner and scoring** (`bonus/run_all.py`): ran all sets through Rafik's `translate()` on both routes and in both directions, with caching. I also built the slide generator for Aziz (`bonus/make_slides.py`).

## Results (fill from `results/bonus/summary.md`)

| Test | direct | pivot |
|---|---|---|
| Name errors, zh→ar (literal + both, /50) | | |
| Name errors, ar→zh (literal + both, /50) | | |
| Fact relations missing (/39) | | |
| Fact relations flipped (/39, hand-checked) | | |
| Reveals moved / leaked / lost (/scenes × 2 directions) | | |
| Names & numbers intact (/20) | | |
| Ultron's test on ar↔zh | | |
| Our test on Ultron's fa↔ko (their numbers) | | |

## Key findings

- …
- …

## Hours / commits

- …

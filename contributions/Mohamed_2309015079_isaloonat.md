# Contributions: Mohamed (Muhammed Isa Loonat), bonus experiments

## What I built

- **Names set** (`bonus/names/`): 50 Chinese names that are also common words (黄金 = gold, 马上 = immediately, 黎明 = dawn …) and 50 Arabic names that are also ordinary words (كريم = generous, نور = light, ليلى = night …), each with its standard transliteration in the other language, a list of literal-meaning trap words, and an unambiguous person context.
- **Fact graphs** (`bonus/facts_graph/`): 25 factual Arabic sentences, each with a hand-checked entity–relation graph (62 entities, 39 relations). The sentences target comparatives, kinship, winner/loser, VSO/VOS word order and case marking.
- **Subtitle reveals** (`bonus/subtitles/`): a scene miner over `data/raw/opensubtitles.tsv.gz` that keeps each scene inside one movie (`doc`). I picked 8 scenes that end on a reveal ("My brother is alive", "I am not your father", "He is the killer" …).
- **Scoring and runner** (`bonus/run_all.py`): scorers for name errors, missing or flipped graph relations, and moved reveals, ready to run through Rafik's `translate()` on both routes and in both directions. Slide generator for Aziz (`bonus/make_slides.py`).

## Results (fill from `results/bonus/summary.md` once the models are ready)

| Test | direct | pivot |
|---|---|---|
| Name errors, zh→ar (/50) | | |
| Name errors, ar→zh (/50) | | |
| Fact relations missing (/39) | | |
| Fact relations flipped (/39, hand-checked) | | |
| Reveals moved / leaked / lost (/16) | | |

## Problems solved

- Names like 黄金 or كريم are real words, so the test sentences put them in a context ("my colleague X …") where a human reader knows X is a person.
- Automatic flip detection is only a filter. Chinese possessives (哈伦的儿子马蒙) reverse word order, so the scorer checks who owns 的儿子 / 的老师, and suspect rows go to a hand-checked review sheet.
- One subtitle scene was dropped because its reveal word already appeared earlier in the scene.

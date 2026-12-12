# Contributions: Mohamed (Muhammed Isa Loonat), bonus experiments

## What I built

- **Names set** (`bonus/names/`): 50 Chinese names that are also common words (黄金 = gold, 马上 = immediately, 黎明 = dawn …) and 50 Arabic names that are also ordinary words (كريم = generous, نور = light, ليلى = night …), each with its standard transliteration in the other language, a list of literal-meaning trap words, and an unambiguous person context.
- **Fact graphs** (`bonus/facts_graph/`): 25 factual Arabic sentences, each with a hand-checked entity–relation graph (62 entities, 39 relations). The sentences target comparatives, kinship, winner/loser, VSO/VOS word order and case marking.
- **Subtitle reveals** (`bonus/subtitles/`): a scene miner over `data/raw/opensubtitles.tsv.gz` that keeps each scene inside one movie (`doc`). I picked 8 scenes that end on a reveal ("My brother is alive", "I am not your father", "He is the killer" …).
- **Runner, scoring and review** (`bonus/run_all.py`, `notebooks/bonus_colab.ipynb`): ran every set through Rafik's `translate()` on the direct and pivot routes, in both directions, on a Colab T4. Every output is saved in `outputs/bonus/translations.jsonl`. Automatic scorers did a first pass; I then labelled all 200 name outputs and all 78 forward fact relations by hand (`bonus/names/verdicts.csv`, `bonus/facts_graph/verdicts.csv`). Slides for Aziz: `bonus/make_slides.py` → `results/bonus/bonus_slides.pptx`.

## Results (from `results/bonus/summary.md`)

| Test | direct | pivot |
|---|---|---|
| Names kept correctly, zh→ar (/50) | 1 | 4 |
| Names kept correctly, ar→zh (/50, incl. kept in Latin) | 15 | 17 |
| Names translated as the word (literal), zh→ar + ar→zh (/100) | 45 | 40 |
| Names turned into English, then spelled out (/100) | 2 | 15 |
| Names dropped (/100) | 26 | 19 |
| Fact relations kept, ar→zh (/39) | 22 | 25 |
| Fact relations flipped (/39) | 0 | 1 |
| Fact relations missing (/39) | 17 | 13 |
| Subtitle reveals kept (/16, both directions) | 2 | 1 |

## Key findings

- **Names are the weak point of NLLB in both routes.** zh→ar is worst: only 1/50 names survives directly (黄金 → "golden", 黎明 → "dawn").
- **The pivot respells names through English.** 15/100 pivot outputs put the name's meaning into English and then spelled it out: 白云 → "وايت كلاود" (White Cloud), شريف → 警长 (sheriff), أمل → 霍普 (Hope), فرح → 乔伊 (Joy). The direct route did this only twice. This is the loss the README predicts for the pivot.
- **Facts break at the names, not the grammar.** Simple relations survive (Argentina beat France, the Moon orbits the Earth). Relations are lost when an entity is read as a common word: Ibn Sina → "Sina's son", al-Ma'mun → 安全者 "the safe one", Umayyad → 母国 "motherland", Taj Mahal → "an excellent shop". There was one real flip, in the hardest sentence (object fronted): the pivot gave "Alexander taught Aristotle".
- **Whole subtitle scenes are out of scope for a sentence-level model.** All 32 scene outputs merged 8 lines into one, 5 got stuck in a loop ("发生了什么事？" over and over), and the model usually stopped before the last line, so the reveal was lost in 29/32 runs.

## Problems solved

- Names like 黄金 or كريم are real words, so the test sentences put them in a context ("my colleague X …") where a human reader knows X is a person.
- Automatic spelling lists could not tell a dropped name from an unusual but correct spelling (克里姆 for Karim), so every name output was labelled by hand into ok / latin / literal / english / garbled / dropped. Labels live in `bonus/`, since `results/` is written by scripts only.
- Chinese possessives (哈伦的儿子马蒙) reverse word order, so the flip check looks at who owns 的儿子 / 的老师 instead of plain word order. A bug where 是 was treated like 的 was fixed after the first run.
- One subtitle scene was dropped before the run because its reveal word already appeared earlier in the scene.

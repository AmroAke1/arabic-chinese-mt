# Bonus experiments (Member 4: Muhammed)

Three stress tests for the Arabic↔Chinese system, plus a cross-group test. Each one is run through Rafik's `translate()` on both routes and in both directions.

| # | Folder | What it tests | Size |
|---|---|---|---|
| 1 | `names/` | Names that are also ordinary words: does the model transliterate them, or translate them as the word? | 50 zh→ar + 50 ar→zh |
| 2 | `facts_graph/` | Factual Arabic sentences, each with a hand-checked entity–relation graph: are relations kept, dropped or flipped? | 25 sentences, 39 relations |
| 3 | `subtitles/` | Movie scenes that end on a reveal: does the reveal stay on the last line? | 8 scenes picked from `data/raw/opensubtitles.tsv.gz` |
| 4 | `cross_group/` | "Names and numbers survive": a shareable script plus a 20-item template | 20 items ar↔zh |

## 0. Point the adapter at Rafik's function

`common/translate_adapter.py` reads the signature of `translate()` and maps `(text, src, tgt, route)` onto its parameters.

```bash
export TRANSLATE_FN="src.translate:translate"   # module:function, relative to repo root
export ROUTES="direct,pivot"                    # whatever route names his function takes
# language codes default to NLLB: arb_Arab / zho_Hans (set LANG_AR / LANG_ZH to change)
TRANSLATE_FN=mock python bonus/run_all.py       # smoke test without the model
```

If the mapping fails, the error prints his signature. Then edit `_call()` (about 15 lines). Every translation is cached in `outputs/bonus/translations.jsonl`, so re-scoring never re-translates.

## 1. Names: `names/zh_names.tsv`, `names/ar_names.tsv`

- **zh→ar:** Chinese full names whose characters also form a common word (黄金 *gold*, 马上 *immediately*, 黎明 *dawn*, 黄河 *Yellow River* …).
- **ar→zh:** Arabic names that are also adjectives or nouns (كريم *generous*, نور *light*, ليلى *night*, أمل *hope* …), each with its standard Chinese transliteration.
- Each name sits in one of 5 templates ("my colleague X called me yesterday" …). The templates make it clear to a human reader that X is a person.
- Scoring:
  - `ok`: transliterated
  - `literal`: translated as the word (the error we're hunting)
  - `both`: name plus its meaning
  - `missing`: neither found, so check by hand
- ⚠️ Spot-check the Arabic spellings of the Chinese names and the Chinese spellings of the Arabic names. They are Xinhua-style, with common variants listed, but real outputs may use a variant we didn't list. Those rows show up as `missing`. Add the variant to the TSV and re-run.

## 2. Fact graphs: `facts_graph/facts_ar.jsonl`

These are 25 true factual sentences. Each one carries its entities (with Arabic and Chinese aliases) and relations (`head --rel--> tail`).

The sentences are built to provoke flips:

- comparatives (أعلى من / أقدم من)
- parent/child and teacher/student
- winner/loser
- VSO order
- one VOS sentence where only case marking shows the subject: علّمَ الإسكندرَ الأكبرَ أرسطو

Both directions are exercised:

- **ar→zh:** checked with the Chinese aliases
- **ar→zh→ar** round trip: checked with the Arabic aliases

The auto check flags `missing`, `no_cue` and `suspect` (direction looks reversed). Possessive cues such as 的儿子 and 的老师 are handled. **It is a filter only.** Open `results/bonus/facts_review.csv`, fill `human_verdict` (`ok` / `flipped` / `missing`) for every non-`ok` row, then run `python bonus/run_all.py --only facts`.

## 3. Subtitle reveals: `subtitles/`

`mine_scenes.py` ranked 80 candidate scenes (one per movie) whose last line has a reveal cue on both the Arabic and Chinese sides (`candidates.md`). 8 were picked by hand into `scenes.jsonl`. One candidate was dropped because its reveal word already appeared earlier in the scene. Each scene stores its `doc` and line range, plus `reveal_zh` / `reveal_ar`: the words that carry the reveal. Run on the original subtitles, every scene scores `kept` on both sides, which checks the reveal word lists.

| id | Reveal (last line) |
|---|---|
| s01 | "My brother is alive." |
| s02 | "I'm glad Adam Towers is dead." |
| s03 | "Because I swore to keep it secret." |
| s04 | "I am not your father." |
| s05 | "He is the one who killed your godfather." |
| s06 | "You killed my wife and daughter." |
| s07 | "Ghost is dead." |
| s08 | "I've been pretending all along." |

Scenes never cross a `doc` boundary. Each scene is translated as one block. The reveal status is:

- `kept`: on the last line only
- `leaked`: on the last line and earlier
- `moved`: only on an earlier line
- `lost`: not found

## 4. Cross-group test: `cross_group/`

The folder is self-contained: `names_numbers_test.py`, `normalize.py`, `template_20.tsv`. Zip it and send it to Ultron (Persian–Korean).

- The checker normalises Persian and Arabic-Indic digits, thousands separators, Chinese numerals (三百五十, 1.2万) and Sino-Korean numerals (삼백, 3만).
- `arzh_20.tsv` holds our 20 filled items. Item nn20 (黄海 = *Yellow Sea*) doubles as a name trap.
- To run Ultron's test on our pair: if it uses the same TSV format, run `python bonus/run_all.py --extra path/to/their_test.tsv`. Otherwise run their script with `common/translate_adapter.translate`.

## Run everything

```bash
python bonus/run_all.py            # -> results/bonus/*.csv + results/bonus/summary.md
python bonus/make_slides.py        # -> results/bonus/bonus_slides.pptx (one example slide per bonus, for Aziz)
```

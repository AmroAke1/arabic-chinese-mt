# Bonus experiments - results

Routes: direct, pivot

## 1. Names that are also words (50 per direction)

Hand-reviewed (`bonus/names/verdicts.csv`). `literal` = translated as the ordinary word; `english` = meaning put into English, then spelled out (e.g. 白云 → 'White Cloud', شريف → 警长 sheriff); `latin` = name kept in Latin letters; `garbled` = wrong or mangled spelling; `dropped` = name left out.

| direction | route | ok | latin | literal | english | garbled | dropped | n |
|---|---|---|---|---|---|---|---|---|
| ar->zh | direct | 13 | 2 | 14 | 1 | 3 | 17 | 50 |
| ar->zh | pivot | 16 | 1 | 14 | 8 | 2 | 9 | 50 |
| zh->ar | direct | 1 | 0 | 31 | 1 | 8 | 9 | 50 |
| zh->ar | pivot | 4 | 0 | 26 | 7 | 3 | 10 | 50 |

Automatic first pass (spelling lists only, for reference):

| direction | route | ok | literal | both | missing | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 8 | 12 | 0 | 30 | 50 |
| ar->zh | pivot | 12 | 10 | 0 | 28 | 50 |
| zh->ar | direct | 0 | 20 | 0 | 30 | 50 |
| zh->ar | pivot | 3 | 19 | 0 | 28 | 50 |

## 2. Fact graphs (25 sentences, 39 relations)

Hand-reviewed, ar→zh (`bonus/facts_graph/verdicts.csv`). `missing` = an entity was dropped, mistranslated as a common word or respelled beyond recognition, so the relation is gone:

| direction | route | ok | flipped | missing | n |
|---|---|---|---|---|---|
| ar->zh | direct | 22 | 0 | 17 | 39 |
| ar->zh | pivot | 25 | 1 | 13 | 39 |

Automatic check (filter only; the round trip ar→zh→ar is automatic only):

| direction | route | ok | suspect | no_cue | missing | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 17 | 0 | 0 | 22 | 39 |
| ar->zh | pivot | 19 | 1 | 0 | 19 | 39 |
| ar->zh->ar | direct | 14 | 0 | 3 | 22 | 39 |
| ar->zh->ar | pivot | 17 | 0 | 3 | 19 | 39 |

## 3. Subtitle reveals

| direction | route | kept | leaked | moved | lost | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 1 | 0 | 0 | 7 | 8 |
| ar->zh | pivot | 1 | 0 | 0 | 7 | 8 |
| zh->ar | direct | 1 | 0 | 0 | 7 | 8 |
| zh->ar | pivot | 0 | 0 | 0 | 8 | 8 |

Each scene is sent as one 8-line block. NLLB translates sentence by sentence: 32/32 outputs came back as a single line, and 5/32 got stuck repeating a phrase. `lost` therefore mostly means the model stopped before the last line, so the reveal never appeared.

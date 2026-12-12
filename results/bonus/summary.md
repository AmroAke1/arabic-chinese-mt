# Bonus experiments - results

Routes: direct, pivot

## 1. Names that are also words (50 per direction)

`literal` = name translated as the word (the error). `both` = name + its meaning.

| direction | route | ok | literal | both | missing | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 8 | 12 | 0 | 30 | 50 |
| ar->zh | pivot | 12 | 10 | 0 | 28 | 50 |
| zh->ar | direct | 0 | 20 | 0 | 30 | 50 |
| zh->ar | pivot | 3 | 19 | 0 | 28 | 50 |

## 2. Fact graphs (25 sentences, 39 relations)

Auto check (filter only):

| direction | route | ok | suspect | no_cue | missing | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 16 | 1 | 0 | 22 | 39 |
| ar->zh | pivot | 18 | 2 | 0 | 19 | 39 |
| ar->zh->ar | direct | 14 | 0 | 3 | 22 | 39 |
| ar->zh->ar | pivot | 17 | 0 | 3 | 19 | 39 |

_Fill `human_verdict` (ok / flipped / missing) in results/bonus/facts_review.csv for every row not auto-`ok`, then re-run with `--only facts`._

## 3. Subtitle reveals

| direction | route | kept | leaked | moved | lost | n |
|---|---|---|---|---|---|---|
| ar->zh | direct | 1 | 0 | 0 | 7 | 8 |
| ar->zh | pivot | 1 | 0 | 0 | 7 | 8 |
| zh->ar | direct | 1 | 0 | 0 | 7 | 8 |
| zh->ar | pivot | 0 | 0 | 0 | 8 | 8 |

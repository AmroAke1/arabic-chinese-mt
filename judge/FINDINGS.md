# Judging findings (for Aziz)

Judging was done by Abdullah (Member 3). Everything here comes from `judge/judgments.jsonl` (Claude), `judge/council_judgments.jsonl` (council) and `judge/agreement.json`. None of these files contain FLORES+ text.

## 1. Which route is better, direct or English pivot?

Claude (`claude-sonnet-5-5`, prompt v1) judged 150 devtest items per direction in three rounds: blind, A and B swapped, and with the human reference. Non tie wins, exact two sided sign test:

| Direction | Round | Direct | Pivot | Ties | p |
| --- | --- | --- | --- | --- | --- |
| ar to zh | 1 blind | 76 | 61 | 13 | 0.23 |
| ar to zh | 2 swapped | 75 | 65 | 10 | 0.45 |
| ar to zh | 3 reference | 79 | 58 | 13 | 0.09 |
| zh to ar | 1 blind | 52 | 95 | 3 | 0.0005 |
| zh to ar | 2 swapped | 47 | 97 | 6 | below 0.0001 |
| zh to ar | 3 reference | 45 | 103 | 2 | below 0.0001 |

- **zh to ar: the English pivot is clearly better**, in every round. This agrees with the BLEU and chrF++ in `results/metrics.csv` (pivot 11.04 and 39.11 against direct 9.63 and 36.94).
- **ar to zh: no significant difference.** Direct is slightly ahead in every round, but no round reaches p below 0.05. BLEU and chrF++ also put the two routes close together (23.06 and 16.76 for pivot against 22.43 and 15.85 for direct).
- The three rounds agree, so the result does not depend on which candidate is shown first or on whether the reference is shown.

## 2. How the judges agree with one another

The council is three models from three families on Cloudflare Workers AI: Llama 3.3 70B (Meta), gpt-oss-120b (OpenAI) and Mistral Small 3.1 (Mistral). Same prompt, same input, both orders, blind. It ran on the 50 reviewer items per direction, the same items the bilingual reviewers label. Claude's verdicts are restricted to those same 50 items below.

Rules fixed before the results were seen:
- A judge's verdict for an item is direct or pivot only if both orders pick the same system. If the two orders disagree, or either says tie, the verdict is tie (no stable preference). For Claude the two orders are rounds 1 and 2.
- Council verdict for one order: the system chosen by at least 2 of the 3 models, otherwise tie. Orders are then combined with the rule above.
- Kappa is Cohen's kappa over direct, pivot and tie.

Pairwise kappa on the 50 items (agreement counts are given for the Claude and council pair):

| Pair | ar to zh | zh to ar |
| --- | --- | --- |
| Claude and council | 0.744 (42 of 50) | 0.457 (34 of 50) |
| Claude and Llama | 0.681 | 0.419 |
| Claude and gpt-oss | 0.660 | 0.514 |
| Claude and Mistral | 0.422 | 0.338 |
| Llama and gpt-oss | 0.605 | 0.549 |
| Llama and Mistral | 0.476 | 0.495 |
| gpt-oss and Mistral | 0.316 | 0.439 |
| Llama and council | 0.875 | 0.743 |
| gpt-oss and council | 0.695 | 0.594 |
| Mistral and council | 0.503 | 0.738 |

- Agreement is substantial for ar to zh and moderate for zh to ar.
- Mistral is the least aligned with Claude, and in ar to zh it calls tie far more often (21 of 50 items against 6 for Claude), so it is the member most responsible for disagreements there.
- Council majority ties from a 1 to 1 to 1 split: 3 of 100 order verdicts in each direction.
- Label counts per judge (direct, pivot, tie) are in `judge/agreement.json`.

## 3. Disagreements between Claude and the council

From `judge/list_disagreements.py` (local CSVs, they contain FLORES+ text and are not committed):
- ar to zh: 8 of 50 items. 0 opposite choices; 4 Claude pivot against council tie, 2 Claude tie against council direct, 2 Claude direct against council tie.
- zh to ar: 16 of 50 items. 2 opposite choices (1 Claude direct against council pivot, 1 Claude pivot against council direct); the other 14 involve a tie.

So the judges rarely contradict each other. Almost all disagreement is about whether two translations are close enough to call a tie.

Reading of the individual disagreements (zh to ar, 16 items, read against the Chinese source, the English pivot sentence and the human reviewer label): Claude agreed with the reviewer on 9 of 16, the council on 3 of 16, and neither on 4. Both items where Claude and the council chose opposite systems (ids 21 and 255) went to Claude. In the 4 items where neither matched the reviewer, Claude had said tie and the council had picked a system the reviewer did not. The reviewer chose pivot in 6, direct in 7 and tie in 3 of the 16, so the disagreements do not point to a bias toward one route.

What the reading shows: in ids 21 and 659 the English middle step changed the meaning (best actor and best actress became best supporting actress twice; "unpopular" became "unreasonable") and the pivot Arabic copied the error, while the reviewer preferred direct. In id 543 both routes mistranslated the same term (the pivot gives "loopholes", direct gives "gap"), so the choice there is a close call. In ids 255 and 515 the two Arabic versions say the same thing, so a tie would also have been fair. Direct is not clean either: in id 21 it renders "respectively" as "for example". The ar to zh disagreements (8 items, none with opposite choices) have not been read.

## 4. Calibration against the bilingual reviewers

A bilingual reviewer labelled the same 50 items per direction without seeing any judge answer. The labelled sheets stay local because they contain FLORES+ text. Cohen's kappa between Claude and the reviewer: ar to zh 0.739 (agree on 42 of 50), zh to ar 0.449 (agree on 34 of 50). Council and reviewer: ar to zh 0.623 (38 of 50), zh to ar 0.248 (28 of 50). The kappa for each single judge is in `judge/agreement.json`. The reviewer labels (item IDs and choices only, no FLORES+ text) are in `judge/calibration_labels_ar-zh.csv` and `judge/calibration_labels_zh-ar.csv`. To rerun `judge/analyze_agreement.py` from a fresh clone, copy them to `judge/reviewer_labels_ar-zh.csv` and `judge/reviewer_labels_zh-ar.csv`.

## 5. Limits to state in the report

- The council is made of open weight models served on Cloudflare Workers AI. It is not a GPT, Gemini or Claude panel and must not be described as one.
- The council covers 50 items per direction, Claude covers 150.
- gpt-oss-120b is a reasoning model run with low reasoning effort through the Responses API; temperature 0 was set only for the other two members.
- Jev, the bonus judge, was not run because the bonus was dropped.
- The judge prompt v1 was checked only on FLORES+ dev and never changed after the devtest runs started.

# Contributions: Abdullah Tahir Saleem (Absa1eem), judging

Student number 2309015991. Role: Member 3, judging (README lists me as "Abudallah").

## What I built

- **Sealed A/B mapping** (`judge/make_mapping.py`, `tests/test_judge_mapping.py`): picks 150 FLORES+ devtest items per direction with seed 42 and decides which system (direct or pivot) is shown as A in round 1. Round 2 swaps A and B, round 3 reuses round 1. The full mapping was kept out of git until all three rounds were finished; only its SHA-256 was committed first (`judge/mapping.sha256`, `85118ce5e95f642ccd4344df56a6b45d2ae1c95fb2a39282998807298a836942`). After round 3 I committed the mapping (`judge/mapping_secret.json`), so anyone can run `py -3.12 judge/make_mapping.py verify` and check it against the hash.
- **Baseline LLM judge** (`judge/run_judge.py`, `tests/test_judge_run.py`): prompt v1 and the runner. Round 1 is blind (source plus two candidates), round 2 is the same items with A and B swapped, round 3 adds the human reference. Every call is a separate request, so no earlier answer can leak into a later one. The model is `claude-sonnet-5-5`, and the model id the API returns is logged on every line. The script resumes where it stopped.
- **Dev-only prompt check** (`judge/tune_dev.py`, `judge/dev_tuning_v1.json`): the prompt was checked on FLORES+ dev, never devtest. For 20 dev sentences per direction, the intact human reference was paired with a broken copy (cut in half, or the reference of a different sentence), in both orders.
- **Tools**: `judge/status.py` (tally and failure reasons), `judge/cf_check.py` (checks the Cloudflare Workers AI token), `judge/debug_reply.py` (shows one judge reply on the local console).
- **Log** (`judge/judgments.jsonl`): one line per call with direction, item id, round, which system was A and B, verdict, model id, prompt version, date and token counts. It holds no FLORES+ text, because the professor asked that source and reference text stay out of the public repo.
- **Reviewer sheets** (`judge/make_reviewer_sheet.py`, `judge/reviewer_items.json`, `tests/test_reviewer_sheet.py`): picks 50 of the 150 judged items per direction (seed 42) and writes blind CSV sheets with the source and the two candidates in the round 1 order, no system labels. Only the item ids are committed; the sheets contain FLORES+ text, are git ignored and were sent privately to the reviewer.
- **Council** (`judge/run_council.py`, `tests/test_council.py`, `judge/council_judgments.jsonl`): three models from three families on Cloudflare Workers AI, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/openai/gpt-oss-120b` and `@cf/mistralai/mistral-small-3.1-24b-instruct`. Same system prompt (the judge prompt v1) and the same input for all three, blind, both A/B orders, on the 50 reviewer items per direction (200 calls per model, 600 in total, 0 errors). The exact model id of every call is logged. The script estimates Neurons per call and stops cleanly if the free daily quota is reached.
- **Agreement analysis** (`judge/analyze_agreement.py`, `tests/test_agreement.py`, `judge/agreement.json`): pairwise Cohen's kappa between Claude, each council member and the council majority, per direction, plus the calibration kappa against the reviewer labels once they exist. The rules were fixed before the results were seen (see `judge/FINDINGS.md`).
- **Disagreement lister** (`judge/list_disagreements.py`): writes local, git ignored CSVs of the items where Claude and the council disagree, for reading.
- **Protected zip** (`judge/make_protected_zip.py`, `judge/flores_items_used.zip`): puts the 278 FLORES+ items used into an AES encrypted zip, as the professor asked. The password was typed at run time and emailed only to the professor; it is not in the repo.
- **Professor emails**: asked how to get Jev access and whether FLORES+ text may stay out of the repo (yes), then asked whether the council may use three vendors through Cloudflare Workers AI (yes, with five conditions: different model families, a tie rule decided in advance, same prompt and temperature 0, check the free budget first, state the limitation).

## Results (150 items per direction, direct against pivot, from `judge/status.py`)

| Direction | Round | Direct | Pivot | Ties | Two-sided sign test (ties excluded) |
| --- | --- | --- | --- | --- | --- |
| ar to zh | 1 blind | 76 | 61 | 13 | p = 0.23 |
| ar to zh | 2 swapped | 75 | 65 | 10 | p = 0.45 |
| ar to zh | 3 with reference | 79 | 58 | 13 | p = 0.09 |
| zh to ar | 1 blind | 52 | 95 | 3 | p = 0.0005 |
| zh to ar | 2 swapped | 47 | 97 | 6 | p < 0.0001 |
| zh to ar | 3 with reference | 45 | 103 | 2 | p < 0.0001 |

Dev check of prompt v1 (intact reference against a broken copy): ar to zh 19/19 and 19/19 parsable answers correct, zh to ar 20/20 and 20/20. The judge picked position A in 18 of 38 (ar to zh) and 20 of 40 (zh to ar) parsable answers, so there was no sign of position bias.

## Key findings

- **zh to ar: the pivot through English is judged better**, in all three rounds, and the margin grows slightly when the reference is shown.
- **ar to zh: no significant difference.** Direct is slightly ahead in every round, but the p-values (0.23, 0.45, 0.09) do not clear 0.05.
- Swapping A and B did not change the result, so the judge was not simply favouring a position.
- Ties are rare (2 to 13 per 150).

## Problems solved

- **636 of 900 first-run calls had no verdict.** Output averaged about 17 tokens per call against a cap of 20. The judge writes its reasoning before the JSON verdict, so the cap cut it off. I raised the cap to 400, then to 1500 after `status.py` (which records the stop reason) showed 134 calls still reaching 400. The prompt text did not change. Final state: 900 of 900 have a verdict.
- **Cost and budget.** I checked list prices before each rerun ($2 per million input and $10 per million output tokens for Sonnet 5.5) and kept the retries inside the credit.
- **Privacy.** Cloudflare Workers AI states that customer content is not used to train models, so the Cloudflare route is compatible with the FLORES+ terms. The free Gemini tier was not used because its terms allow training on submitted content.
- **Jev needed paid credits.** The Jev test calls on Cloudflare failed ("Please configure AI Gateway", "Insufficient unified billing credits"), because Jev is a partner model and is not covered by the free quota. The team dropped the bonus, so Jev was not run and no credit was bought. The council ran on the free quota (about 9,500 Neurons).
- **Windows setup.** Clone failures on a slow connection (used a partial sparse clone), line-ending noise after the clone (reset with `git checkout -- .`), and Python 3.15 as the default (used 3.12). See `docs/problems_log.md`.

## Council and agreement (50 reviewer items per direction, details in `judge/FINDINGS.md`)

- Claude against the council majority: kappa 0.74 (agree on 42 of 50) for ar to zh and 0.46 (34 of 50) for zh to ar.
- Council majority ties: 3 of 100 order verdicts per direction (1 to 1 to 1 splits).
- Claude and the council almost never contradict each other. They chose opposite systems on 0 items for ar to zh and 2 items for zh to ar; the other disagreements (8 and 16 items) involve a tie on one side.
- Calibration against the bilingual reviewer (labels collected by Aziz, who also reran `judge/analyze_agreement.py` and committed the ID and choice only copies in `judge/calibration_labels_*.csv`): Claude against the reviewer has kappa 0.739 (42 of 50) for ar to zh and 0.449 (34 of 50) for zh to ar. The council majority has 0.623 (38 of 50) and 0.248 (28 of 50). Claude is the better calibrated judge, and the zh to ar direction is the weak one for every judge.
- I read the 16 zh to ar disagreements next to the Chinese source, the English pivot sentence and the reviewer label (details in `judge/FINDINGS.md`). Claude matched the reviewer on 9, the council on 3 and neither on 4. In several items the English middle step changed the meaning and the pivot Arabic copied the error. The 8 ar to zh disagreements have not been read.

## Limitations

- The council uses three open weight models served on Cloudflare Workers AI. It is not a panel of GPT, Gemini or Claude flagship models and must not be described as one.
- The council ran on the 50 reviewer items per direction, not on all 150 judged items. Claude ran on all 150.
- `gpt-oss-120b` is a reasoning model called through the Responses API with low reasoning effort; temperature 0 was set for the other two members but not for this one.
- Jev (the bonus) was not run because the bonus was dropped by the team.
- The reviewer calibration depends on a small number of human labels and does not replace a large human evaluation.

# Problems log

Every problem we hit, newest first.

| Date | Member | Problem | What we did | Result |
| --- | --- | --- | --- | --- |
| 2026-12-11 | Amro | FLORES+ terms forbid re-hosting the text, but the course wants data in the repo | Committed frozen IDs, dataset revision and SHA-256 hashes; text downloaded and verified by `src/load_test.py` | Test set is reproducible without re-hosting it |
| 2026-12-11 | Amro | COMET needs `transformers<5` and `numpy<2`, which conflict with the main environment | Separate pinned `requirements-comet.txt` and its own virtual environment | Both environments install cleanly |

| 2026-12-12 | Amro | COMET crashed: its torchmetrics 0.10.3 imports `pkg_resources`, which setuptools 82+ removed | Pinned `setuptools==81.0.0` in `requirements-comet.txt` | COMET runs; all six systems scored |

| 2026-12-12 | Amro (found by Rafik) | The Chinese side of the training data has extra spaces (about 90k in News-Commentary, mostly after 。 where sentences were joined, and 32k in TED2020); the cleaning rules did not catch them | Kept `clean.py` and `train.tsv.gz` unchanged, because the committed adapter was trained on them and changing the data would break reproducibility; documented the problem and controlled for it in scoring | Metrics report both raw and punctuation-normalized scores; a fix in `clean.py` is the first step for any future retraining |
| 2026-12-12 | Rafik | The adapter learned to write Chinese punctuation (1,113 "。" in Arabic→Chinese) while base NLLB writes none, and FLORES+ references use Chinese punctuation, so BLEU and chrF++ reward the adapter for punctuation alone | `src/metrics.py` reports raw and punctuation-normalized BLEU/chrF++ (same normalization for outputs and references), bootstrap both ways, plus COMET, which barely reacts to punctuation | Raw BLEU stays the course floor; the normalized score shows how much of the adapter's gain is real translation |
| 2026-12-11 | Amro | Windows had Python 3.14, but the COMET environment needs numpy 1.26, which has no build for 3.14 | Used Python 3.14 for data work; COMET runs on Python 3.12 | Both environments documented in the README |
| 2026-12-11 | Amro | The repository folder was inside OneDrive, which tried to upload more than 1 GB of raw OPUS downloads | Kept the full downloads in the git-ignored `data/opus_download/`; only the committable copies go to `data/raw/` | Repo stays under GitHub's limits |
| 2026-12-13 | Abdullah | The first full judge run left 636 of 900 calls without a verdict | Output averaged about 17 tokens per call against a cap of 20, so the judge's written reasoning was cut off before its verdict. Raised the cap to 400, then to 1500 after `judge/status.py` showed 134 calls still hitting 400. The judge prompt text was not changed | All 900 calls have a verdict. Earlier failed attempts stay in `judge/judgments.jsonl` as `error` lines; `status.py` uses the last line per item |

| 2026-12-13 | Abdullah | `git clone` kept failing with "early EOF" on a slow connection | Used a partial sparse clone (`--depth 1 --filter=blob:none --sparse`) with only src, outputs, data/test, judge, contributions, docs, tests and results | Clone worked and the large training data was never downloaded |

| 2026-12-13 | Abdullah | After the clone, `git status` showed about 70 files as modified | Windows had converted line endings before `core.autocrlf` was set to false. Reset tracked files with `git checkout -- .` and staged only the files I wrote, by name | Commits contain only my files |

| 2026-12-13 | Abdullah | The Jev test calls on Cloudflare failed with "Please configure AI Gateway" and "Insufficient unified billing credits" | Jev is a partner model, so it is not covered by the free Workers AI quota. The team dropped the bonus, so Jev was not run and no credit was bought. The 12 failed calls stay in `judge/council_judgments.jsonl` as `error` lines for model `jev` and are ignored by the analysis | Council of three open weight models ran on the free quota (about 9,500 Neurons) |

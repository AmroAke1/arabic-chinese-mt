# Arabic ↔ Chinese machine translation: direct vs. English pivot

COE025 Project 4. We translate Modern Standard Arabic into Simplified Chinese, and Chinese into Arabic, with one multilingual model. We compare a direct route with a route through English, and we judge the outputs with automatic metrics, an LLM judge and bilingual human reviewers.

> **Status:** final submission. Every number in this README comes from committed files in `results/` and `judge/`.

## Who needs this translation

Arab traders buying in Yiwu and Guangzhou, Chinese companies working in the Gulf, and Arabic viewers of Chinese dramas. Most Arabic–Chinese translation today goes through English first. We test whether that pivot loses information that a direct translation keeps, such as Arabic dual and gendered addressees, and names that get respelled through English.

## Team

| Member | Role | GitHub |
| --- | --- | --- |
| Rafik | Model lead: NLLB direct and pivot runs, LoRA adapter | [r4fo](https://github.com/r4fo) |
| Amro | Data and metrics: test set, training data cleaning, BLEU / chrF++ / COMET | (added in `contributions/`) |
| Mohamed | Bonus experiments: names, facts as a graph, subtitles, cross-group test | (added in `contributions/`) |
| Abudallah | Judging: LLM judge, Jev, council of judges, Cohen's kappa | (added in `contributions/`) |
| Aziz | Presenter and integrator: README, reviewers, slides, submission | (added in `contributions/`) |

Each member's contribution is described in their own file in `contributions/`.

## Setup

Python 3.12 for both environments. NumPy 2.5 needs at least 3.12, and the COMET environment is also checked on 3.12.

```bash
pip install -r requirements.txt
huggingface-cli login     # needed for FLORES+, which is gated
```

COMET needs older versions of `transformers` and `numpy`, so it runs in its own environment:

```bash
python -m venv .venv-comet
.venv-comet/bin/pip install -r requirements-comet.txt
```

Seed: **42** everywhere (Python, NumPy, PyTorch, data sampling, A/B assignment).

## Baseline setup

| Part | Setting |
| --- | --- |
| Model | `facebook/nllb-200-distilled-600M` (revision hash recorded in each output file) |
| Language codes | `arb_Arab`, `zho_Hans`, `eng_Latn` for the pivot. FLORES+ calls Mandarin `cmn_Hans`; we map it to NLLB's `zho_Hans` |
| Direct route | `arb_Arab → zho_Hans` and `zho_Hans → arb_Arab`, one call each |
| Pivot route | `arb_Arab → eng_Latn → zho_Hans` and `zho_Hans → eng_Latn → arb_Arab`; the English string is saved |
| Decoding | Beam search, 4 beams, `do_sample=False`, same for every route |
| Test set | FLORES+ `devtest`, 1,012 aligned sentences, frozen before any output was produced |
| Floor metric | Corpus BLEU (sacreBLEU) |
| Judge | LLM judge in three rounds: blind, swapped, with reference |
| Calibration | Bilingual reviewers on a held-out subset; Cohen's kappa per direction |

## Models and runs

All routes run through one function, `translate()` in `src/translate.py`, so the route is the only thing that changes.

| | Setting |
| --- | --- |
| Checkpoint | `facebook/nllb-200-distilled-600M`, revision `f8d333a098d19b4fd9a8b18f94170487ad3f821d` |
| Target language | forced as the first generated token (`forced_bos_token_id`) |
| Decoding | beam search, 4 beams, `do_sample=False`, `max_new_tokens=256`, seed 42, batches of 16 sorted by length |
| Runs | `src/run_routes.py` on a Tesla T4 (Colab), 12 December 2026, transformers 5.27.0; every output line repeats these settings |
| Colab | `notebooks/nllb_baselines_colab.ipynb` and `notebooks/adapter_colab.ipynb` clone this repository themselves; nothing is uploaded by hand |

### LoRA adapter (bonus: our own tagged model)

`src/train_adapter.py` trains a LoRA adapter on the frozen NLLB checkpoint. Every training pair is used in both directions with NLLB's language tags (`arb_Arab`, `zho_Hans`), so one adapter serves ar→zh and zh→ar. The FLORES+ test set is never read during training.

| | Setting |
| --- | --- |
| Adapter | rank 16, alpha 32, dropout 0.05, on `q_proj`, `k_proj`, `v_proj`, `out_proj`: 4,718,592 trainable parameters (the base stays frozen); 18.9 MB in `adapter/` |
| Data | 50,000 pairs from `data/clean/train.tsv.gz` × 2 directions = 100,000 examples, at most 128 tokens per side; dev: 1,000 pairs × 2 |
| Training | 1 epoch (3,125 steps), learning rate 2e-4, 200 warm-up steps, batch 16 × 2, fp16, seed 42, Tesla T4 |
| Early stopping | dev loss every 500 steps, patience 3; it never triggered: dev loss fell at every check, from 2.317 (step 500) to 2.261 (step 3,125, the kept checkpoint), with gains under 0.002 at the end |
| Log | `adapter/train_log.json`: every setting and the dev loss by step |

Decoding with the adapter is the direct route with the same settings (`python src/run_routes.py --routes adapter`).

### What we found in the outputs

- **Chinese output stops at a comma.** Base NLLB ends 158 direct and 227 pivot ar→zh outputs (out of 1,012) with a comma: the decoder stops mid-sentence, a known weakness of this checkpoint for Chinese. The pivot is hit harder because its English → Chinese step is a second chance to stop. The adapter ends none of its outputs with a comma. See `docs/pivot_failures.md`.
- **The adapter changed the punctuation style.** It writes the Chinese full stop 。, which base NLLB never does, and spaces after commas, both learned from the training data. FLORES+ uses Chinese punctuation, so we score both raw and punctuation-normalized text (see Metrics).
- **Pivot failures traced through the English:** `src/trace_pivot.py` flags cut-off outputs, names left in Latin letters, lost numbers, loops and dropped content, and says whether step 1 or step 2 broke (`results/pivot_trace.csv`, `results/pivot_trace_summary.csv`). Ten checked cases are in `docs/pivot_failures.md`.

## Data

### Test set: FLORES+ (not stored in this repository)

[FLORES+](https://huggingface.co/datasets/openlanguagedata/flores_plus) is gated. Its terms forbid re-hosting it where web crawlers can reach it, and this repository is public. We therefore commit only:

- `data/test/frozen_ids.txt`: the 1,012 frozen sentence IDs
- `data/test/manifest.json`: the dataset revision and SHA-256 hashes of the IDs and of each side's text

`python src/load_test.py verify` downloads the text (after you accept the dataset terms) and checks it against the hashes. The download is cached in `data/test/flores_cache/`, which is git-ignored.

### Training data: OPUS Arabic–Chinese (stored in this repository)

Raw data from [OPUS](https://opus.nlpl.eu), Moses format. OpenSubtitles data comes from [opensubtitles.org](http://www.opensubtitles.org/).

| Corpus | OPUS version | Pairs in OPUS | Committed in `data/raw/` |
| --- | --- | --- | --- |
| News-Commentary (ar–zh) | v16 | 77,716 | All pairs |
| TED2020 (ar–zh_cn) | v1 | 395,305 | All pairs |
| OpenSubtitles (ar–zh_cn) | v2018 | 7,813,702 | Whole movies chosen at random (seed 42) up to 300,000 pairs |

The full downloads are over GitHub's 100 MB limit, so they stay in `data/opus_download/` (git-ignored). `src/prepare_raw.py` copies them into `data/raw/<corpus>.tsv.gz` without changing the text (tab characters become spaces so the TSV stays valid). OpenSubtitles keeps whole movies so subtitle scenes stay intact.

`src/clean.py` turns `data/raw/` into `data/clean/`. Each rule fixes a real problem: subtitle markup, empty lines, wrong language or script, over-long lines, misaligned pairs (length ratio), overlap with the FLORES+ test set, and duplicates. An optional LaBSE similarity check removes pairs whose meanings don't match. Every removed or fixed pair is listed with its reason in `data/cleaning_log.csv.gz`, and counts per rule are in `data/clean/stats.json`. The training set takes 25,000 News-Commentary, 20,000 TED2020 and 5,000 OpenSubtitles pairs, plus a 1,000-pair dev set.

We do not use the UN Parallel Corpus because another group trains on it.

## Metrics and why they fit

- **Corpus BLEU** is the course floor. It is weak for our pair. Arabic is morphologically rich, so one word can carry a pronoun, a preposition and number, and a correct variant gets no credit. Chinese has no spaces, so BLEU needs a Chinese tokenizer (sacreBLEU `zh`); for Arabic output we use `13a`.
- **chrF** scores character n-grams only, and **chrF++** adds word bigrams. Both give partial credit for Arabic inflections. chrF++ finds words by splitting on spaces, which works for Arabic but not for Chinese: Chinese has no spaces, so each sentence becomes one or two giant "words" and the word part scores near zero. We therefore read **chrF for Chinese output** (Arabic → Chinese) and **chrF++ for Arabic output** (Chinese → Arabic). Both are in `results/metrics.csv`.
- **Punctuation-normalized scores** (`*_norm`): the LoRA adapter learned to write Chinese punctuation (`。`) and base NLLB did not, so raw scores partly reward punctuation. `src/metrics.py` also scores outputs and references after unifying punctuation and removing spaces next to Chinese characters. Raw BLEU stays the course floor.
- **COMET** (`Unbabel/wmt22-comet-da`) compares meaning with a neural model, so a correct paraphrase is not punished.
- **LLM judge with human calibration** checks what the metrics cannot: who did what to whom, names, numbers and negation.

## Repository layout

| Path | What it holds |
| --- | --- |
| `README.md` | This file |
| `LICENSE` | MIT license for our code. Datasets keep their own licenses |
| `requirements.txt` | Pinned packages for everything except COMET |
| `requirements-comet.txt` | Pinned packages for the separate COMET environment |
| `.gitignore` | Keeps caches, the FLORES+ download and Python bytecode out of git |
| `contributions/` | One file per member: `<NAME>_<STUDENT_ID>_<GITHUB_USERNAME>.md` |
| `data/raw/` | Training data from OPUS, text unchanged, one `.tsv.gz` per corpus |
| `data/clean/` | Cleaned training and dev sets, plus `stats.json` with counts per rule |
| `data/cleaning_log.csv.gz` | Every removed or fixed pair, with the rule that caught it |
| `data/test/` | Frozen FLORES+ test IDs and manifest (text not stored, see above) |
| `src/` | Code: test-set loader, translation, cleaning, metrics, adapter training |
| `judge/` | Judge prompts, the sealed A/B mapping, judgments for all rounds, agreement and calibration results |
| `bonus/names/` | Hard-language set: names that are also ordinary words |
| `bonus/facts_graph/` | Facts translated through an entity–relation graph |
| `bonus/subtitles/` | Subtitle scenes with a dramatic reveal |
| `bonus/cross_group/` | Cross-group test written for another group (not exchanged) |
| `adapter/` | The trained LoRA adapter (`adapter_model.safetensors`, `adapter_config.json`) and `train_log.json` |
| `outputs/` | Every model output as JSONL, named `<ar-zh or zh-ar>_<direct, pivot or adapter>.jsonl`, one line per test item with at least `id` and `output` (pivot files also keep `english_pivot`), plus settings, seed and date |
| `results/` | Tables produced by scripts only. Never edited by hand |
| `notebooks/` | Notebooks that run without manual file uploads |
| `tests/` | Tests for the data pipeline and the evaluation |
| `docs/problems_log.md` | Problems we hit and how we solved them |
| `docs/pivot_failures.md` | Ten pivot failures traced through the saved English, and the cut-at-comma counts per route |

Empty folders hold a `.gitkeep` file so git keeps them. It is deleted once the folder has real files.

## Reproduce

```bash
python src/load_test.py verify      # check the frozen test set (also caches it for clean.py)
python src/run_routes.py            # NLLB direct and pivot, both directions -> outputs/ (GPU; or notebooks/nllb_baselines_colab.ipynb)
python src/train_adapter.py         # LoRA adapter on data/clean/ -> adapter/ (GPU; or notebooks/adapter_colab.ipynb)
python src/run_routes.py --routes adapter   # adapter outputs -> outputs/<ar-zh|zh-ar>_adapter.jsonl
python src/trace_pivot.py           # flag pivot failures and count failure types per route -> results/pivot_trace*.csv (no GPU)
python src/prepare_raw.py           # data/opus_download/ -> data/raw/  (needs the OPUS downloads)
python src/clean.py                 # data/raw/ -> data/clean/ and data/cleaning_log.csv.gz
python src/metrics.py               # outputs/ -> results/metrics.csv, results/significance.csv
.venv-comet/bin/python src/comet_score.py   # outputs/ -> results/comet.csv (COMET environment)
pytest                              # run the tests
```



## Results

Numbers below are copied from `results/metrics.csv`, `results/comet.csv`, `judge/FINDINGS.md` and `results/bonus/summary.md`. Raw BLEU is the course floor. "Norm" means punctuation-normalized (see `docs/problems_log.md`).

### Automatic metrics (1,012 FLORES+ devtest sentences)

| Direction | System | BLEU | BLEU norm | chrF++ | chrF++ norm | COMET |
| --- | --- | --- | --- | --- | --- | --- |
| ar to zh | adapter | 25.46 | 28.31 | 17.09 | 24.29 | 0.7784 |
| ar to zh | direct | 22.43 | 27.03 | 15.85 | 23.32 | 0.7669 |
| ar to zh | pivot | 23.06 | 27.69 | 16.76 | 23.71 | 0.7640 |
| zh to ar | adapter | 9.53 | 10.92 | 37.58 | 38.28 | 0.7974 |
| zh to ar | direct | 9.63 | 10.96 | 36.94 | 37.56 | 0.7875 |
| zh to ar | pivot | 11.04 | 12.65 | 39.11 | 39.77 | 0.8058 |

- zh to ar: the English pivot is best on every metric.
- ar to zh: direct and pivot are close. The adapter has the highest BLEU, but part of its gain is punctuation: the gap to direct shrinks from 3.03 BLEU (raw) to 1.28 (normalized).

### LLM judge (Claude, 150 items per direction, 3 rounds)

| Direction | Round | Direct wins | Pivot wins | Ties | p |
| --- | --- | --- | --- | --- | --- |
| ar to zh | 1 blind | 76 | 61 | 13 | 0.23 |
| ar to zh | 2 swapped | 75 | 65 | 10 | 0.45 |
| ar to zh | 3 reference | 79 | 58 | 13 | 0.09 |
| zh to ar | 1 blind | 52 | 95 | 3 | 0.0005 |
| zh to ar | 2 swapped | 47 | 97 | 6 | below 0.0001 |
| zh to ar | 3 reference | 45 | 103 | 2 | below 0.0001 |

- zh to ar: the pivot is clearly better in all three rounds, which agrees with the metrics.
- ar to zh: no significant difference. Direct is slightly ahead in every round.
- The three rounds agree, so the result does not depend on the order of A and B or on showing the reference.

### Judge agreement and calibration

- Cohen's kappa between Claude and a 3-model council (Llama 3.3 70B, gpt-oss-120b, Mistral Small 3.1), on 50 items per direction: 0.744 for ar to zh and 0.457 for zh to ar. Judges rarely contradict each other; most disagreement is about whether two translations are close enough to call a tie.
- Calibration kappa against a bilingual human reviewer, on the same 50 items per direction: ar to zh 0.739 (agree on 42 of 50), zh to ar 0.449 (agree on 34 of 50). The reviewer did not see any judge answer. The reviewer labels (item IDs and choices only, no FLORES+ text) are in `judge/calibration_labels_*.csv`; the full sheets stay local. The numbers come from `judge/analyze_agreement.py` and are saved in `judge/agreement.json`.
- Jev was not run because the bonus was dropped.

### Bonus experiments (`results/bonus/summary.md`)

| Test | direct | pivot |
| --- | --- | --- |
| Names turned into English, then spelled out (of 100) | 2 | 15 |
| Fact relations kept, ar to zh (of 39) | 22 | 25 |
| Subtitle reveals kept (of 16) | 2 | 1 |

## License

Our code is under the MIT license (see `LICENSE`). FLORES+ is CC BY-SA 4.0. OPUS corpora keep their original licenses.

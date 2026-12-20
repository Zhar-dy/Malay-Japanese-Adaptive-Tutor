# Malay–Japanese Adaptive Tutor

Final Year Project (FYP) for an adaptive Japanese language tutoring system designed for Malaysian learners, curated and developed by **Zhardyz**.

The planned system combines Retrieval-Augmented Generation (RAG), Japanese sentence-difficulty classification, and adaptive teaching strategies to provide explanations in Malay. Learners will be able to use Malay, English, and Japanese.

**Current phase:** Processed datasets published. The grammar RAG prototype runs as a local web app: OpenJLPT-Malay grammar entries are embedded into a local SQLite index, and a FastAPI backend retrieves them and generates Malay explanations with source citations through a local Ollama model. The practice screen gives tiered hints (Tier 1 → 2 → 3), a Japanese BERT classifier checks sentence levels, VOICEVOX reads the corrected sentence aloud, and a lecturer evaluation page runs the 10 evaluation cases with a RAG and level inspector, saved runs for replay, and CSV/JSON/print export. The expert evaluation with a Japanese-language lecturer is next. No learning-effectiveness results are claimed.

## What Works Now

| Part | What it does | Where |
| --- | --- | --- |
| Grammar index | 526 main OpenJLPT-Malay grammar entries plus 1 supplementary word-order rule written for this project, embedded with `embeddinggemma:300m` (768 dimensions) in SQLite | `scripts/rag/build_grammar_index.py`, `data/supplementary/` |
| Query rewriting | Before searching, the model names the grammar points that are wrong or missing in the learner's sentence, and each is searched too | `backend/app/services/rewrite.py` |
| Command-line tutor | Search the index, or ask a question and get a Malay explanation | `scripts/rag/` |
| Web API | `POST /api/search` (retrieval only), `POST /api/ask` (retrieval and a Malay answer with `[S1]`-style citations), `GET /api/health` (status of Ollama, the index, and the optional parts), `GET /api/eval/cases` (the evaluation cases) | `backend/app/` |
| Scaffolding | `POST /api/practice/start`, `POST /api/practice/{id}/turn` and `GET /api/practice/{id}`: each wrong attempt or "still stuck" request moves the learner from Tier 1 (general cue) to Tier 2 (specific cue) to Tier 3 (full correction). The tier is chosen by backend code, not by the model; a leak guard stops Tiers 1–2 from giving away the answer. For evaluation cases, the hints are guided by the case's validated answer | `backend/app/routers/practice.py`, `backend/app/services/` |
| Adaptation across sentences | In a practice session, after 2 sentences in a row solved with at most one hint, the next Petunjuk 1 is one short sentence (support fading), and the page suggests the next JLPT level; after 2 full corrections in a row, it suggests the level below. Nothing changes unless the learner accepts (`POST /api/practice/session/{id}/level`). Off for the evaluation cases, so every case runs the same way | `backend/app/services/adapt.py` |
| Evaluation cases | 10 N5 learner-error cases (word order, particles, politeness, copula, and more), each with an intended meaning, a learner sentence, and accepted answers. Draft, pending lecturer validation | `data/eval/cases.json` |
| Romaji | Automatic romaji (Janome word splitting + pykakasi), labelled "auto"; also `POST /api/annotate` for any Japanese text | `backend/app/services/romaji.py` |
| Web page | Two modes: **Latihan ayat** (a practice chat that shows the hints tier by tier, the corrected sentence with romaji, and clickable `[S1]` sources) and **Tanya tatabahasa** (a free grammar question). A status bar shows whether Ollama, the index, the classifier and VOICEVOX are available | `frontend/` |
| Japanese audio | Text-to-speech through a local VOICEVOX engine (`POST /api/tts`, WAV cached on disk). The corrected sentence has a play button, and Japanese words inside hints can be clicked to hear them and see their romaji. Without VOICEVOX, the browser's Japanese voice is used and labelled. Optional | `backend/app/services/tts.py`, `frontend/js/audio.js` |
| Lecturer evaluation page | `evaluate.html` runs each of the 10 cases tier by tier with fixed settings (N5, seed 259) and shows, for every reply, the retrieved sources and scores, the BERT levels, the scaffold state, the model version and the full prompt and raw output. Saved runs (`scripts/eval/run_cases.py`) can be replayed without calling the model. Export: one row per case × tier as CSV (`GET /api/export/eval.csv`), one item as JSON, and a print layout with one case per page | `frontend/evaluate.html`, `backend/app/services/evalruns.py`, `backend/app/services/export.py` |
| Log | Every answer and practice turn is saved locally with its sources, prompt, model version, and timings | `data/app/tutor.sqlite3` (not in Git) |
| BERT level check | `tohoku-nlp/bert-base-japanese-v3` fine-tuned on Google Colab on the WJTSentDiL subset to predict a sentence's JLPT level (N5–N1). The app runs it on CPU (`POST /api/level`, about 30–90 ms per sentence) to estimate the level of the learner's sentence and of the tutor's Tier 3 sentence, and warns when the tutor's sentence is above the learner's level. Optional: without the model the app still runs | `notebooks/train_jlpt_bert_colab.ipynb`, `backend/app/services/level.py` |
| Tests | 234 automated tests. Ollama, the index and VOICEVOX are faked, except in the 4 RAG tests, which need the built index | `tests/` |

Everything runs on the local machine. Retrieval covers grammar only for now; vocabulary is published but not indexed.

### Results so far

- **Retrieval on the 10 evaluation cases:** the relevant grammar rule was found for 3 of 10 cases with plain similarity search, and for 8 of 10 after adding query rewriting and the supplementary rule. This is the author's own marking on the project's 10 cases, not a general benchmark.
- **BERT sentence-difficulty classifier:** 87.6% accuracy and 0.876 macro-F1 on the 9,945-sentence held-out test split (98.6% within one level). The labels are silver labels from the upstream classifier, so this measures agreement with those labels, not with human JLPT judgements.
- **Manual scaffolding run (5 of the 10 cases, author's own marking):** every case went Tier 1 → Tier 2 → Tier 3 as designed, the leak guard found no leaked answers, and a correct answer was confirmed in about 3 seconds without calling the model. The corrected sentence at Tier 3 was right in 5 of 5 cases (it is the validated answer), but the model's explanation of the error was wrong in 2 of 5, and Tier 2 cited no source in 3 of 5. A reply takes about 20–60 seconds on a 4 GB GPU.
- **Saved run of all 10 cases (draft cases, author's own marking):** every case went Tier 1 → 2 → 3 with no errors, in about 19 minutes. For the evaluation cases the model is given the case's validated error type; with that, its error label matched in 10 of 10 (4 of 10 before) and every Tier 2 hint cited a source (4 of 10 before). No answer leaked at Tiers 1–2. The Tier 3 sentence was the model's own and correct in 9 of 10; in the other case the validated answer was shown instead. The BERT check put every sentence at N5. Remaining weakness: in 5 of 10 cases at least one explanation contained a wrong grammar statement (for example calling 〜ている a past form, or suggesting 〜ませんか for a plain question). Tier 1 took about 62 seconds on average (including query rewriting), Tiers 2–3 about 21–29 seconds.
- Tutor answer quality has not been formally evaluated yet; an expert evaluation with a Japanese-language lecturer is planned.

## Getting Started

On a new device, follow the checklist at the top of [docs/RUNNING.md](docs/RUNNING.md).

1. Download the grammar data and build both indexes, then try the command-line scripts: [docs/RAG_SETUP.md](docs/RAG_SETUP.md).
2. Start the web app: [docs/RUNNING.md](docs/RUNNING.md).

Requirements: Python 3.11–3.14 (64-bit) and [Ollama](https://ollama.com) with the `embeddinggemma:300m` and `qwen3.5:4b` models. The web app's Python packages are listed in `requirements-web.txt`, and the optional BERT level check's in `requirements-classifier.txt`; the command-line scripts use only the standard library. The BERT notebook runs on Google Colab and installs its own packages. Development so far was done on Windows with a 4 GB GPU, where the generation model runs partly on the CPU.
Development uses Python 3.14. Python 3.15 runs the web app but not the BERT level check, because `fugashi` (MeCab word splitting for the Japanese BERT tokenizer) has no Windows build for 3.15 yet.

## Repository Layout

```text
backend/app/           FastAPI app: settings, API routes, Ollama client, prompts, log
backend/app/services/  Scaffolding, judge, leak guard, query rewriting, romaji, storage
frontend/              Practice chat and ask page (HTML, CSS, JavaScript modules)
scripts/rag/           Index builder, search, and command-line tutor (reused by the backend)
scripts/eval/          Retrieval audit and structured-output checks
scripts/openjlpt/      OpenJLPT-Malay preparation and validation
scripts/wjtsentdil/    WJTSentDiL subset preparation and validation
notebooks/             BERT sentence-difficulty training notebook (Google Colab)
tests/                 Automated tests
docs/                  Setup and running guides
data/eval/             The 10 evaluation cases
data/supplementary/    The supplementary grammar rule and its retrieval chunk
data/                  Dataset notes (processed data, indexes, and logs are not in Git)
```

## Published Datasets

| Dataset | Purpose | Release |
| --- | --- | --- |
| OpenJLPT-Malay | Malay-localized vocabulary, grammar, and retrieval chunks for the RAG knowledge base | [Hugging Face](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay) |
| WJTSentDiL project subset | Cleaned Japanese sentences with inherited JLPT silver labels for BERT sentence-difficulty experiments | [Hugging Face](https://huggingface.co/datasets/zhardyz/malay-japanese-adaptive-tutor-wjtsentdil) |

These are derivative datasets prepared for this project. Original sources and contributors retain their respective rights. Each release includes its dataset card, licence, attribution notices, citation information, and data manifest.

## Project Goals

- Support Japanese learning for Malaysian learners.
- Accept Malay, English, and Japanese input.
- Retrieve vocabulary and grammar appropriate to the learning activity.
- Provide explanations in Malay.
- Use sentence-difficulty predictions alongside learner responses and performance to inform adaptive support.
- Evaluate retrieval quality, classification performance, and the completed tutoring prototype.

A sentence's predicted JLPT difficulty is not, by itself, a measurement of a learner's proficiency. Learner-level assessment and adaptation require separate design and evaluation.

## Data Preparation and Publication

### OpenJLPT-Malay

[OpenJLPT-Malay](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay) is an AI-assisted Malay localization and RAG preparation of [OpenJLPT](https://github.com/evanclan/OpenJLPT), covering community-estimated JLPT levels N5–N1.

| File | Contents | Count |
| --- | --- | ---: |
| `vocabulary.ms.json` | Vocabulary master with Malay meanings and example translations (examples include romaji) | 7,809 records |
| `grammar.rag.json` | Grammar master with Malay meanings, explanations, formation rules, and examples (examples include romaji) | 526 records |
| `vocabulary.rag.jsonl` | Vocabulary and example retrieval chunks | 21,419 chunks |
| `grammar.rag.jsonl` | Grammar and example retrieval chunks | 2,052 chunks |
| `example_attribution.csv` | Vocabulary-example mappings to upstream Tatoeba sentence links | 13,610 mappings |
| `human_review_sample.csv` | The 150 examples in the human review sample | 150 rows |

Example coverage:

- Vocabulary: 13,610 examples across 7,206 of 7,809 records; 603 records have no examples.
- Grammar: 1,526 examples across all 526 records.

Preparation includes schema standardization, Malay localization, targeted grammar corrections, a content-safety cleanup, romaji for every example sentence, and generation of separate retrieval chunks. Romaji is automatically generated and has not been manually checked. Programmatic checks cover required fields, ID uniqueness, meaning alignment, parent links, chunk hashes, and consistency between master records and retrieval chunks.

The master JSON files remain the source of truth. RAG chunks are ready for embedding and indexing; they are not embedding vectors or an existing vector database.

**Status:** Published for RAG prototyping. Structural validation does not establish complete linguistic accuracy.

### WJTSentDiL Project Subset

The [published subset](https://huggingface.co/datasets/zhardyz/malay-japanese-adaptive-tutor-wjtsentdil) contains **99,381 Japanese sentences**, retained from an initial class-balanced sample of 100,000 [WJTSentDiL](https://huggingface.co/datasets/bennexx/WJTSentDiL) sentences.

Conservative cleanup excluded or quarantined 472 rows, and a later content-safety pass removed 147 sentences with sexual or vulgar content. Retained sentences and labels were preserved, and rows stayed in their original splits.

| Split | N5 | N4 | N3 | N2 | N1 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | 15,886 | 15,949 | 15,970 | 15,938 | 15,753 | 79,496 |
| Validation | 1,984 | 1,995 | 1,999 | 1,998 | 1,964 | 9,940 |
| Test | 1,993 | 1,991 | 2,000 | 1,997 | 1,964 | 9,945 |
| **Total** | **19,863** | **19,935** | **19,969** | **19,933** | **19,681** | **99,381** |

Each CSV contains `sentence` and `level` columns. The classes remain approximately balanced after cleaning; no rebalancing was applied.

Validation covers nonempty values, valid N1–N5 labels, exclusion accounting, preservation of retained text and labels, and duplicate checks within and across splits using exact, NFKC, and punctuation/symbol/whitespace-stripped comparison keys. These checks do not rule out every paraphrase or document-level overlap.

**Label provenance:** The labels were generated by the upstream classifier. They are silver labels, not human-annotated ground truth. Fine-tuning on them is pseudo-label training; performance on the held-out test split measures agreement with those labels.

**Status:** Published for Japanese BERT sentence-difficulty experiments. Independent, reviewed sentence-level evaluation is needed before making stronger claims about JLPT correctness. Grammar-item or vocabulary-item levels should not automatically be treated as difficulty labels for their full example sentences.

## AI Assistance and Review

Most data-preparation work was AI-assisted. Gemini, ChatGPT/Codex, and Claude (Anthropic) supported localization, proposed corrections, scripts, validation, RAG formatting, and documentation. Exact tool/model provenance was not recorded for every entry.

For OpenJLPT-Malay, 150 randomly sampled example sentences (30 per JLPT level; 24 vocabulary and 6 grammar) were manually reviewed against the Japanese, with only minor issues noted. That is about 1% of the roughly 15,100 examples, so the rest is reviewed by AI and programmatic checks only. The dataset card records this review and the programmatic validation. Neither release is claimed to be fully human-verified. Translation, nuance, reading, sentence-boundary, and inherited label errors may remain.

The application code (RAG scripts, web backend, and tests) was also written with AI assistance, and each part was run and tested by the author. Exact tool provenance was not recorded for every file.

## Data Pipeline

```text
OpenJLPT
  → Schema standardization and Malay localization
  → Targeted corrections, content-safety cleanup, and structural validation
  → Romaji added to example sentences
  → Vocabulary / grammar masters and retrieval chunks
  → Published OpenJLPT-Malay release
  → Embedding and SQLite vector index (main grammar entries + 1 supplementary rule)
  → RAG retrieval and Malay explanations (command-line prototype)
  → Local web app: search, ask, and answer logging (bare ask page)
  → Query rewriting for retrieval (3/10 → 8/10 on the evaluation cases)
  → Tiered scaffolding in the web tutor [done: Tiers 1–3, practice screen]
  → Japanese audio with VOICEVOX [done]
  → Lecturer evaluation mode with saved runs and export [done]
  → Expert evaluation [next]
  → Vocabulary retrieval [planned]

WJTSentDiL
  → Initial balanced 100,000-sentence sample and splits
  → Conservative exclusions and validation
  → Content-safety cleanup (147 rows removed)
  → Published 99,381-sentence subset
  → Japanese BERT fine-tuning on Google Colab [done: 87.6% test accuracy on silver labels]
  → Connection to the web app as a level check [done: runs on CPU in the practice mode]
  → Independent evaluation [planned]
```

## Development Roadmap

1. ~~Embed and index the OpenJLPT grammar retrieval chunks.~~ Done for the 526 main grammar entries; vocabulary is not indexed yet.
2. ~~Build a command-line RAG prototype.~~ Done; retrieval quality has not been formally evaluated yet.
3. ~~Wrap the RAG pipeline in a local web application (FastAPI backend, static frontend).~~ Done as a bare version: search and ask endpoints, one ask page, and answer logging. Answer quality has not been evaluated yet.
4. ~~Build tiered scaffolding (general cue → specific cue → full correction) driven by the learner's attempts.~~ Done: the tier logic, answer judge, leak guard, all three tiers, and the practice screen. Hint quality has not been formally evaluated yet.
5. ~~Fine-tune and evaluate a Japanese BERT sentence-difficulty classifier using Google Colab as the training environment.~~ Training, the held-out test, and running it on CPU inside the app (as a level check on learner and tutor sentences) are done.
6. ~~Add Japanese text, Romaji, and Japanese Text-to-Speech using VOICEVOX.~~ Done: romaji on corrected sentences and clicked words, VOICEVOX audio with a browser-voice fallback.
7. ~~Build a lecturer evaluation mode~~ Done: the evaluation page, saved runs with replay, and export. Evaluating the completed prototype with a Japanese-language lecturer is next.

Planned features are development goals, not claims of completed implementation.

## Sources, Attribution, and Licensing

### OpenJLPT-Malay

Credit [OpenJLPT contributors and Evan Clan](https://github.com/evanclan/OpenJLPT), together with the upstream sources identified in the release:

- Electronic Dictionary Research and Development Group (EDRDG) for JMdict.
- Jonathan Waller for JLPT resources and level assignments.
- Tatoeba contributors for vocabulary example sentences.
- OpenJLPT contributors for grammar content and corrections.

See the release's [NOTICE.md](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay/blob/main/NOTICE.md), [upstream notice](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay/blob/main/UPSTREAM_NOTICE.md), and [example attribution mappings](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay/blob/main/example_attribution.csv).

### WJTSentDiL

Credit **Enrico Benedetti, Akiko Aizawa, and Florian Boudin**, the [original WJTSentDiL dataset](https://huggingface.co/datasets/bennexx/WJTSentDiL), and their [ACL 2024 paper](https://aclanthology.org/2024.acl-srw.55/). The corpus includes text from Japanese Wikipedia, jpWaC-L, and Tatoeba; their contributors and source-specific terms remain applicable.

The sampled rows do not preserve original article URLs, source sentence IDs, or contributor names. This attribution gap is documented in the [release notice](https://huggingface.co/datasets/zhardyz/malay-japanese-adaptive-tutor-wjtsentdil/blob/main/NOTICE.md); documentation does not itself recover missing source-level provenance.

### Reuse

Both dataset releases carry a **CC BY-SA 4.0** designation with applicable upstream rights and attribution conditions preserved. Consult each release's licence and notices before redistribution or adaptation. Dataset licensing does not automatically determine the licence of this repository's software.

When reusing the data, credit both the original sources and **Zhardyz** for the derivative preparation, link to the relevant release, and indicate your changes. No endorsement by the original data providers, JLPT organizers, or AI-tool providers is implied.

# Running the Web App

How to start the local web tutor. For building the grammar index and the command-line
scripts, see [RAG_SETUP.md](RAG_SETUP.md).

## New device: everything in order

1. Install Python 3.14 (64-bit) and [Ollama](https://ollama.com), then clone the repository.
2. Create the virtual environment and install the packages (section 1 below).
3. Pull the two models (section 1 below).
4. Download `grammar.rag.jsonl` (RAG_SETUP.md, step 3.1).
5. Build **both** indexes: the main one (step 3.2) and the supplementary one (step 3.3).
6. Run the tests: `.venv\Scripts\python.exe -m unittest discover -s tests` (all should pass).
7. Optional (BERT level check): put the trained model in `models\jlpt-bert\` (section 1).
8. Start the app (section 2 below) and open `/api/health`: the index should show 527 entries
   (526 main + 1 supplementary).

## 1. One-time setup

Requirements: Windows 10/11, Python 3.11–3.14 (64-bit), [Ollama](https://ollama.com), and
both grammar indexes already built (`data/indexes/grammar.sqlite3` and
`grammar_extra.sqlite3`, see RAG_SETUP.md).

Development uses **Python 3.14**. Python 3.15 runs the web app but not the BERT level check:
`fugashi` (MeCab word splitting for the Japanese BERT tokenizer) has no Windows wheel for 3.15
yet. The level check's `torch` needs Python 3.11 or newer.

```powershell
# Create and activate a virtual environment with Python 3.14
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1

# Install the web dependencies
pip install -r requirements-web.txt

# Optional: the BERT level check (torch CPU build, about 1 GB)
pip install -r requirements-classifier.txt

# Download the two models
ollama pull embeddinggemma:300m
ollama pull qwen3.5:4b

# Create your settings file (every setting is optional)
Copy-Item .env.example .env
```

**BERT level check (optional).** Download the `final` folder that the Colab notebook saved
in Google Drive (`My Drive/jlpt-bert/final`) and put its files in `models\jlpt-bert\`
(`config.json`, `model.safetensors`, `metrics.json`, the tokenizer files). The
`checkpoint-…` folders are not needed. Without the model or `requirements-classifier.txt`,
the app still runs and the **Pengelas** dot stays grey.

## 2. Start the app

1. Make sure Ollama is running (llama icon in the Windows tray, or `ollama list` works).
2. Start the server from the project folder:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

3. Open the pages:

| URL | What it is |
| --- | --- |
| http://127.0.0.1:8000/ | The tutor page: practice chat (Latihan ayat) and grammar questions (Tanya tatabahasa) |
| http://127.0.0.1:8000/docs | Interactive API documentation |
| http://127.0.0.1:8000/api/health | Status of Ollama, the index, the classifier and VOICEVOX |

Stop the server with `Ctrl + C`. Add `--reload` while developing so the server restarts
when a `.py` file changes. Changes to `.env` need a manual restart.

## 3. Using the tutor page

The top bar has four status dots, refreshed every minute (hover a dot for details):
**Ollama** and **Indeks** must be green; **Pengelas** (the level classifier) and **VOICEVOX**
are grey until Phase 3 and are not needed yet.

**Latihan ayat (practice).** The page is set for N5 learners.

1. Type what you want to say (Malay or English) and your Japanese sentence, choose the
   explanation language, and press **Hantar cubaan** (or `Ctrl + Enter`).
2. A wrong sentence gets **Petunjuk 1** (where to look). Send a new attempt, or press
   **Saya masih keliru** to get the next hint without a new sentence: **Petunjuk 2** (the rule
   and an example from the sources), then **Pembetulan penuh** (the correct sentence with
   romaji and meaning). A correct sentence gets **Betul!**.
3. Under each reply: who judged the sentence (`judged_by`), warnings, and the leak-guard
   result. Click a `S1` chip to read that grammar source in the side panel.
4. Once the item is solved or fully corrected, the buttons lock; press **Ayat baharu** for the
   next sentence.

A reply takes about 20–60 seconds on a 4 GB GPU (the first one of an item also runs query
rewriting). A sentence typed by hand has no reference answer, so the model alone judges it;
the 10 evaluation cases (`case_id` in the API) are judged against their validated answers.

**Tanya tatabahasa (ask).** A free grammar question, answered from the grammar sources.

Every turn, including failed ones, is saved in `data/app/tutor.sqlite3`. Read one item back
with `GET /api/practice/{item_id}` (the `item_id` is in each practice response).

## 4. Evaluation scripts

Run from the project folder with Ollama open. Output goes to `data/app/eval_runs/`
(git-ignored).

```powershell
# Which grammar rules retrieval finds for each of the 10 cases (no answer generation)
.venv\Scripts\python.exe scripts\eval\audit_retrieval.py
.venv\Scripts\python.exe scripts\eval\audit_retrieval.py --rewrite

# Does the model return valid JSON for a scaffolding tier?
.venv\Scripts\python.exe scripts\eval\check_structured_output.py --tier 1 --runs 3
```

## 5. Settings (`.env`)

| Setting | Default | Meaning |
| --- | --- | --- |
| `LLM_MODEL` | `qwen3.5:4b` | Ollama model used for answers |
| `LLM_KEEP_ALIVE` | `10m` | How long the model stays loaded after an answer. `0` unloads it every time, like the CLI |
| `INDEX_PATH` | `data/indexes/grammar.sqlite3` | Grammar index |
| `APP_DB_PATH` | `data/app/tutor.sqlite3` | Log of every answer (git-ignored) |

See `.env.example` for all settings.

## 6. Run the tests

Most tests fake Ollama and the index, so they need neither:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

`test_rag.py` uses the real local index.

## 7. Troubleshooting

| Problem | Likely cause and fix |
| --- | --- |
| `503 Cannot reach Ollama` | Ollama is not running. Open it and retry |
| `502 Ollama returned HTTP 500` | Often a request sent while the model was still loading or unloading. Wait a few seconds and retry once |
| `/api/health` shows `"status": "degraded"` | Read the `ollama` and `index` parts of the response |
| The first answer is slower than the next ones | The model is loading into memory. See `LLM_KEEP_ALIVE` |
| `ImportError` on start | Check file names and that you started from the project folder |
| The Ollama dot is amber | Ollama is running but a model is missing. Hover the dot, then `ollama pull` that model |
| The page is blank and the console says the script was blocked (MIME type) | Restart the server: `main.py` sets the `.js`/`.css` types; an old server process may still be running |
| `409` in practice mode | The item is already solved or fully corrected, or **Saya masih keliru** was pressed before any attempt. Press **Ayat baharu** |
| A reply has the warning "No [S1]-style source markers" | The model did not cite a source. The hint may still be right; check it against the sources |
| `/api/health` takes about 2 s | An old server: VOICEVOX now has its own 0.5 s timeout |
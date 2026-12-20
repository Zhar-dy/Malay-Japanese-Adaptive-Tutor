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
8. Optional (Japanese audio): install VOICEVOX and open it (section 1).
9. Start the app (section 2 below) and open `/api/health`: the index should show 527 entries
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

**Japanese audio with VOICEVOX (optional).** Download the free VOICEVOX app for Windows from
https://voicevox.hiroshiba.jp (choose the **CPU** version if you have no NVIDIA GPU) and
install it. While the VOICEVOX window is open, its engine answers on
`http://127.0.0.1:50021`; the tutor uses only this local engine, nothing is sent online.
Check it with `curl.exe http://127.0.0.1:50021/version`. The first sentence after VOICEVOX
starts takes a few seconds longer while the voice loads.

The voice is chosen by `VOICEVOX_SPEAKER` in `.env` (default `14`, 冥鳴ひまり, a calm adult voice). Every voice and its id is
listed at `http://127.0.0.1:8000/api/tts/speakers` while the app runs. Each VOICEVOX voice
has its own terms of use; all of them ask for a credit line `VOICEVOX:<character name>`,
which the page shows at the bottom when VOICEVOX audio is used. Without VOICEVOX the app
still runs: the play buttons use the browser's own Japanese voice if Windows has one
(Settings → Time & language → Speech → add Japanese), and say so.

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
| http://127.0.0.1:8000/evaluate.html | Lecturer evaluation page (Penilaian Pensyarah): the 10 cases, tier by tier |
| http://127.0.0.1:8000/docs | Interactive API documentation |
| http://127.0.0.1:8000/api/health | Status of Ollama, the index, the classifier and VOICEVOX |

Stop the server with `Ctrl + C`. Add `--reload` while developing so the server restarts
when a `.py` file changes. Changes to `.env` need a manual restart.

## 3. Using the tutor page

The top bar has four status dots, refreshed every minute (hover a dot for details):
**Ollama** and **Indeks** must be green; **Pengelas** (the level classifier) and **VOICEVOX**
are optional and grey when not installed or not running.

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
   - After 2 sentences in a row solved with at most one hint, the next **Petunjuk 1** is one
     short sentence (marked "petunjuk ringkas"), and a card asks whether to try the next level
     (for example N4). After 2 full corrections in a row, it offers the level below. Press
     **Ya, tukar ke …** to change the level (grammar sources then go up to that level) or
     **Kekal …** to stay. The current level is shown as **Tahap** next to the language choice.
     The lecturer evaluation page never does this.
5. **Audio.** Press ▶ next to the corrected sentence to hear it (press ■ to stop). Japanese
   words inside a hint have a dotted underline: click one to hear it and see its romaji.
   Audio comes from VOICEVOX; if VOICEVOX is closed, the browser voice is used and labelled
   "suara pelayar". Each sentence is made once and then served from `data/app/tts_cache/`.

A reply takes about 20–60 seconds on a 4 GB GPU (the first one of an item also runs query
rewriting). A sentence typed by hand has no reference answer, so the model alone judges it;
the 10 evaluation cases (`case_id` in the API) are judged against their validated answers.

**Tanya tatabahasa (ask).** A free grammar question, answered from the grammar sources.

Every turn, including failed ones, is saved in `data/app/tutor.sqlite3`. Read one item back
with `GET /api/practice/{item_id}` (the `item_id` is in each practice response).

## 4. Lecturer evaluation page

`http://127.0.0.1:8000/evaluate.html` runs the 10 evaluation cases with fixed settings
(N5, top-k 3, seed 259, Malay explanations), so every run of a case uses the same input.

- **Left:** the cases (a yellow **DRAF** tag means the case has not been reviewed yet).
- **Middle:** the chosen case (meaning, learner sentence; the reference answer stays hidden
  until **Tunjuk**) and the buttons **Jalankan Tier 1**, **Tier seterusnya**, **Jalankan semua
  tier** and **Set semula**. **Cubaan disemak** sends another sentence of your own (for example
  the correct one, to see **Betul!**).
- **Right:** the RAG & level inspector for the selected tutor reply: **Sumber** (retrieved
  grammar and scores), **Tahap** (BERT level of the learner and tutor sentences), **Scaffold**
  (tier, Bloom level, who judged it), **Sistem** (model, digest, seed, times) and **Mentah**
  (the full prompt and the model's raw output). Click any tutor reply to inspect it.

**Ulang tayang (Replay).** Under the case list, pick a saved run (made by `run_cases.py`,
section 6) instead of **Langsung**. A purple bar shows that it is a replay; the same buttons
then show the saved replies at once, with their original times. The model is not called, so
Replay works even with Ollama closed.

**Eksport & cetak.** Under Ulang tayang:

| Button | What you get |
| --- | --- |
| CSV semua kes | One row per case × tier (input, hint, sentence, sources, levels, warnings, times). With a saved run selected: that run; otherwise the newest live item of each case. Opens in Excel |
| JSON item ini | Everything about the current item, including every prompt and raw output |
| Cetak kes ini | Prints the case on screen |
| Cetak semua kes | Prints all 10 cases of the selected saved run, one case per A4 page. Choose **Save as PDF** in the print dialog for a file |

The same files are at `GET /api/export/eval.csv` (add `?run_id=run_…` for a saved run) and
`GET /api/export/items/{item_id}.json`.

## 5. Evaluation session checklist

**A few days before**

1. The 10 cases are reviewed and no longer **DRAF** (`review_status` in `data/eval/cases.json`).
2. Make a fresh saved run with the reviewed cases (about 17 minutes; section 6), then check it
   in Replay: all 10 cases, three tiers each.
3. Rehearse once on the laptop you will use: start everything as below, run one case live,
   replay all 10, export the CSV, print to PDF.
4. Run the tests (section 8). Don't change code after the rehearsal unless something is broken.

**On the day, in this order**

1. Plug the laptop in (the GPU is slower on battery) and close games and other GPU-heavy apps.
2. Open **Ollama**, then check that both models are there: `ollama list`.
3. Open **VOICEVOX** (for audio). Wait until its window has loaded.
4. Optional: in `.env`, set `LLM_KEEP_ALIVE=2h` so the model stays loaded during pauses
   (the default `10m` unloads it after 10 quiet minutes, and the next reply is slower).
5. Start the server (section 2) and open `http://127.0.0.1:8000/evaluate.html`.
6. Check the dots: **Ollama**, **Indeks**, **Pengelas** and **VOICEVOX** green.
7. Warm up: run Tier 1 of one case and wait for the reply (the first one loads the model).
   Then press **Set semula**.
8. Check that the reviewed run is listed under **Ulang tayang**.

**During the session**

- Live replies take about a minute for Tier 1 and 15–45 seconds for Tiers 2–3. If that is
  too slow, or Ollama fails, switch **Ulang tayang** to the saved run and carry on: the replies
  are the same model's, recorded with the same settings.
- Don't run `run_cases.py` during the session: it uses the same GPU.
- Every live reply is saved in `data/app/tutor.sqlite3`, so nothing is lost if the page is
  reloaded.

**After the session**

1. Download **CSV semua kes** (live: the newest item of each case, so the session's own
   replies; a case not run in the session shows its last earlier item, check `item_id`) and
   print **Cetak semua kes** of the saved run to PDF.
2. Copy `data/app/eval_runs/` and `data/app/tutor.sqlite3` somewhere safe. A saved run's CSV
   export reads the log, so keep both together.
3. Stop the server with `Ctrl + C`.

## 6. Evaluation scripts

Run from the project folder with Ollama open. Output goes to `data/app/eval_runs/`
(git-ignored).

```powershell
# Which grammar rules retrieval finds for each of the 10 cases (no answer generation)
.venv\Scripts\python.exe scripts\eval\audit_retrieval.py
.venv\Scripts\python.exe scripts\eval\audit_retrieval.py --rewrite

# Does the model return valid JSON for a scaffolding tier?
.venv\Scripts\python.exe scripts\eval\check_structured_output.py --tier 1 --runs 3
```

**Saved run for Replay** (`run_cases.py`). Plays every case like a learner who stays stuck
(the case sentence, then the next tier until the full correction) and saves
`data/app/eval_runs/run_<date>-<time>.json`. It talks to the running server, so start the
server first (section 2). 10 cases take about 17 minutes; the file is saved after every case.

```powershell
.venv\Scripts\python.exe scripts\eval\run_cases.py
# Only some cases, or English explanations
.venv\Scripts\python.exe scripts\eval\run_cases.py --cases case-01,case-04
.venv\Scripts\python.exe scripts\eval\run_cases.py --explain-lang en
```

A run with a failed case is listed as **tidak lengkap**; run it again when Ollama is fine.

## 7. Settings (`.env`)

| Setting | Default | Meaning |
| --- | --- | --- |
| `LLM_MODEL` | `qwen3.5:4b` | Ollama model used for answers |
| `LLM_KEEP_ALIVE` | `10m` | How long the model stays loaded after an answer. `0` unloads it every time, like the CLI |
| `INDEX_PATH` | `data/indexes/grammar.sqlite3` | Grammar index |
| `CLASSIFIER_DIR` | `models/jlpt-bert` | Folder of the trained BERT level model (optional) |
| `VOICEVOX_URL` | `http://127.0.0.1:50021` | Local VOICEVOX engine |
| `VOICEVOX_SPEAKER` | `14` | VOICEVOX voice id (14 = 冥鳴ひまり); see `/api/tts/speakers` |
| `APP_DB_PATH` | `data/app/tutor.sqlite3` | Log of every answer (git-ignored) |

See `.env.example` for all settings.

## 8. Run the tests

Most tests fake Ollama, the index and VOICEVOX, so they need none of them:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

`test_rag.py` uses the real local index.

## 9. Troubleshooting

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
| The play button says "suara pelayar (VOICEVOX tidak dibuka)" | VOICEVOX is closed. Open the VOICEVOX app and press ▶ again |
| The play button says "audio tidak tersedia" | VOICEVOX is closed and Windows has no Japanese voice. Open VOICEVOX, or add the Japanese speech voice in Windows settings |
| VOICEVOX is open but the browser voice is still used (`/api/tts` returns 502) | `VOICEVOX_SPEAKER` is not a valid voice id. Pick one from `/api/tts/speakers` and restart the server |
| `data/app/tts_cache/` is large | Safe to delete; sentences are made again when played |
| **Ulang tayang** lists no runs | No file in `data/app/eval_runs/` yet. Run `run_cases.py` (section 6) |
| Replay says "Kes ini tiada dalam larian tersimpan ini" | The run was made with `--cases` and skipped this case |
| **Cetak semua kes** is greyed out | It prints a saved run: pick one under **Ulang tayang** first |
| The CSV of a saved run has "item not found in the log" | The run file was copied without `data/app/tutor.sqlite3`. Copy both |
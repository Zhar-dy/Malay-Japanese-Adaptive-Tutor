# OpenJLPT Grammar RAG Prototype Setup

This document describes how to set up, build, test, and run the local grammar RAG tutor.
Commands are for Windows PowerShell, run from the project folder, with the virtual environment
from [RUNNING.md](RUNNING.md) already created.

## 1. System Requirements

- **OS:** Windows 10/11, macOS, or Linux
- **Python:** >= 3.10 (development uses 3.15.1)
- **Ollama:** Installed and running locally ([ollama.com](https://ollama.com))

## 2. Models Required

Pull the required models using Ollama:

```powershell
# Embedding model (768 dimensions)
ollama pull embeddinggemma:300m

# Generation tutor model
ollama pull qwen3.5:4b
```

## 3. Knowledge Base & Indexing

The processed data and the indexes are not in Git (see `.gitignore`), so a new device needs
these three steps. Ollama must be running for steps 2 and 3, because they embed every entry
with `embeddinggemma:300m`.

### 3.1 Download the grammar data

The knowledge base is `grammar.rag.jsonl` from the published
[OpenJLPT-Malay](https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay) dataset (2,052 chunks,
526 grammar entries). Put it in `data/processed/openjlpt/`:

```powershell
New-Item -ItemType Directory -Force data\processed\openjlpt
curl.exe -L -o data\processed\openjlpt\grammar.rag.jsonl https://huggingface.co/datasets/zhardyz/OpenJLPT-Malay/resolve/main/grammar.rag.jsonl
```

### 3.2 Build the main grammar index

Creates `data/indexes/grammar.sqlite3` (526 entries):

```powershell
.venv\Scripts\python.exe scripts\rag\build_grammar_index.py
```

### 3.3 Build the supplementary index

Creates `data/indexes/grammar_extra.sqlite3` from `data/supplementary/grammar_extra.rag.jsonl`
(in Git: the extra word-order rule written for this project). **Do not skip this step.** The
app still starts without it, but retrieval silently loses the word-order rule.

```powershell
.venv\Scripts\python.exe scripts\rag\build_grammar_index.py --file data\supplementary\grammar_extra.rag.jsonl --index data\indexes\grammar_extra.sqlite3
```

Both indexes must be built with the same embedding model; the app refuses a supplementary
index built with a different one. After editing `data/supplementary/grammar_extra.json`, run
`scripts\rag\make_supplementary_chunks.py` first, then step 3.3 again.

## 4. Querying & Generation

### Search the Index (Retrieval Only)

```powershell
.venv\Scripts\python.exe scripts\rag\search_grammar_index.py "Apakah fungsi partikel wa?" --level N5 --top-k 3
```

### Ask the RAG Tutor (Retrieval + Generation)

```powershell
.venv\Scripts\python.exe scripts\rag\ask_grammar_tutor.py "Apakah fungsi partikel wa (は)?" --level N5
```

Optional flags:
- `--level N5`: Restrict retrieval to a specific JLPT level (N5 to N1).
- `--top-k 3`: Number of reference sources to supply to the prompt (default: 3).
- `--think`: Enable English chain-of-thought deliberation (disabled by default for speed and token efficiency).
- `--show-thinking`: Print model reasoning trace for developer debugging.

## 5. Running Automated Tests

Run the whole test suite with Python's built-in `unittest`:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

Most tests fake Ollama and the index. `tests/test_rag.py` checks the real index, so it fails
until step 3.2 is done.

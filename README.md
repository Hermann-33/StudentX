# StudentX

StudentX is a local Python CLI tool that generates assignment answers from files you place on your own machine. It reads assignment briefs from `assignment/`, reads reference material from `sources/`, retrieves relevant notes with FAISS, calls OpenRouter for analysis and answer generation, then writes a Word `.docx` and an AI comment report into `answers/`.

It is intentionally small: no accounts, no database, no cloud storage, no LangChain, and no SaaS workflow.

## What It Does

- Extracts text from `.pdf`, `.docx`, and `.txt` files.
- Uses an LLM through OpenRouter to detect assignment questions and formatting requirements.
- Chunks uploaded source notes and embeds them in batches.
- Searches source chunks with FAISS.
- Generates source-grounded answers for each detected question.
- Cleans generated text and optionally humanizes the writing style.
- Writes a formatted Word document with `python-docx`.
- Writes a readable AI comment report explaining completion status and manual next steps.
- Provides a local browser UI for checks and generation.

## Folder Layout

```text
StudentX/
  app.py
  config.py
  pipeline.py
  ui_server.py
  assignment_analyzer.py
  extractors.py
  chunker.py
  embeddings.py
  retriever.py
  generator.py
  humanizer.py
  postprocessor.py
  formatter.py
  docx_writer.py
  reviewer.py
  cli_logger.py
  utils.py
  requirements.txt
  .env.example
  assignment/
  sources/
  answers/
  tests/
```

## Setup

Use Python 3.11 or newer. The project is currently verified locally with Python 3.14.

Install dependencies:

```powershell
py -m pip install -r requirements.txt
```

Create a local `.env` file from `.env.example` and fill in your OpenRouter details:

```env
OPENROUTER_API_KEY=your_openrouter_api_key_here
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_CHAT_MODEL=your_chat_model_here
OPENROUTER_EMBEDDING_MODEL=your_embedding_model_here
ENABLE_HUMANIZER=false
HUMANIZER_MODEL=
HUMANIZER_MAX_CHARS=12000
EMBEDDING_BATCH_SIZE=32
TOP_K=5
CHUNK_SIZE=1200
CHUNK_OVERLAP=200
```

Use an actual embedding model for `OPENROUTER_EMBEDDING_MODEL`. If the model does not support OpenRouter's `/embeddings` endpoint, the full run will fail during retrieval preparation.

## Commands

Run a local readiness check without API calls or output files:

```powershell
py app.py --check
```

Run the full CLI pipeline:

```powershell
py app.py
```

Start the local browser UI:

```powershell
py app.py --ui
```

Run tests:

```powershell
py -B -m unittest discover
```

## Input Files

Place assignment brief files in:

```text
assignment/
```

Place source/reference files in:

```text
sources/
```

Supported file types:

- `.pdf`
- `.docx`
- `.txt`

The folders are tracked with `.gitkeep`, but your real assignment/source files are ignored by git.

## Output Files

Generated files are written to:

```text
answers/
```

Each full run creates:

- a timestamped `.docx` assignment document
- a timestamped `assignment_comments_*.txt` AI comment report

The comment report tells you which questions look complete, which answers are only partially supported by uploaded notes, and whether manual work such as screenshots or personal reflection edits is still required.

## Local UI

`py app.py --ui` starts a local browser UI at:

```text
http://127.0.0.1:8765
```

The UI shows files found in `assignment/`, `sources/`, and `answers/`. It has two actions:

- `Run Check`: validates local setup without OpenRouter calls or output writes.
- `Generate Assignment`: runs the same backend pipeline as `py app.py`.

The UI is a local helper around the CLI workflow. It does not add authentication, persistence, accounts, or remote storage.

## Humanizer

The humanizer is optional and defaults off in `.env.example`:

```env
ENABLE_HUMANIZER=false
```

When enabled, it makes an extra chat-model call after answer cleanup to improve tone and flow. It does not add facts, create screenshots, or fix weak source coverage. If the humanizer fails, returns invalid output, removes required markers such as `Screenshot: To be inserted`, or produces an unsafe rewrite, StudentX falls back to the cleaned pre-humanized answer.

## Check Mode

`py app.py --check` verifies:

- required folders exist
- `.env` settings load
- assignment/source files are present
- supported files can be extracted
- source files can be chunked
- embedding model name looks like an embedding model

It does not call OpenRouter and does not write `.docx` or report files.

## Current Limitations

- No OCR for scanned/image-only PDFs.
- No persistent vector cache; FAISS is rebuilt each run.
- OpenRouter model availability and rate limits can still stop generation.
- Citation quality depends on the uploaded notes and model behavior.
- The comment report is rule-based and should be reviewed before submission.

## Development

Run tests:

```powershell
py -B -m unittest discover
```

Run syntax/import smoke checks:

```powershell
py -B -c "import app, pipeline, ui_server; print('imports ok')"
```

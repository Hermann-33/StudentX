# StudentX Assignment CLI

StudentX is a lightweight local Python CLI that reads assignment files from `assignment/`, reads supporting material from `sources/`, retrieves relevant evidence with FAISS, asks an OpenRouter model to write grounded answers, and exports the final result as a formatted `.docx` file in `answers/`.

## What It Does

- Extracts text from local `PDF`, `DOCX`, and `TXT` files
- Uses only files inside the local project folders
- Analyzes assignment briefs to detect questions, structure, citation style, and formatting requirements
- Converts formatting requirements into a structured formatting profile
- Chunks source material for retrieval
- Builds a simple exact FAISS index
- Retrieves relevant evidence for each detected question
- Generates source-grounded answers through OpenRouter
- Optionally humanizes generated answers so the writing sounds more natural and less robotic
- Writes a real Word document with `python-docx`
- Produces a user-facing AI comment report with completion status and next steps

## Project Structure

```text
StudentX/
├── app.py
├── config.py
├── extractors.py
├── assignment_analyzer.py
├── chunker.py
├── embeddings.py
├── retriever.py
├── generator.py
├── formatter.py
├── docx_writer.py
├── utils.py
├── requirements.txt
├── .env.example
├── README.md
├── assignment/
├── sources/
└── answers/
```

## Supported File Types

- `.pdf`
- `.docx`
- `.txt`

## Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a `.env` file from `.env.example`.
4. Add your OpenRouter settings:

```env
OPENROUTER_API_KEY=your_key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_CHAT_MODEL=your_chat_model
OPENROUTER_EMBEDDING_MODEL=your_embedding_model
ENABLE_HUMANIZER=true
HUMANIZER_MODEL=
HUMANIZER_MAX_CHARS=12000
TOP_K=5
CHUNK_SIZE=1200
CHUNK_OVERLAP=200
```

## How To Use

1. Put assignment brief files into `assignment/`.
2. Put reference or source files into `sources/`.
3. Run:

```bash
python app.py
```

## Console Stages

The CLI prints progress as it runs:

- reading assignment files
- reading source files
- extracting requirements
- chunking sources
- building FAISS index
- answering each question
- writing DOCX
- saved output path

## Humanizer Stage

The optional humanizer runs after the first cleanup pass and before final validation. It rewrites generated answers for more natural student-style flow while preserving the original meaning, factual content, source-grounded claims, question coverage, and required placeholders such as `Screenshot: To be inserted`.

Configure it in `.env`:

```env
ENABLE_HUMANIZER=true
HUMANIZER_MODEL=
HUMANIZER_MAX_CHARS=12000
```

If `HUMANIZER_MODEL` is blank, the app uses `OPENROUTER_CHAT_MODEL`. If an answer is longer than `HUMANIZER_MAX_CHARS`, the humanizer skips it safely. If the humanizer fails, returns empty output, removes required screenshot markers, reintroduces markdown/meta text, or drastically shortens the answer, the app falls back to the cleaned pre-humanized answer.

The humanizer improves style only. It does not add missing evidence, create screenshots, or make incomplete source coverage complete.

## Output Files

Files are written into `answers/` with timestamped names:

- `*.docx` final Word document
- `assignment_comments_*.txt` AI comment report

The AI comment report includes:

- completion status for each question
- source coverage for each question
- whether manual action is required
- specific next steps such as inserting screenshots or personalizing reflections
- short AI comments intended for the user

## Formatting Behavior

The assignment analyzer produces a structured formatting profile. If the brief does not specify formatting clearly, the app falls back to:

- Times New Roman
- 12 pt
- 1.5 line spacing
- justified paragraphs
- 1-inch margins
- A4 page size

The Word writer applies formatting in Python and uses real Word styles for:

- title
- headings
- paragraphs
- bullet lists
- numbered lists

## Design Notes

- No GUI
- No web app
- No LangChain
- No heavy agent framework
- No database server
- No cloud storage

Each module has one main responsibility:

- `extractors.py` reads files
- `assignment_analyzer.py` extracts assignment requirements
- `chunker.py` prepares source chunks
- `embeddings.py` handles embedding calls
- `retriever.py` stores and searches vectors with FAISS
- `generator.py` writes grounded answers
- `docx_writer.py` creates the Word document

Because model access is isolated behind small OpenRouter clients, you can later swap the model provider without rewriting the entire app.

## Current Limitations

- No OCR for image-only PDFs
- No citation post-processing beyond model guidance
- DOCX table extraction is basic
- Retrieval quality depends on the chosen embedding model
- Very long assignments may require a model with a larger context window
- The app assumes the assignment brief is available as extractable text

## Troubleshooting

- If folders are empty, the CLI exits with a clear error.
- Unsupported file types are ignored during folder scanning.
- Missing environment variables raise validation errors early.
- Malformed JSON from the assignment analysis model is detected and surfaced as an error.
- API failures are surfaced with the OpenRouter response body when available.

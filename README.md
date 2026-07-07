# TalentSphere AI — Candidate Matching Prototype

A small end-to-end prototype that ranks candidates against a job description by **semantic similarity** rather than keyword overlap. A recruiter adds jobs and candidate profiles through a web UI — profiles either as pasted text or as an uploaded CV file (.pdf, .docx, .txt, .md); the backend embeds each text with a sentence-transformer model and ranks candidates for a chosen job by cosine similarity.

## Architecture at a glance

```
frontend/ (plain HTML/CSS/JS)          backend/ (FastAPI)
┌─────────────────────────┐            ┌──────────────────────────────┐
│ index.html / app.js     │  fetch →   │ main.py      HTTP endpoints  │
│ jobs / candidates forms │            │ schemas.py   validation      │
│ ranked results + bars   │            │ models.py    SQLAlchemy ORM  │
└─────────────────────────┘            │ matching.py  cosine ranking  │
                                       │ extraction.py  CV file → text │
                                       │ embeddings.py  ML boundary   │
                                       └──────────┬───────────────────┘
                                                  │
                                   SQLite (rows include embedding JSON)
                                   sentence-transformers/all-MiniLM-L6-v2
```

**Flow:** when a job or candidate is created, its text is embedded once and the vector is stored on the row. Ranking a job against candidates is then pure linear algebra (a normalized dot product) plus simple term-set arithmetic, so the match endpoint never runs model inference. Matching has two modes (`?mode=`): **hybrid** (default) blends semantic similarity with keyword coverage of the job's terms; **semantic** ranks by cosine similarity alone.

## How to run

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11+ (developed on 3.12; uv can fetch a suitable Python itself if none is installed).

```bash
cd backend
uv sync                                  # creates .venv from uv.lock (PyTorch is large; uv downloads in parallel and caches it)
uv run uvicorn app.main:app --reload
```

<details>
<summary>No uv? pip fallback</summary>

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install fastapi 'uvicorn[standard]' sqlalchemy numpy sentence-transformers pytest httpx
uvicorn app.main:app --reload
```
(You lose the pinned versions from `uv.lock`, but the loose constraints in `pyproject.toml` apply.)
</details>

Open http://127.0.0.1:8000 — the backend serves the frontend as static files, so there is a single process and no CORS configuration.

> **Note:** the first job/candidate you create triggers a one-time download of the embedding model (~90 MB) from Hugging Face, so the very first request takes a while. Everything after that is fast.

Optional demo data (with the server running):

```bash
uv run --no-project python scripts/seed_demo_data.py   # stdlib only — plain `python` works too
```

### Docker

```bash
docker build -t talentsphere .
docker run -p 8000:8000 -v talentsphere-data:/data talentsphere
```

The image pre-downloads the embedding model at build time, so the container starts fast and works offline (trade-off: a larger image).

## How to run the tests

```bash
cd backend
uv run pytest -v        # `uv sync` installs the dev group (pytest, httpx) by default
```

33 tests run in well under a second because the suite injects a **deterministic fake embedder** (via FastAPI dependency overrides) and an in-memory SQLite database. The fake maps text to a small keyword-count vector, which makes ranking assertions *predictable*: a "python fastapi" profile is provably closer to a "python fastapi" job than a "react" profile. This means CI never downloads a model and tests never flake on model behavior. Thanks to a lazy import in `embeddings.py`, the test suite doesn't even require `sentence-transformers`/PyTorch to be installed.

### Test levels

**Unit (11 tests).** The pure functions in `matching.py`, tested with no HTTP, database, or framework involved: ranking order, unnormalized and zero vectors, empty inputs (`tests/test_matching.py`), and term extraction, keyword coverage, and hybrid tie-breaking (unit half of `tests/test_hybrid.py`). This level exists *because* the matching core was deliberately kept free of FastAPI/SQLAlchemy imports — the design decision and the test level are the same fact viewed twice.

**Integration (22 tests).** Everything in `tests/test_api.py`, `tests/test_upload.py`, and the API half of `tests/test_hybrid.py` runs through `TestClient`, exercising the real components wired together: HTTP routing → Pydantic validation → dependency injection → SQLAlchemy ORM → an actual (in-memory) SQLite database — plus real pypdf/python-docx parsing of files generated inside the tests. Two edges are substituted, which is standard practice at this level: the embedder (faked for determinism) and the database (in-memory for speed and isolation).

**Functional.** The same 22 API tests double as functional tests: they assert recruiter-visible behavior through the public HTTP contract, treating internals as a black box — e.g. *upload a DOCX CV → the candidate exists and is ranked correctly for a matching job*, or the regression test reproducing the observed case where a broader relevant profile must not rank below a narrower one.

**Consciously out of scope:** browser-level end-to-end tests (the UI logic is intentionally thin; verified manually) and tests running the real embedding model — whether rankings are *good* is an ML evaluation problem (labeled pairs, precision@k) rather than a unit-testing problem, and mixing the two produces slow, flaky suites.

## Design decisions & trade-offs

**uv over pip.** Dependencies are declared in `pyproject.toml` and pinned in a committed `uv.lock`, so `uv sync` reproduces the exact same environment on any machine — which matters for a project a reviewer has to run. It also makes the heavyweight PyTorch install noticeably faster (parallel downloads, global cache). The project is marked `package = false`: it's an application, not an installable library, so uv manages the environment without a build step. A pip fallback is documented above.

**FastAPI over Flask.** Pydantic validation and typed response models give the API a self-documenting contract (see `/docs` when running) with very little code, and dependency injection made the embedder and DB session trivially swappable in tests.

**Embed on write, not on read.** Embeddings are computed once when a row is created and stored with it. Matching is then O(n) dot products with no inference. Trade-off: if the model is ever changed, stored vectors must be recomputed (a one-off backfill script in a real system).

**Embeddings stored as JSON on the row, in SQLite.** For a prototype with up to a few thousand candidates, brute-force cosine over JSON-decoded vectors is entirely adequate and keeps the stack to a single file database that reviewers can inspect. *Why not Postgres + pgvector from the start, given the data is vectors?* Because ANN indexes solve a problem this dataset doesn't have: below tens of thousands of vectors, exact brute-force search in numpy is both faster than an indexed database round-trip and more accurate (ANN trades a little recall for speed) — while a database server would add real setup friction for anyone running the project. At scale the next steps would be, in order: store vectors as binary blobs, then move to `sqlite-vec`/pgvector once write concurrency or vector volume (~50k+ rows) demands it, then a dedicated vector store — none of which is justified at prototype size. The migration is deliberately cheap by design: storage sits behind SQLAlchemy and scoring is isolated in `matching.py`, so adopting pgvector is a connection-string change, a `Vector(384)` column type, and one `ORDER BY embedding <=> :query` query replacing the in-Python ranking.

**`all-MiniLM-L6-v2` as the model.** Small (~90 MB), fast on CPU, 384 dimensions, and a well-established baseline for general-purpose semantic similarity. A stronger model (e.g. `all-mpnet-base-v2`) or a cross-encoder re-ranking stage would improve quality at the cost of latency and download size; changing it is a one-line edit because the model choice is isolated in `embeddings.py`.

**The ML dependency lives behind a 4-line protocol.** The rest of the app depends on `Embedder` (anything with an `.embed(texts) -> ndarray` method), not on sentence-transformers. This is what makes the tests fast, and it is also the seam where a hosted embedding API could be swapped in.

**Names are not embedded.** For candidates, only `profile_text` is embedded. A person's name carries no signal about job fit and could correlate with gender or ethnicity — for a tool whose stated goal is *fairer* recruiting, keeping it out of the similarity computation is a deliberate choice. Job titles, by contrast, *are* embedded together with descriptions because titles like "Senior Python Developer" carry real signal.

**Hybrid scoring (default): semantic similarity + keyword coverage.** Manual testing surfaced a real weakness of single-vector cosine similarity: a candidate listing *more* relevant skills can score marginally *lower* than a narrower profile, because every extra topic rotates their one vector slightly away from the job's. Cosine measures topical direction, not requirement coverage. The fix is the industry-standard one — blend semantic and lexical signals: `score = 0.7 × cosine + 0.3 × coverage`, where coverage is the fraction of the job's distinct (stopword-filtered) terms present in the profile. Coverage is deliberately asymmetric — extra candidate skills can only help, never hurt. The weights keep meaning dominant (so paraphrased experience still matches) while coverage breaks topical ties in favor of candidates who cover more of what the job actually asks for. The API returns both components per match and the UI shows the breakdown, which doubles as basic explainability. Pure semantic mode remains available for comparison.

**CV uploads: extract text, discard the file.** `POST /api/candidates/upload` accepts a multipart CV (.pdf via pypdf, .docx via python-docx, plus plain text). Only the extracted text is stored and embedded — identical to a pasted profile downstream, so matching has a single code path. The original file is deliberately not persisted: it adds storage and personal-data surface without improving matching. Guardrails: 5 MB size cap (413), unsupported types (415), corrupt files (422), and a clear 422 for scanned/image-only PDFs, which have no text layer — real support for those needs OCR, which is out of scope.

**Cosine similarity via normalized dot product (numpy).** The model already outputs L2-normalized vectors, so cosine similarity is a dot product; `matching.py` still normalizes defensively so the function is correct for arbitrary input. `scikit-learn` would add a sizable dependency for one function.

**Plain HTML/CSS/JS frontend.** The UI is two forms and three lists; a React + Vite setup would add a build step, a node toolchain, and a dev-server/CORS story without making this particular UI meaningfully better. Serving the static files from FastAPI keeps "how to run" to a single command. If the product grew (routing, shared state, optimistic updates), React would earn its place.

**Scores shown as percentages, clamped at 0.** Raw cosine similarity is in [-1, 1] and means little to a recruiter; the UI presents `max(0, score) × 100` with a bar. The API returns the raw score so consumers can apply their own presentation.

### Known limitations (deliberate for a prototype)

- No auth, no pagination, no rate limiting.
- Long profiles are embedded as a single chunk; texts beyond the model's context window are truncated by the model. Chunking + pooling would be the fix.
- Brute-force matching over all candidates on every request (fine at this scale, see above).
- Hybrid weights (0.7/0.3) are hand-picked, not tuned; proper tuning needs a labeled evaluation set (see the evaluation note below). Keyword coverage matches exact terms only — no stemming or synonyms.
- Scanned (image-only) PDFs are rejected with an explanatory error rather than OCR'd.
- No frontend tests; UI logic is intentionally thin, and the testing budget went to the backend where the logic lives.

## Repository layout

```
backend/
  app/
    main.py          FastAPI app + routes + static file mount
    schemas.py       Pydantic request/response models
    models.py        SQLAlchemy ORM models
    database.py      engine/session setup (DATABASE_URL overridable)
    embeddings.py    Embedder protocol + sentence-transformers impl
    matching.py      pure cosine-ranking function
    extraction.py    CV file (pdf/docx/txt/md) → plain text
  tests/             pytest suite (fake embedder, in-memory DB)
  pyproject.toml     dependencies (+ dev group) and project config
  uv.lock            pinned, reproducible environment (committed)
frontend/
  index.html / style.css / app.js
scripts/
  seed_demo_data.py  populate a running server with demo data
Dockerfile
ai-logs/             AI assistant conversation logs (see below)
```

## AI assistant usage

I used **Claude** (claude.ai) as a pair programmer throughout this project. The full conversation log is committed in [`ai-logs/`](ai-logs/), as requested.

How the collaboration actually worked:

- **Design first, code second.** I shared the complete task document and we discussed architecture and trade-offs (embed-on-write, storage format, model choice, the embedder abstraction for testability) before implementation. Claude then generated the initial backend, tests, and frontend based on those decisions, and I ran and verified everything locally.
- **I tested, questioned, and drove the iterations.** While manually testing I found a real ranking anomaly — a candidate with strictly more relevant skills scoring marginally *below* a narrower profile. Digging into why (single-vector cosine measures topical direction, not requirement coverage) led to the hybrid scoring mode, including a regression test reproducing the exact case. Other iterations I drove: CV file upload instead of paste-only, the collapsible profile view in the ranking panel, and switching the package manager from pip to uv.
- **I challenged decisions rather than accepting defaults** — e.g. whether the service needs async endpoints (no: the cost is CPU-bound inference, so sync-in-threadpool is correct) and why not Postgres + pgvector from the start given the data is vectors (answered in the storage trade-off above).
- **I made sure I own the code.** The log includes my questions about the parts I'd be expected to defend — the `Protocol`-based embedder seam, L2 normalization and why cosine reduces to a dot product, SQLAlchemy's declarative base, test level coverage. I can walk through and justify any part of this repository.

The log also contains some interview-preparation discussion alongside the build work — included unedited for completeness.

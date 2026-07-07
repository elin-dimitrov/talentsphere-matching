# AI Assistant Conversation Logs

This folder contains the full, unedited log of my conversation with Claude
(claude.ai), which I used as a pair programmer throughout this project. The
log is split into files by project phase purely for readability — GitHub
renders large markdown files poorly. Nothing has been removed.

This index maps the files to what happened in each phase, so a reviewer can
jump to the parts they care about.

## Reading guide

**[01-initial-build.md](01-initial-build.md)** — I provided the full task
description; we built the first complete version: FastAPI backend (jobs,
candidates, matching endpoints), SQLite/SQLAlchemy storage with embeddings
computed on write, the `Embedder` protocol that isolates sentence-transformers
behind a 4-line interface, a pytest suite with a deterministic fake embedder
and in-memory database, a plain HTML/CSS/JS frontend, Dockerfile, and the
README's design-decisions section.

**[02-uv-migration.md](02-uv-migration.md)** — I asked to replace pip with uv;
the change rippled through `pyproject.toml` (with a committed `uv.lock`), the
Dockerfile (`uv sync --frozen --no-dev`, layer ordering), and the README.
Includes a real troubleshooting exchange: a Docker build-context error I hit
locally and its diagnosis.

**[03-cv-upload.md](03-cv-upload.md)** — I requested CV file upload instead of
text-only input. We added a multipart endpoint with text extraction
(pypdf/python-docx), error handling for oversized/unsupported/corrupt/scanned
files, and tests that generate real PDF and DOCX files in-memory. One test
caught a genuine bug (uncaught `zipfile.BadZipFile` for corrupt docx). Also
includes a frontend caching issue I hit and resolved.

**[04-hybrid-scoring.md](04-hybrid-scoring.md)** — the most substantial
exchange. While manually testing, I noticed a candidate with strictly more
relevant skills ranking *below* a narrower profile and asked why. We diagnosed
it as an inherent property of single-vector cosine similarity (extra topics
rotate the vector away from the job), then designed and implemented hybrid
scoring — `0.7 × cosine + 0.3 × keyword coverage` — with per-component score
breakdown in the API and UI, and a regression test reproducing the exact
scenario I observed.

**[05-ui-iteration.md](05-ui-iteration.md)** — my UX feedback that full CV
text made the ranking column unusable; we made profiles collapsible behind an
accessible chevron toggle.

**[06-architecture-qa.md](06-architecture-qa.md)** — me stress-testing the
design decisions: whether concurrent users require async (why sync endpoints
in FastAPI's threadpool are correct for CPU-bound inference), why not
Postgres + pgvector from the start given the data is vectors (brute force
beats ANN at this scale; the migration seams are deliberate), and whether the
ML-related modules should live in a separate package (why flat wins at this
size). Several of these answers were folded back into the README.

**[07-code-deep-dives.md](07-code-deep-dives.md)** — me making sure I can
defend the code line by line: the `DeclarativeBase` subclassing pattern, how
`typing.Protocol` and structural typing enable the test strategy, what
L2-normalization means and why it turns cosine into a dot product (with worked
examples), symmetric vs asymmetric scoring functions, where each function in
`matching.py` is used and why, where the frontend calls the match endpoint,
why the frontend is async while the backend is deliberately sync, and how the
tests map to unit/integration/functional levels. Ends with a requirements
audit against the task description.

## How I used the AI (summary)

The pattern throughout: I set the direction and constraints, the assistant
implemented against them, and I tested the results by hand — which is how the
project's most important improvement (hybrid scoring) originated from my
observation, not the assistant's suggestion. The full reasoning behind every
design decision is in these logs and summarized in the main README's
design-decisions section; I can walk through and justify any part of the
submitted code.

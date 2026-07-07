"""TalentSphere AI — candidate matching prototype.

API overview:

  POST   /api/jobs                 create a job (embedding computed on write)
  GET    /api/jobs                 list jobs
  GET    /api/jobs/{id}            get one job
  DELETE /api/jobs/{id}            delete a job
  POST   /api/candidates           create a candidate (embedding computed on write)
  POST   /api/candidates/upload    create a candidate from a CV file (pdf/docx/txt/md)
  GET    /api/candidates           list candidates
  DELETE /api/candidates/{id}      delete a candidate
  GET    /api/jobs/{id}/matches    rank all candidates against a job
                                   (?mode=hybrid|semantic, ?limit=N)

The frontend (plain HTML/CSS/JS) is served as static files from "/".
"""

from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import extraction, models, schemas
from .database import Base, engine, get_db
from .embeddings import Embedder, get_default_embedder
from .matching import rank_by_similarity, rank_hybrid

Base.metadata.create_all(bind=engine)

app = FastAPI(title="TalentSphere AI", version="0.1.0")


def get_embedder() -> Embedder:
    """Dependency wrapper so tests can override the embedder."""
    return get_default_embedder()


def _embed_one(embedder: Embedder, *parts: str) -> list[float]:
    """Embed the concatenation of text parts as a single document."""
    text = "\n".join(p.strip() for p in parts if p and p.strip())
    return embedder.embed([text])[0].tolist()


# --- Jobs ---------------------------------------------------------------


@app.post("/api/jobs", response_model=schemas.JobRead, status_code=201)
def create_job(
    payload: schemas.JobCreate,
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder),
):
    # The title often carries strong signal ("Senior Python Developer"),
    # so it is embedded together with the description.
    job = models.Job(
        title=payload.title,
        description=payload.description,
        embedding=_embed_one(embedder, payload.title, payload.description),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@app.get("/api/jobs", response_model=list[schemas.JobRead])
def list_jobs(db: Session = Depends(get_db)):
    return db.scalars(select(models.Job).order_by(models.Job.id.desc())).all()


@app.get("/api/jobs/{job_id}", response_model=schemas.JobRead)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(models.Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.delete("/api/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(models.Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()


# --- Candidates ----------------------------------------------------------


@app.post("/api/candidates", response_model=schemas.CandidateRead, status_code=201)
def create_candidate(
    payload: schemas.CandidateCreate,
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder),
):
    candidate = models.Candidate(
        name=payload.name,
        profile_text=payload.profile_text,
        # Only the profile text is embedded — a person's name carries no
        # signal about their fit and could introduce bias.
        embedding=_embed_one(embedder, payload.profile_text),
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


MAX_CV_BYTES = 5 * 1024 * 1024  # 5 MB is generous for any text CV


@app.post("/api/candidates/upload", response_model=schemas.CandidateRead, status_code=201)
async def create_candidate_from_cv(
    name: str = Form(min_length=1, max_length=200),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder),
):
    """Create a candidate from an uploaded CV file (.pdf, .docx, .txt, .md).

    The file is parsed to plain text, which is stored and embedded exactly
    like a manually entered profile. The file itself is not persisted —
    only its text matters for matching, and not storing originals keeps
    the prototype's personal-data footprint small.
    """
    data = await file.read()
    if len(data) > MAX_CV_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 5 MB)")

    try:
        text = extraction.extract_text(file.filename or "", data)
    except extraction.UnsupportedFileType as error:
        raise HTTPException(status_code=415, detail=str(error))
    except extraction.ExtractionFailed as error:
        raise HTTPException(status_code=422, detail=str(error))

    if not text:
        raise HTTPException(
            status_code=422,
            detail=(
                "No text could be extracted from this file. If it is a "
                "scanned PDF, it has no text layer — paste the profile "
                "text manually instead."
            ),
        )

    candidate = models.Candidate(
        name=name,
        profile_text=text,
        embedding=_embed_one(embedder, text),
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


@app.get("/api/candidates", response_model=list[schemas.CandidateRead])
def list_candidates(db: Session = Depends(get_db)):
    return db.scalars(select(models.Candidate).order_by(models.Candidate.id.desc())).all()


@app.delete("/api/candidates/{candidate_id}", status_code=204)
def delete_candidate(candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.get(models.Candidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    db.delete(candidate)
    db.commit()


# --- Matching ------------------------------------------------------------


@app.get("/api/jobs/{job_id}/matches", response_model=schemas.MatchResponse)
def match_candidates(
    job_id: int,
    limit: int = Query(default=10, ge=1, le=100),
    mode: Literal["semantic", "hybrid"] = Query(
        default="hybrid",
        description=(
            "'semantic' ranks by embedding cosine similarity alone; 'hybrid' "
            "(default) blends it with keyword coverage of the job's terms, "
            "which rewards candidates matching more of the requirements"
        ),
    ),
    db: Session = Depends(get_db),
):
    """Rank all stored candidates against one job.

    Embeddings were computed when rows were created, so matching is pure
    linear algebra plus (in hybrid mode) simple set arithmetic — no model
    inference on this request path.
    """
    job = db.get(models.Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    candidates = db.scalars(select(models.Candidate)).all()

    if mode == "hybrid":
        job_text = f"{job.title}\n{job.description}"
        ranked = rank_hybrid(
            job.embedding,
            job_text,
            [(c.embedding, c.profile_text) for c in candidates],
        )
        results = [
            schemas.MatchResult(
                candidate=schemas.CandidateRead.model_validate(candidates[i]),
                score=round(blended, 4),
                semantic_score=round(semantic, 4),
                keyword_score=round(coverage, 4),
            )
            for i, blended, semantic, coverage in ranked[:limit]
        ]
    else:
        ranked = rank_by_similarity(job.embedding, [c.embedding for c in candidates])
        results = [
            schemas.MatchResult(
                candidate=schemas.CandidateRead.model_validate(candidates[i]),
                score=round(score, 4),
                semantic_score=round(score, 4),
            )
            for i, score in ranked[:limit]
        ]

    return schemas.MatchResponse(
        job=schemas.JobRead.model_validate(job),
        mode=mode,
        matches=results,
    )


# --- Static frontend ------------------------------------------------------

_frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
if _frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")

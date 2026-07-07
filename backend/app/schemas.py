"""Pydantic schemas (API request/response models).

Embeddings are deliberately never exposed through the API: they are an
internal representation, and returning 384 floats per row would only
bloat responses.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    created_at: datetime


class CandidateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    profile_text: str = Field(min_length=1)


class CandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    profile_text: str
    created_at: datetime


class MatchResult(BaseModel):
    candidate: CandidateRead
    score: float = Field(description="Final ranking score; higher is a better fit")
    semantic_score: float = Field(description="Cosine similarity in [-1, 1]")
    keyword_score: float | None = Field(
        default=None,
        description="Fraction of the job's terms found in the profile (hybrid mode only)",
    )


class MatchResponse(BaseModel):
    job: JobRead
    mode: str = Field(description="Scoring mode used: 'semantic' or 'hybrid'")
    matches: list[MatchResult]

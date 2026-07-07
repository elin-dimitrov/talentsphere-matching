"""Core matching logic, kept free of any web-framework or ORM concerns
so it can be unit-tested in isolation.

Two scoring signals live here:

  * semantic similarity — cosine between embedding vectors, and
  * keyword coverage — the fraction of a job's distinct terms that appear
    in a candidate's text.

Hybrid mode blends them. Rationale: a single-vector cosine measures
*topical direction*, so a candidate listing extra relevant skills can
score marginally lower than a narrower one (each additional topic rotates
their vector). Coverage explicitly rewards matching more of what the job
actually asks for, which is the standard remedy (semantic + lexical is
how production search systems are built).
"""

import re

import numpy as np

# Weight of the semantic signal in hybrid mode; the remainder goes to
# keyword coverage. 0.7 keeps meaning dominant while letting coverage
# break topical ties.
HYBRID_ALPHA = 0.7

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#]*")  # keeps "c++", "c#"

_STOPWORDS = frozenset(
    """a an and are as at be by can etc for from has have if in is it of on
    or our per the their they this to us use using we will with within work
    you your years experience""".split()
)


def extract_terms(text: str) -> set[str]:
    """Distinct, lowercased, non-stopword terms of a text."""
    return {
        token.lower()
        for token in _TOKEN_RE.findall(text)
        if len(token) > 1 and token.lower() not in _STOPWORDS
    }


def keyword_coverage(job_text: str, candidate_text: str) -> float:
    """Fraction of the job's distinct terms present in the candidate text.

    In [0, 1]. Asymmetric on purpose: it asks "how much of the job does
    the candidate cover?", so extra candidate skills never *reduce* the
    score (unlike single-vector cosine).
    """
    job_terms = extract_terms(job_text)
    if not job_terms:
        return 0.0
    return len(job_terms & extract_terms(candidate_text)) / len(job_terms)


def similarity_scores(
    query_embedding: list[float],
    candidate_embeddings: list[list[float]],
) -> np.ndarray:
    """Cosine similarity of the query against each candidate, unsorted.

    Embeddings are expected to be L2-normalized (the embedding layer
    guarantees this), so cosine similarity reduces to a dot product. We
    normalize defensively anyway so the function is correct for any input.
    """
    query = np.asarray(query_embedding, dtype=np.float32)
    matrix = np.asarray(candidate_embeddings, dtype=np.float32)

    query = query / (np.linalg.norm(query) or 1.0)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms

    return matrix @ query


def rank_by_similarity(
    query_embedding: list[float],
    candidate_embeddings: list[list[float]],
) -> list[tuple[int, float]]:
    """Rank candidates by cosine similarity to the query.

    Returns (index, score) pairs sorted by score, highest first. Indices
    refer to positions in `candidate_embeddings`.
    """
    if not candidate_embeddings:
        return []
    scores = similarity_scores(query_embedding, candidate_embeddings)
    order = np.argsort(-scores)
    return [(int(i), float(scores[i])) for i in order]


def rank_hybrid(
    query_embedding: list[float],
    job_text: str,
    candidates: list[tuple[list[float], str]],
    alpha: float = HYBRID_ALPHA,
) -> list[tuple[int, float, float, float]]:
    """Rank candidates by a blend of semantic similarity and keyword coverage.

    `candidates` is a list of (embedding, text) pairs. Returns
    (index, blended, semantic, coverage) tuples sorted by blended score,
    highest first.
    """
    if not candidates:
        return []
    semantic = similarity_scores(query_embedding, [emb for emb, _ in candidates])
    coverage = np.array(
        [keyword_coverage(job_text, text) for _, text in candidates], dtype=np.float32
    )
    blended = alpha * semantic + (1.0 - alpha) * coverage
    order = np.argsort(-blended)
    return [
        (int(i), float(blended[i]), float(semantic[i]), float(coverage[i]))
        for i in order
    ]

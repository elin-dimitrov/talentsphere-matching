"""Tests for hybrid scoring (semantic + keyword coverage).

The headline test reproduces the real observation that motivated the
feature: with pure cosine similarity, a candidate listing *more* relevant
skills can rank below a narrower profile, because extra topics rotate
their single vector away from the job's. Hybrid mode fixes the ordering.
"""

import pytest

from app.matching import extract_terms, keyword_coverage, rank_hybrid


# --- unit: term extraction & coverage --------------------------------------


def test_extract_terms_lowercases_and_drops_stopwords():
    terms = extract_terms("A Senior Python developer with 3 years of experience")
    assert "python" in terms and "senior" in terms and "developer" in terms
    assert "with" not in terms and "of" not in terms  # stopwords
    assert "3" not in terms  # bare numbers carry no skill signal
    assert "a" not in terms  # single letters dropped


def test_extract_terms_keeps_symbolic_language_names():
    assert {"c++", "c#"} <= extract_terms("Knows C++ and C#")


def test_keyword_coverage_is_fraction_of_job_terms():
    job = "python fastapi sql"
    assert keyword_coverage(job, "python everywhere") == 1 / 3
    assert keyword_coverage(job, "python fastapi sql aws docker") == 1.0
    assert keyword_coverage(job, "react angular") == 0.0


def test_extra_candidate_skills_never_reduce_coverage():
    job = "python developer"
    narrow = keyword_coverage(job, "python developer")
    broad = keyword_coverage(job, "python developer mysql nosql aws kubernetes")
    assert broad == narrow == 1.0


def test_coverage_of_empty_job_text_is_zero():
    assert keyword_coverage("", "python") == 0.0


# --- unit: hybrid ranking -----------------------------------------------------


def test_rank_hybrid_breaks_semantic_ties_by_coverage():
    # Two candidates with identical embeddings; only their texts differ.
    job_embedding = [1.0, 0.0]
    candidates = [
        ([1.0, 0.0], "python"),                      # covers 1 of 3 job terms
        ([1.0, 0.0], "python fastapi sql aws"),      # covers 3 of 3
    ]
    ranked = rank_hybrid(job_embedding, "python fastapi sql", candidates)

    assert [i for i, *_ in ranked] == [1, 0]
    top = ranked[0]
    assert top[2] == 1.0  # semantic component (tied)
    assert top[3] == 1.0  # coverage component (full)
    # approx: coverage passes through a float32 array internally
    assert ranked[1][3] == pytest.approx(1 / 3)


def test_rank_hybrid_empty():
    assert rank_hybrid([1.0, 0.0], "python", []) == []


# --- API level -------------------------------------------------------------------


def test_hybrid_rewards_broader_requirement_coverage(client):
    """The Johny Mnemonic scenario: broader relevant profile must not lose.

    With the fake embedder both profiles embed identically (same topic
    vector), mirroring how near-identical real profiles score within
    noise of each other. Keyword coverage then decides.
    """
    job = client.post(
        "/api/jobs",
        json={"title": "Python Developer", "description": "python sql aws frameworks"},
    ).json()
    client.post(
        "/api/candidates",
        json={"name": "Narrow Nick", "profile_text": "python developer"},
    )
    client.post(
        "/api/candidates",
        json={
            "name": "Broad Bella",
            "profile_text": "python developer, frameworks, sql, aws",
        },
    )

    data = client.get(f"/api/jobs/{job['id']}/matches?mode=hybrid").json()
    names = [m["candidate"]["name"] for m in data["matches"]]
    assert names[0] == "Broad Bella"
    assert data["mode"] == "hybrid"

    top = data["matches"][0]
    assert top["keyword_score"] is not None
    assert top["keyword_score"] > data["matches"][1]["keyword_score"]
    # Blended score actually blends: it sits between the two components.
    assert (
        min(top["semantic_score"], top["keyword_score"])
        <= top["score"]
        <= max(top["semantic_score"], top["keyword_score"])
    )


def test_semantic_mode_has_no_keyword_component(client):
    job = client.post(
        "/api/jobs", json={"title": "Dev", "description": "python"}
    ).json()
    client.post("/api/candidates", json={"name": "A", "profile_text": "python"})

    data = client.get(f"/api/jobs/{job['id']}/matches?mode=semantic").json()
    assert data["mode"] == "semantic"
    match = data["matches"][0]
    assert match["keyword_score"] is None
    assert match["score"] == match["semantic_score"]


def test_default_mode_is_hybrid(client):
    job = client.post(
        "/api/jobs", json={"title": "Dev", "description": "python"}
    ).json()
    client.post("/api/candidates", json={"name": "A", "profile_text": "python"})

    data = client.get(f"/api/jobs/{job['id']}/matches").json()
    assert data["mode"] == "hybrid"


def test_invalid_mode_is_rejected(client):
    job = client.post(
        "/api/jobs", json={"title": "Dev", "description": "python"}
    ).json()
    assert client.get(f"/api/jobs/{job['id']}/matches?mode=magic").status_code == 422

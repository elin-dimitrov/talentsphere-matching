"""End-to-end API tests using the fake embedder from conftest."""


def make_job(client, title="Senior Python Developer", description="python fastapi sql"):
    response = client.post("/api/jobs", json={"title": title, "description": description})
    assert response.status_code == 201
    return response.json()


def make_candidate(client, name, profile_text):
    response = client.post(
        "/api/candidates", json={"name": name, "profile_text": profile_text}
    )
    assert response.status_code == 201
    return response.json()


# --- CRUD ------------------------------------------------------------------


def test_create_and_list_jobs(client):
    job = make_job(client)
    assert job["title"] == "Senior Python Developer"
    assert "embedding" not in job  # internal representation stays internal

    jobs = client.get("/api/jobs").json()
    assert [j["id"] for j in jobs] == [job["id"]]


def test_create_and_list_candidates(client):
    candidate = make_candidate(client, "Ana", "python developer, 5 years")
    assert candidate["name"] == "Ana"

    candidates = client.get("/api/candidates").json()
    assert [c["id"] for c in candidates] == [candidate["id"]]


def test_delete_job(client):
    job = make_job(client)
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def test_delete_missing_candidate_returns_404(client):
    assert client.delete("/api/candidates/999").status_code == 404


# --- Validation --------------------------------------------------------------


def test_empty_fields_are_rejected(client):
    assert client.post("/api/jobs", json={"title": "", "description": "x"}).status_code == 422
    assert client.post("/api/jobs", json={"title": "x", "description": ""}).status_code == 422
    assert (
        client.post("/api/candidates", json={"name": "x", "profile_text": ""}).status_code
        == 422
    )


# --- Matching -----------------------------------------------------------------


def test_matches_are_ranked_by_semantic_similarity(client):
    job = make_job(client, "Python Backend Dev", "python fastapi sql backend")
    make_candidate(client, "Frontend Fiona", "react react react")
    make_candidate(client, "Backend Boris", "python fastapi sql")
    make_candidate(client, "Fullstack Filip", "python react")

    response = client.get(f"/api/jobs/{job['id']}/matches")
    assert response.status_code == 200
    data = response.json()

    names = [m["candidate"]["name"] for m in data["matches"]]
    scores = [m["score"] for m in data["matches"]]

    assert names == ["Backend Boris", "Fullstack Filip", "Frontend Fiona"]
    assert scores == sorted(scores, reverse=True)
    assert all(-1.0 <= s <= 1.0 for s in scores)


def test_matches_respects_limit(client):
    job = make_job(client)
    for i in range(5):
        make_candidate(client, f"C{i}", "python")

    data = client.get(f"/api/jobs/{job['id']}/matches?limit=2").json()
    assert len(data["matches"]) == 2


def test_matches_with_no_candidates_is_empty(client):
    job = make_job(client)
    data = client.get(f"/api/jobs/{job['id']}/matches").json()
    assert data["matches"] == []
    assert data["job"]["id"] == job["id"]


def test_matches_for_missing_job_returns_404(client):
    assert client.get("/api/jobs/12345/matches").status_code == 404

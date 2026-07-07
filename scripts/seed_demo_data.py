"""Seed a running server with demo jobs and candidates.

Usage (server must be running):
    python scripts/seed_demo_data.py [base_url]

Defaults to http://127.0.0.1:8000. Uses only the standard library so it
works in any environment where Python is available.
"""

import json
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

JOBS = [
    {
        "title": "Senior Python Backend Developer",
        "description": (
            "We are looking for an experienced backend engineer to build REST "
            "APIs with FastAPI, design PostgreSQL schemas, and integrate "
            "message queues (RabbitMQ). Strong testing culture with pytest. "
            "Experience with Docker and CI/CD pipelines is a plus."
        ),
    },
    {
        "title": "Frontend Engineer (React)",
        "description": (
            "Build modern single-page applications with React and TypeScript. "
            "You will own UI components, state management, and collaborate "
            "closely with designers. Experience with Vite, testing-library, "
            "and accessibility best practices expected."
        ),
    },
    {
        "title": "Machine Learning Engineer",
        "description": (
            "Deploy and maintain ML models in production. NLP experience with "
            "transformers and sentence embeddings, model serving, vector "
            "databases, and Python data tooling (numpy, pandas, scikit-learn)."
        ),
    },
]

CANDIDATES = [
    {
        "name": "Maria Petrova",
        "profile_text": (
            "Backend developer with 6 years of Python. Built microservices "
            "with FastAPI and Flask, PostgreSQL and Redis, RabbitMQ consumers, "
            "extensive pytest suites, Docker deployments on Kubernetes."
        ),
    },
    {
        "name": "Georgi Ivanov",
        "profile_text": (
            "Frontend specialist: 5 years of React, TypeScript, Next.js. "
            "Design systems, component libraries, Jest and Playwright testing, "
            "performance optimization for large SPAs."
        ),
    },
    {
        "name": "Elena Dimitrova",
        "profile_text": (
            "Data scientist turned ML engineer. Fine-tuned transformer models "
            "for text classification, built embedding-based search with FAISS, "
            "productionized models with FastAPI and MLflow."
        ),
    },
    {
        "name": "Stefan Kolev",
        "profile_text": (
            "Full-stack developer: Django and Django REST Framework on the "
            "backend, some Vue.js on the frontend. Celery task queues, MySQL, "
            "unit testing, AWS deployments."
        ),
    },
    {
        "name": "Ana Todorova",
        "profile_text": (
            "Junior developer, 1 year of experience. Python scripting, small "
            "Flask apps, learning SQL and Git. Very motivated, strong CS "
            "fundamentals from university."
        ),
    },
]


def post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read())


def main() -> None:
    for job in JOBS:
        created = post("/api/jobs", job)
        print(f"Created job #{created['id']}: {created['title']}")
    for candidate in CANDIDATES:
        created = post("/api/candidates", candidate)
        print(f"Created candidate #{created['id']}: {created['name']}")
    print("\nDone. Open the UI and press 'Rank candidates' on any job.")


if __name__ == "__main__":
    main()

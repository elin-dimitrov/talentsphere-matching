FROM python:3.12-slim

# uv binary from the official distroless image (pinned for reproducibility)
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

WORKDIR /app
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

# Install locked dependencies first, in their own layer: code changes
# won't invalidate the (large) dependency layer.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

# Pre-download the embedding model at build time so the container starts
# fast and works without internet access. Trade-off: a larger image
# (~+100 MB) in exchange for predictable, offline startup.
RUN uv run python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

COPY backend/app ./app
# The app resolves the frontend dir two levels above the package
# (/app/app -> /), so /frontend is where it looks inside the container.
COPY frontend /frontend

ENV PATH="/app/.venv/bin:$PATH"
ENV DATABASE_URL=sqlite:////data/talentsphere.db
VOLUME /data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

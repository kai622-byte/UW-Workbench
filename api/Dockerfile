# Build from the repository root: docker build -f api/Dockerfile .
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

RUN pip install --no-cache-dir "uv>=0.11,<0.12"

WORKDIR /app

# Dependencies first, so editing code does not reinstall them.
COPY pyproject.toml uv.lock ./
COPY api/pyproject.toml api/pyproject.toml
COPY synth/pyproject.toml synth/pyproject.toml
COPY evals/pyproject.toml evals/pyproject.toml
RUN uv sync --frozen --no-dev --all-packages --no-install-workspace

COPY api api
COPY synth synth
# The accuracy report and its recorded model responses travel with the API.
COPY evals evals
RUN uv sync --frozen --no-dev --all-packages

WORKDIR /app/api
EXPOSE 8000

# Migrate, seed if the database is empty, then serve.
CMD ["sh", "-c", "python -m app.seed --ground-truth /app/synth/out/ground_truth.json && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]

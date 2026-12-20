# Backend image. Build context is the repo root (see docker/compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Run as a normal user, not root, so a bug in the app cannot act as admin in the container.
RUN useradd --create-home --uid 10001 trustdesk

WORKDIR /app

# Dependencies come from pyproject.toml, so there is one list, not two.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

USER trustdesk
EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

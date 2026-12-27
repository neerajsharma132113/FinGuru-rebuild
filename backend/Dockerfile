# Build from the repository root:  docker build -f backend/Dockerfile -t finguru-api .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install packages first so this layer is cached until requirements.txt changes
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY ml ml
COPY backend backend

# Make the synthetic data and train the Risk Analyzer model while building,
# the same way the Render build does. Nothing is committed to git.
RUN python ml/generate_data.py && python ml/train_final.py

# Do not run as root
RUN useradd --create-home --uid 1000 app && chown -R app:app /app
USER app

WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT', '8000'))"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# Propagraph online: the newspaper plus the read-only article / fact-check API (propagraph/api.py), for Cloud Run.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/models HF_HUB_DISABLE_PROGRESS_BARS=1 HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app
COPY requirements.txt requirements-ai.txt ./
RUN pip install --no-cache-dir -r requirements-ai.txt

COPY propagraph/ propagraph/
COPY data/technique_thresholds.json data/
COPY web/ web/
COPY factchecks.rl propagraph.rl ./

# Download the multilingual model at build time, so the first visitor does not wait for it.
RUN python -c "from propagraph import semantic; semantic.embed_one('warm up')" \
 && useradd --create-home --uid 10001 app && chown -R app /models
USER app

EXPOSE 8080
CMD ["python", "-m", "propagraph.api"]

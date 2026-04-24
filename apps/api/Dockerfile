FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl nodejs npm tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.docker.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

RUN pip install --no-cache-dir faiss-cpu sentence-transformers

COPY apps/api/package*.json /tmp/api-node/
RUN cd /tmp/api-node \
    && PUPPETEER_SKIP_DOWNLOAD=true npm ci --omit=dev --ignore-scripts \
    && mkdir -p /app/apps/api \
    && cp -a node_modules /app/apps/api/node_modules

COPY apps/api /app/apps/api
COPY run.py server.py /app/
COPY token_limits.json /app/token_limits.json

WORKDIR /app/apps/api

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

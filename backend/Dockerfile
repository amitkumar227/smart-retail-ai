FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY ml_engine /app/ml_engine
COPY backend /app/backend

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e /app/ml_engine -e /app/backend

WORKDIR /app/backend
ENV PYTHONPATH=/app:/app/backend

EXPOSE 8000

# syntax=docker/dockerfile:1

# Étape 1 : installation des dépendances
FROM python:3.12.16-slim-trixie AS builder

WORKDIR /app

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# Étape 2 : image finale
FROM python:3.12.16-slim-trixie

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY worker.py .

ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin worker \
    && chown -R worker:worker /app /opt/venv

USER 10001

EXPOSE 9100

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9100/metrics', timeout=3)"]

CMD ["python", "worker.py"]
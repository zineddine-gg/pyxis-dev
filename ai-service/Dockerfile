FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# OCR des PDF scannés (arabe + français) et conversion des anciens .doc.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-ara \
        tesseract-ocr-fra \
        libreoffice-writer-nogui \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY ingest/ ingest/
COPY scripts/ scripts/
COPY migrations/ migrations/
COPY config/ config/
# Suite 12, tâche 94 : textes officiels (loi 24-04, décret 19-59, loi 25-11) dans l'image, indexés au premier démarrage
# par le service « ia-textes » ; fichiers déposés depuis l'application dans un volume (/app/uploads).
COPY corpus/ corpus/
ENV CORPUS_DIR=/app/corpus UPLOADS_DIR=/app/uploads
RUN mkdir -p /app/uploads

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

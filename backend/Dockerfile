# Image de l'API CADM (FastAPI) et du worker Celery.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt requirements-deploy.txt requirements-dictee.txt ./
RUN pip install --default-timeout=1000 --no-cache-dir -r requirements.txt -r requirements-deploy.txt
# Dictée vocale (facultatif, image plus lourde) : docker compose build --build-arg INSTALL_DICTEE=true
ARG INSTALL_DICTEE=false
RUN if [ "$INSTALL_DICTEE" = "true" ]; then pip install --no-cache-dir -r requirements-dictee.txt; fi

COPY app ./app
COPY scripts ./scripts
RUN mkdir -p uploads modeles

EXPOSE 8000
# Suite 4, tâche 30 : nombre de processus uvicorn par WEB_CONCURRENCY (lu par uvicorn ; 1 par défaut).
ENV WEB_CONCURRENCY=1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

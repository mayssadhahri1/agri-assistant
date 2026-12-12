# Image de l'API de l'assistant agricole (FastAPI), pour un serveur sans carte graphique.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/hf_cache

WORKDIR /app

# PyTorch en version CPU : évite ~3 Go de bibliothèques GPU inutiles ici
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Utilisateur sans droits d'administration + dossiers de données (montés en volumes par docker-compose)
RUN useradd --create-home agri \
 && mkdir -p /data/hf_cache uploads documents/agriculture vector_db emails_dev \
 && chown -R agri:agri /app /data
USER agri

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

ENTRYPOINT ["sh", "docker-entrypoint.sh"]

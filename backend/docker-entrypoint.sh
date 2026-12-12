#!/bin/sh
# Démarrage du conteneur : attendre la base, préparer les tables et l'admin, lancer l'API.
set -e

echo "Attente de la base de données..."
python - <<'PY'
import sys, time
from sqlalchemy import create_engine, text
from app.config import settings
for essai in range(60):
    try:
        with create_engine(settings.database_url).connect() as c:
            c.execute(text("SELECT 1"))
        sys.exit(0)
    except Exception:
        time.sleep(2)
sys.exit("Base de données injoignable")
PY

python creer_admin.py

exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"

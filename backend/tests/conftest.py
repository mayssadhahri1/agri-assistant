"""Configuration commune des tests pytest.

Tout est isolé : base SQLite temporaire, dossiers temporaires (photos, documents, audio),
faux services (Ollama, Open-Meteo, ChromaDB, Whisper, voix...). Aucun serveur à lancer.

    cd backend
    pip install -r requirements-dev.txt
    pytest
"""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

ICI = Path(__file__).resolve().parent
BACKEND = ICI.parent
sys.path.insert(0, str(ICI / "fakes"))          # faux chromadb, transformers, whisper, edge-tts...
sys.path.insert(0, str(BACKEND))

TMP = Path(tempfile.mkdtemp(prefix="agri_tests_"))
# TEST_DATABASE_URL permet de lancer les mêmes tests sur PostgreSQL ou MySQL (ex. dans GitHub Actions)
os.environ.update({
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{TMP / 'test.db'}",
    "JWT_SECRET": "cle-de-test-suffisamment-longue-pour-pytest-1234567890",
    "HF_HOME": "",
    "VLM_PRECHAUFFAGE": "false",
    "RAG_INDEXATION_AUTO": "false",
    "ENVIRONNEMENT": "dev",
    "OLLAMA_URL": "http://ollama-test:11434",
})

from sqlalchemy import event  # noqa: E402

from app.database import engine  # noqa: E402


if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _cles_etrangeres(connexion, _):
        """SQLite : activer les ON DELETE CASCADE (comme MySQL / PostgreSQL)."""
        connexion.execute("PRAGMA foreign_keys=ON")


from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402
from app.database import Base, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import conversations as r_conversations, documents as r_documents  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services import base_documents, photos, voix  # noqa: E402

# ---------------------------------------------------------------- dossiers temporaires
DOCS = TMP / "documents" / "agriculture"
DOCS.mkdir(parents=True)
photos.UPLOAD_DIR = r_conversations.UPLOAD_DIR = TMP / "uploads"
photos.PHOTOS_DIR = TMP / "uploads" / "photos"
base_documents.DOSSIER_DOCUMENTS = r_documents.DOSSIER_DOCUMENTS = DOCS
voix.DOSSIER_TMP = TMP / "uploads" / "tmp"
GUIDE = BACKEND / "documents" / "agriculture" / "guide_pratique_olivier.pdf"


# ---------------------------------------------------------------- faux réseau (Ollama, Open-Meteo)
class _Reponse(io.BytesIO):
    def __init__(self, corps: bytes, type_contenu="application/json"):
        super().__init__(corps)
        self.status = 200
        self.headers = _Entetes(type_contenu)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class _Entetes(dict):
    def __init__(self, type_contenu):
        super().__init__({"Content-Type": type_contenu})

    def get_content_type(self):
        return self["Content-Type"].split(";")[0]

    def get_content_charset(self):
        return "utf-8"


class FauxReseau:
    """Remplace urllib.request.urlopen pour Ollama et Open-Meteo ; le reste passe au vrai réseau local."""

    def __init__(self):
        self.vrai_urlopen = urllib.request.urlopen
        self.reinitialiser()

    def reinitialiser(self):
        self.ollama_en_panne = False
        self.meteo_en_panne = False
        self.appels_vlm = 0
        self.appels_meteo = 0
        self.urls_meteo = []      # adresses demandées à Open-Meteo (contrôle de la confidentialité)
        self.derniere_demande = None
        self.meteo = {
            "current": {"temperature_2m": 18.0, "relative_humidity_2m": 88, "wind_speed_10m": 10.0},
            "daily": {"time": ["j1", "j2", "j3"], "temperature_2m_max": [20, 21, 19],
                      "temperature_2m_min": [11, 12, 10], "precipitation_sum": [4.2, 1.0, 0],
                      "precipitation_probability_max": [80, 45, 10], "relative_humidity_2m_mean": [86, 78, 70]},
        }

    def reponse_vlm(self, demande: dict) -> dict:
        texte = demande["messages"][-1]["content"]
        arabe = "أجب" in demande["messages"][0]["content"]
        confiance = 0.3 if "doute" in texte else 0.8
        return {"observations": "Feuilles jaunies", "diagnostic": "نقص الآزوت" if arabe else "Carence en azote",
                "confiance": confiance, "causes": ["Sol pauvre"], "actions": ["Apporter un engrais azoté [1]"],
                "contacter_expert": "Si cela continue", "questions_complementaires": []}

    def __call__(self, requete, *args, **kwargs):
        url = requete if isinstance(requete, str) else requete.full_url
        if "open-meteo" in url:
            if self.meteo_en_panne:
                raise OSError("pas d'internet")
            self.appels_meteo += 1
            self.urls_meteo.append(url)
            return _Reponse(json.dumps(self.meteo).encode())
        if "ollama-test" in url:
            if self.ollama_en_panne:
                raise urllib.error.URLError("connexion refusée")
            if url.endswith("/api/tags"):
                return _Reponse(json.dumps({"models": [{"name": "qwen3-vl:2b-instruct"}]}).encode())
            demande = json.loads(requete.data)
            if url.endswith("/api/generate"):
                return _Reponse(b"{}")
            self.appels_vlm += 1
            self.derniere_demande = demande
            contenu = json.dumps(self.reponse_vlm(demande), ensure_ascii=False)
            if demande.get("stream"):
                morceaux = [contenu[i:i + 5] for i in range(0, len(contenu), 5)]
                lignes = [json.dumps({"message": {"content": m}, "done": False}) for m in morceaux]
                lignes.append(json.dumps({"done": True}))
                return _Reponse(("\n".join(lignes) + "\n").encode())
            return _Reponse(json.dumps({"message": {"role": "assistant", "content": contenu}}).encode())
        return self.vrai_urlopen(requete, *args, **kwargs)


import urllib.error  # noqa: E402

RESEAU = FauxReseau()
urllib.request.urlopen = RESEAU


# ---------------------------------------------------------------- fixtures
@pytest.fixture(scope="session")
def client():
    Base.metadata.drop_all(engine)     # base de test toujours vide au départ
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add(models.User(nom="Admin test", email="admin@test.tn", password_hash=hash_password("Admin1234"),
                           role="admin", statut="valide"))
        db.commit()
    with TestClient(app) as c:
        yield c
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _remise_a_zero():
    """Entre deux tests : limites, caches et faux réseau remis à zéro."""
    from app.services import limites, meteo, vlm
    limites.limiteur._evenements.clear()
    vlm._cache = None
    meteo._cache_meteo = None
    RESEAU.reinitialiser()
    yield


@pytest.fixture(scope="session")
def admin(client):
    r = client.post("/auth/login/json", json={"identifiant": "admin@test.tn", "password": "Admin1234"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


_compteur = [0]


def nouveau_compte(client, admin, role="agriculteur"):
    """Crée un compte validé par l'admin ; renvoie (en-têtes d'authentification, utilisateur)."""
    _compteur[0] += 1
    email = f"{role}{_compteur[0]}_{int(time.time() * 1000)}@test.tn"
    u = client.post("/admin/users", json={"nom": f"Test {role}", "email": email, "password": "motdepasse1",
                                          "role": role}, headers=admin).json()
    tok = client.post("/auth/login/json", json={"identifiant": email, "password": "motdepasse1"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}, u


@pytest.fixture
def agriculteur(client, admin):
    return nouveau_compte(client, admin)[0]


@pytest.fixture
def expert(client, admin):
    return nouveau_compte(client, admin, "expert")[0]


def photo_jpeg(couleur=(110, 150, 70), taille=(400, 300)) -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", taille, couleur)
    d = ImageDraw.Draw(img)
    for x in range(20, taille[0] - 40, 40):       # des détails : la photo n'est pas « floue »
        d.ellipse([x, 100, x + 25, 125], fill=(200, 190, 50))
        d.line([x, 0, x + 30, taille[1]], fill=(40, 60, 20), width=3)
    tampon = io.BytesIO()
    img.save(tampon, "JPEG")
    return tampon.getvalue()


def conversation(client, en_tetes, **parcelle) -> int:
    pid = None
    if parcelle:
        pid = client.post("/parcelles", json={"nom": "Parcelle test", **parcelle}, headers=en_tetes).json()["id"]
    return client.post("/conversations", json={"parcelle_id": pid} if pid else {}, headers=en_tetes).json()["id"]


def poser(client, en_tetes, cid, question, photos=()):
    fichiers = [("photos", (f"p{i}.jpg", p, "image/jpeg")) for i, p in enumerate(photos)]
    return client.post(f"/conversations/{cid}/messages", data={"question": question}, files=fichiers,
                       headers=en_tetes)

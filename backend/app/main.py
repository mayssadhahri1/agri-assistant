import os

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .routers import admin, assistant, auth, conversations, documents, expert, parcelles, supervision
from .services.photos import UPLOAD_DIR

# F2 : dossier du modèle d'embeddings du RAG (à mettre sur D: si le disque C: est plein)
if settings.hf_home:
    os.environ.setdefault("HF_HOME", settings.hf_home)

app = FastAPI(
    title="Assistant agricole intelligent (VLM + RAG)",
    description="API backend : comptes, parcelles, questions/réponses, base de connaissances.",
    version="0.1.0",
)
# --- Étape 15 : sécurité ---
CLES_FAIBLES = {"dev-secret-a-changer", "change-moi-par-une-longue-cle-secrete", ""}
if settings.jwt_secret in CLES_FAIBLES or len(settings.jwt_secret) < 32:
    if settings.environnement == "prod":
        raise RuntimeError("JWT_SECRET trop faible : générez-en une avec "
                           "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
    print("[Sécurité] JWT_SECRET de développement : à changer avant la mise en production")

origines = [o.strip() for o in settings.cors_origines.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origines,          # CORS_ORIGINES dans .env (ex. l'adresse du dashboard)
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def entetes_securite(request, call_next):
    """En-têtes de sécurité classiques sur toutes les réponses."""
    reponse = await call_next(request)
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
    reponse.headers.setdefault("X-Frame-Options", "DENY")
    reponse.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.https:
        reponse.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return reponse


@app.on_event("startup")
def prechauffer_modele():
    """Étape 15 : charge le VLM dans Ollama en arrière-plan (la 1re question n'attend pas)."""
    if settings.vlm_prechauffage:
        import threading

        from .services.vlm import prechauffer
        threading.Thread(target=prechauffer, daemon=True).start()


def _indexer_si_vide():
    """Remplit ChromaDB à partir des PDF de documents/agriculture quand la base est vide
    (premier lancement après un clone : vector_db n'est pas dans le dépôt)."""
    try:
        from .services.rag.vector_store import get_collection_stats
        if get_collection_stats()["nombre_chunks"] == 0:
            print(f"[RAG] base vide : indexation des documents ({_indexer_tous_les_documents()} extraits)")
    except Exception as e:   # RAG non installé ou erreur : l'API démarre quand même
        print(f"[RAG] indexation automatique impossible : {e}")


def _indexer_tous_les_documents() -> int:
    """PDF, Word (fiches par culture, en français et en arabe), pages web et corrections d'experts,
    avec leurs métadonnées (culture, langue) pour les filtres du RAG."""
    from .database import SessionLocal
    from .models import Document
    from .services import base_documents
    with SessionLocal() as db:
        base_documents.synchroniser(db)
        total = 0
        for doc in db.query(Document).all():
            base_documents.indexer(doc)
            total += doc.nb_chunks
        db.commit()
    return total


@app.on_event("startup")
def charger_parametres():
    """F8 : réglages choisis dans le dashboard (modèle, seuil, RAG), gardés dans la table parametres."""
    from .database import SessionLocal, engine
    from .models import Parametre
    from .services.parametres import appliquer
    try:
        Parametre.__table__.create(bind=engine, checkfirst=True)   # table créée si elle manque encore
        with SessionLocal() as db:
            appliquer(db)
    except Exception as e:   # table absente (lancez creer_admin.py) : on garde les valeurs du .env
        print(f"[Paramètres] valeurs du .env utilisées : {type(e).__name__}")


@app.on_event("startup")
def preparer_rag():
    if settings.rag_indexation_auto:
        import threading
        threading.Thread(target=_indexer_si_vide, daemon=True).start()

app.include_router(auth.router)
app.include_router(admin.router)      # validation des comptes (rôle admin)
app.include_router(parcelles.router)
app.include_router(conversations.router)
app.include_router(assistant.router)     # état de l'assistant IA (Ollama)
app.include_router(expert.router)        # F7 : file de l'expert
app.include_router(documents.router)     # F8 : gestion des documents du RAG
app.include_router(supervision.router)   # F8 : parcelles, conversations, journal, réglages (admin)

# RAG : chargé seulement si chromadb / sentence-transformers sont installés,
# pour que le reste de l'API démarre même sans ces bibliothèques lourdes.
try:
    from app.services.rag.rag_routes import router as rag_router
    app.include_router(rag_router)
except ImportError as e:
    print(f"[RAG désactivé] dépendance manquante : {e.name}. Lancez : pip install -r requirements.txt")

# Photos accessibles via /uploads/photos/<nom>.jpg
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


def _fichiers_en_binary(noeud):
    """Swagger UI n'affiche pas de bouton « Choisir un fichier » pour le format
    OpenAPI 3.1 (contentMediaType). On ajoute format=binary pour qu'il le fasse."""
    if isinstance(noeud, dict):
        if noeud.get("contentMediaType") == "application/octet-stream":
            noeud["format"] = "binary"
        for valeur in noeud.values():
            _fichiers_en_binary(valeur)
    elif isinstance(noeud, list):
        for valeur in noeud:
            _fichiers_en_binary(valeur)


def custom_openapi():
    if not app.openapi_schema:
        schema = FastAPI.openapi(app)
        _fichiers_en_binary(schema)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.get("/health", tags=["Système"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connectée"}

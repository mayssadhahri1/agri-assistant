"""F8 : gestion des documents de la base de connaissances (RAG de Nour).

Les PDF sont rangés dans backend/documents/agriculture et leurs extraits dans ChromaDB.
La table `documents` garde la liste (titre, culture, statut, nombre d'extraits).
"""
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Document

DOSSIER_DOCUMENTS = Path(__file__).resolve().parents[2] / "documents" / "agriculture"
MAX_PDF_OCTETS = 20 * 1024 * 1024   # 20 Mo


class RAGIndisponible(Exception):
    """chromadb / sentence-transformers / pymupdf ne sont pas installés."""


def _rag():
    """Fonctions du RAG de Nour (importées au besoin : le chargement du modèle est long)."""
    try:
        from .rag.indexer import index_pdf
        from .rag.vector_store import collection, delete_document
    except Exception as e:
        raise RAGIndisponible(f"RAG indisponible ({type(e).__name__}) : pip install -r requirements.txt")
    return index_pdf, delete_document, collection


def nom_de_fichier_sur(nom: str) -> str:
    """« Guide Tomate (2024).pdf » -> « Guide_Tomate_2024.pdf » (pas de chemin, pas d'accents bizarres)."""
    nom = Path(nom or "").name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(nom).stem).strip("._") or "document"
    return f"{base[:120]}.pdf"


def compter_extraits(fichier: str) -> int:
    _, _, collection = _rag()
    return len(collection.get(where={"source": fichier}, include=[]).get("ids", []))


def synchroniser(db: Session) -> None:
    """Ajoute dans la table les PDF déjà présents sur le disque (ex. ceux de Nour)."""
    if not DOSSIER_DOCUMENTS.exists():
        return
    connus = set(db.scalars(select(Document.fichier)).all())
    ajout = False
    for pdf in sorted(DOSSIER_DOCUMENTS.glob("*.pdf")):
        if pdf.name in connus:
            continue
        try:
            n = compter_extraits(pdf.name)
        except RAGIndisponible:
            n = 0
        db.add(Document(titre=pdf.stem.replace("_", " "), fichier=pdf.name, type="pdf",
                        statut="indexe" if n else "en_attente", nb_chunks=n))
        ajout = True
    if ajout:
        db.commit()


def indexer(doc: Document) -> None:
    """(Ré)indexe le PDF : supprime ses anciens extraits puis découpe et enregistre à nouveau."""
    index_pdf, delete_document, _ = _rag()
    chemin = DOSSIER_DOCUMENTS / doc.fichier
    try:
        delete_document(doc.fichier)
        index_pdf(str(chemin))
        doc.nb_chunks = compter_extraits(doc.fichier)
        doc.statut = "indexe" if doc.nb_chunks else "erreur"   # PDF sans texte (scan) -> erreur
    except RAGIndisponible:
        raise
    except Exception:
        doc.statut, doc.nb_chunks = "erreur", 0


def supprimer(doc: Document) -> None:
    """Retire les extraits de ChromaDB et le fichier du disque."""
    try:
        _, delete_document, _ = _rag()
        delete_document(doc.fichier)
    except RAGIndisponible:
        pass
    (DOSSIER_DOCUMENTS / doc.fichier).unlink(missing_ok=True)

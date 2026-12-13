"""F8 : gestion des documents de la base de connaissances (RAG de Nour).

Les PDF sont rangés dans backend/documents/agriculture et leurs extraits dans ChromaDB.
La table `documents` garde la liste (titre, culture, statut, nombre d'extraits).
"""
import json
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
    extension = Path(nom).suffix.lower() if Path(nom).suffix.lower() in (".pdf", ".docx") else ".pdf"
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(nom).stem).strip("._") or "document"
    return f"{base[:120]}{extension}"


def compter_extraits(fichier: str) -> int:
    _, _, collection = _rag()
    return len(collection.get(where={"source": fichier}, include=[]).get("ids", []))


def catalogue() -> dict:
    """documents/agriculture/catalogue.json : titre, culture, thème et langue des documents fournis avec le projet
    (servent aux filtres du RAG : culture, langue)."""
    try:
        return json.loads((DOSSIER_DOCUMENTS / "catalogue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def synchroniser(db: Session) -> None:
    """Ajoute dans la table les PDF et Word déjà présents sur le disque (ex. ceux de Nour),
    avec les informations du catalogue."""
    if not DOSSIER_DOCUMENTS.exists():
        return
    infos = catalogue()
    ajout = False
    # Documents déjà connus mais sans culture ni langue : complétés depuis le catalogue
    for doc in db.scalars(select(Document).where(Document.fichier.in_(list(infos)))).all():
        i = infos[doc.fichier]
        if doc.culture is None and doc.langue is None:
            doc.titre, doc.culture, doc.theme, doc.langue = i["titre"], i.get("culture"), i.get("theme"), i.get("langue")
            ajout = True
    connus = set(db.scalars(select(Document.fichier)).all())
    fichiers = sorted(list(DOSSIER_DOCUMENTS.glob("*.pdf")) + list(DOSSIER_DOCUMENTS.glob("*.docx")))
    for pdf in fichiers:
        if pdf.name in connus:
            continue
        try:
            n = compter_extraits(pdf.name)
        except RAGIndisponible:
            n = 0
        i = infos.get(pdf.name, {})
        db.add(Document(titre=i.get("titre") or pdf.stem.replace("_", " "), fichier=pdf.name,
                        type=pdf.suffix.lstrip(".").lower(), culture=i.get("culture"), theme=i.get("theme"),
                        langue=i.get("langue"), statut="indexe" if n else "en_attente", nb_chunks=n))
        ajout = True
    if ajout:
        db.commit()


def source_de(doc: Document) -> str:
    """Nom utilisé dans ChromaDB : le nom du fichier, ou l'adresse pour une page web."""
    return doc.fichier


def indexer(doc: Document) -> None:
    """(Ré)indexe le document : supprime ses anciens extraits puis découpe et enregistre à nouveau.
    PDF (lecteur de Nour), Word (.docx) ou page web ; les métadonnées servent aux filtres."""
    _, delete_document, _ = _rag()
    from .extraction import ExtractionImpossible, extraire_docx, extraire_pdf, extraire_web
    from .rag.indexer import prepare_chunks
    from .rag.text_chunker import create_chunks
    from .rag.vector_store import add_documents
    from .recherche import invalider_cache

    source = source_de(doc)
    try:
        if doc.type == "web":
            pages = extraire_web(doc.fichier)
        elif doc.type == "docx":
            pages = extraire_docx(DOSSIER_DOCUMENTS / doc.fichier, source)
        else:
            pages = extraire_pdf(DOSSIER_DOCUMENTS / doc.fichier, source)
        morceaux = prepare_chunks(create_chunks(pages), Path(source))
        infos = {"culture": doc.culture or "toutes", "region": doc.region or "toutes",
                 "saison": doc.saison or "toute_annee", "langue": doc.langue, "theme": doc.theme,
                 "titre": doc.titre, "type": doc.type}
        for m in morceaux:
            m.update(infos)
        delete_document(source)
        add_documents(morceaux)
        doc.nb_chunks = compter_extraits(source)
        doc.statut = "indexe" if doc.nb_chunks else "erreur"   # aucun texte (PDF scanné...) -> erreur
    except RAGIndisponible:
        raise
    except (ExtractionImpossible, Exception):
        doc.statut, doc.nb_chunks = "erreur", 0
    finally:
        invalider_cache()


def supprimer(doc: Document) -> None:
    """Retire les extraits de ChromaDB et le fichier du disque."""
    try:
        _, delete_document, _ = _rag()
        delete_document(source_de(doc))
    except RAGIndisponible:
        pass
    if doc.type != "web":
        (DOSSIER_DOCUMENTS / doc.fichier).unlink(missing_ok=True)
    from .recherche import invalider_cache
    invalider_cache()

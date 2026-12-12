"""F8 : gestion des documents de la base de connaissances (admin et expert)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Document, User
from ..schemas import Culture, DocumentOut, Langue
from ..security import require_roles
from ..services.base_documents import (
    DOSSIER_DOCUMENTS, MAX_PDF_OCTETS, RAGIndisponible, indexer, nom_de_fichier_sur, supprimer, synchroniser,
)

router = APIRouter(prefix="/documents", tags=["Documents (base de connaissances)"])
gestionnaire = require_roles("admin", "expert")


def _get_document(db: Session, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    return doc


@router.get("", response_model=list[DocumentOut])
def lister_documents(db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Tous les documents (les PDF déjà sur le disque sont ajoutés automatiquement)."""
    synchroniser(db)
    return db.scalars(select(Document).order_by(Document.created_at.desc(), Document.id.desc())).all()


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def ajouter_document(
    fichier: UploadFile = File(description="Document PDF (20 Mo maximum)"),
    titre: str | None = Form(default=None, max_length=255, description="Vide = nom du fichier"),
    culture: Culture | None = Form(default=None),
    theme: str | None = Form(default=None, max_length=100, description="Ex. : maladies, irrigation, taille"),
    langue: Langue | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(gestionnaire),
):
    """Ajoute un PDF et l'indexe tout de suite (l'assistant peut ensuite s'en servir)."""
    if not (fichier.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Seuls les fichiers PDF sont acceptés")
    contenu = await fichier.read()
    if len(contenu) > MAX_PDF_OCTETS:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "PDF trop gros (20 Mo maximum)")
    if not contenu.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ce fichier n'est pas un vrai PDF")
    nom = nom_de_fichier_sur(fichier.filename)
    chemin = DOSSIER_DOCUMENTS / nom
    if chemin.exists() or db.scalar(select(Document).where(Document.fichier == nom)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Un document « {nom} » existe déjà")

    DOSSIER_DOCUMENTS.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    doc = Document(titre=(titre or "").strip() or chemin.stem.replace("_", " "), fichier=nom, type="pdf",
                   culture=culture, theme=theme, langue=langue, uploaded_by=user.id)
    db.add(doc)
    db.commit()
    try:
        await run_in_threadpool(indexer, doc)
    except RAGIndisponible as e:
        doc.statut = "erreur"
        db.commit()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/{document_id}/reindexer", response_model=DocumentOut)
async def reindexer_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Refait le découpage du PDF (après une mise à jour du fichier ou en cas d'erreur)."""
    doc = _get_document(db, document_id)
    if not (DOSSIER_DOCUMENTS / doc.fichier).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Le fichier PDF n'existe plus sur le disque")
    try:
        await run_in_threadpool(indexer, doc)
    except RAGIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    db.commit()
    db.refresh(doc)
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Supprime le PDF, ses extraits dans ChromaDB et sa ligne dans la table."""
    doc = _get_document(db, document_id)
    await run_in_threadpool(supprimer, doc)
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

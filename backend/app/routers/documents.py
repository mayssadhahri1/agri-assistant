"""F8 : gestion des documents de la base de connaissances (admin et expert)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Document, User
from ..schemas import Culture, DocumentInfos, DocumentOut, DocumentWebIn, Langue, RechercheIn, ResultatOut, Saison
from ..security import get_current_user, require_roles
from ..services.base_documents import (
    DOSSIER_DOCUMENTS, MAX_PDF_OCTETS, RAGIndisponible, indexer, nom_de_fichier_sur, supprimer, synchroniser,
)
from ..services.extraction import ExtractionImpossible, lire_page_web
from ..services.recherche import rechercher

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


async def _indexer_et_repondre(doc: Document, db: Session) -> Document:
    try:
        await run_in_threadpool(indexer, doc)
    except RAGIndisponible as e:
        doc.statut = "erreur"
        db.commit()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    db.commit()
    db.refresh(doc)
    return doc


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def ajouter_document(
    fichier: UploadFile = File(description="Document PDF ou Word (.docx), 20 Mo maximum"),
    titre: str | None = Form(default=None, max_length=255, description="Vide = nom du fichier"),
    culture: Culture | None = Form(default=None, description="Vide = document général (toutes les cultures)"),
    theme: str | None = Form(default=None, max_length=100, description="Ex. : maladies, irrigation, taille"),
    langue: Langue | None = Form(default=None),
    region: str | None = Form(default=None, max_length=100, description="Ex. : Sahel, Cap Bon, Sud"),
    saison: Saison | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(gestionnaire),
):
    """Ajoute un PDF ou un fichier Word et l'indexe tout de suite (l'assistant peut ensuite s'en servir)."""
    nom_envoye = (fichier.filename or "").lower()
    if not nom_envoye.endswith((".pdf", ".docx")):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Seuls les fichiers PDF et Word (.docx) sont acceptés")
    contenu = await fichier.read()
    if len(contenu) > MAX_PDF_OCTETS:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Fichier trop gros (20 Mo maximum)")
    type_doc = "docx" if nom_envoye.endswith(".docx") else "pdf"
    signature = b"PK" if type_doc == "docx" else b"%PDF"   # un .docx est une archive zip
    if not contenu.startswith(signature):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Ce fichier n'est pas un vrai {type_doc.upper()}")
    nom = nom_de_fichier_sur(fichier.filename)
    chemin = DOSSIER_DOCUMENTS / nom
    if chemin.exists() or db.scalar(select(Document).where(Document.fichier == nom)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Un document « {nom} » existe déjà")

    DOSSIER_DOCUMENTS.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    doc = Document(titre=(titre or "").strip() or chemin.stem.replace("_", " "), fichier=nom, type=type_doc,
                   culture=culture, theme=theme, langue=langue, region=region, saison=saison, uploaded_by=user.id)
    db.add(doc)
    db.commit()
    return await _indexer_et_repondre(doc, db)


@router.post("/web", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def ajouter_page_web(data: DocumentWebIn, db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Ajoute une page web (ex. fiche technique en ligne) : son texte est lu puis indexé."""
    if db.scalar(select(Document).where(Document.fichier == data.url)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette page web est déjà dans la base")
    try:
        titre_page, paragraphes = await run_in_threadpool(lire_page_web, data.url)
    except ExtractionImpossible as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
    if not paragraphes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Aucun texte trouvé sur cette page")
    infos = data.model_dump(exclude={"url"})
    infos["titre"] = (infos.get("titre") or titre_page or data.url)[:255]
    if infos.get("culture") == "toutes":
        infos["culture"] = None
    doc = Document(fichier=data.url, type="web", uploaded_by=user.id, **infos)
    db.add(doc)
    db.commit()
    return await _indexer_et_repondre(doc, db)


@router.patch("/{document_id}", response_model=DocumentOut)
async def modifier_document(document_id: int, data: DocumentInfos, db: Session = Depends(get_db),
                            user: User = Depends(gestionnaire)):
    """Change le titre, la culture, la région, la saison... puis réindexe (les filtres en tiennent compte)."""
    doc = _get_document(db, document_id)
    for cle, valeur in data.model_dump(exclude_unset=True).items():
        setattr(doc, cle, None if valeur == "toutes" else valeur)
    db.commit()
    return await _indexer_et_repondre(doc, db)


@router.post("/recherche", response_model=list[ResultatOut], dependencies=[Depends(get_current_user)])
async def rechercher_documents(data: RechercheIn):
    """Recherche **hybride** (sens + mots-clés BM25) avec filtres culture, région, saison, langue.
    Mode « semantique » ou « mots_cles » pour comparer."""
    try:
        resultats = await run_in_threadpool(rechercher, data.question, data.culture, data.region, data.saison,
                                            data.langue, data.nb, data.mode)
    except ImportError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"RAG indisponible : {e}")
    return [ResultatOut(source=r.source, page=r.page, extrait=r.extrait, culture=r.culture, distance=r.distance,
                        score_bm25=r.score_bm25, score=r.score) for r in resultats]


@router.post("/{document_id}/reindexer", response_model=DocumentOut)
async def reindexer_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Refait le découpage (fichier mis à jour, page web modifiée ou erreur)."""
    doc = _get_document(db, document_id)
    if doc.type != "web" and not (DOSSIER_DOCUMENTS / doc.fichier).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Le fichier n'existe plus sur le disque")
    return await _indexer_et_repondre(doc, db)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(gestionnaire)):
    """Supprime le document, ses extraits dans ChromaDB et sa ligne dans la table."""
    doc = _get_document(db, document_id)
    await run_in_threadpool(supprimer, doc)
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

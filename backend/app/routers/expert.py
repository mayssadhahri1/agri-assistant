"""F7 : file de l'expert (rôles expert et admin).

L'expert voit les réponses de l'assistant peu sûres (confiance basse) ou jugées
« pas utiles » par l'agriculteur, puis les valide, les corrige ou les rejette.
"""
from datetime import datetime
from typing import Literal

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Document, ExpertValidation, Message, Parcelle, User
from ..schemas import AvisDetail, DecisionExpert, DossierExpert
from ..security import require_roles
from ..services import base_documents
from .conversations import message_out

router = APIRouter(prefix="/expert", tags=["Expert"])
expert_requis = require_roles("expert", "admin")


def fichier_correction(dossier_id: int) -> str:
    """Nom du document Word créé quand l'expert ajoute une réponse à la base de connaissances."""
    return f"correction_expert_{dossier_id}.docx"


def dossier_out(db: Session, dossier: ExpertValidation) -> DossierExpert:
    reponse = dossier.message
    conv = reponse.conversation
    # La question = le dernier message de l'agriculteur avant cette réponse
    question = db.scalar(
        select(Message)
        .where(Message.conversation_id == conv.id, Message.role == "user", Message.id < reponse.id)
        .order_by(Message.id.desc())
        .limit(1)
    )
    parcelle = db.get(Parcelle, conv.parcelle_id) if conv.parcelle_id else None
    return DossierExpert(
        id=dossier.id,
        statut=dossier.statut,
        motif=dossier.motif,
        created_at=dossier.created_at,
        culture=parcelle.culture if parcelle else None,
        question=message_out(question) if question else None,
        reponse=message_out(reponse),
        avis=[AvisDetail(utile=f.utile, commentaire=f.commentaire, created_at=f.created_at)
              for f in reponse.feedbacks],
        correction=dossier.correction,
        expert_nom=dossier.expert.nom if dossier.expert else None,
        traite_le=dossier.traite_le,
        dans_base=db.scalar(select(Document.id).where(Document.fichier == fichier_correction(dossier.id))) is not None,
    )


def _get_dossier(db: Session, dossier_id: int) -> ExpertValidation:
    dossier = db.get(ExpertValidation, dossier_id)
    if not dossier:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    return dossier


@router.get("/dossiers", response_model=list[DossierExpert])
def lister_dossiers(
    # Une seule liste pour que Swagger affiche aussi « tous » dans le menu
    statut: Literal["en_attente", "valide", "corrige", "rejete", "tous"] = Query(
        default="en_attente", description="« tous » = tous les dossiers"),
    db: Session = Depends(get_db),
    expert: User = Depends(expert_requis),
):
    """File de l'expert : les plus anciens dossiers en premier."""
    query = select(ExpertValidation)
    if statut != "tous":
        query = query.where(ExpertValidation.statut == statut)
    query = query.order_by(ExpertValidation.created_at, ExpertValidation.id)
    return [dossier_out(db, d) for d in db.scalars(query).all()]


@router.get("/dossiers/{dossier_id}", response_model=DossierExpert)
def voir_dossier(dossier_id: int, db: Session = Depends(get_db), expert: User = Depends(expert_requis)):
    return dossier_out(db, _get_dossier(db, dossier_id))


@router.patch("/dossiers/{dossier_id}", response_model=DossierExpert)
def decider(
    dossier_id: int,
    data: DecisionExpert,
    db: Session = Depends(get_db),
    expert: User = Depends(expert_requis),
):
    """valide = la réponse est bonne ; corrige = l'expert donne la bonne réponse ;
    rejete = la réponse est fausse (commentaire conseillé)."""
    dossier = _get_dossier(db, dossier_id)
    if dossier.statut != "en_attente":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Dossier déjà traité ({dossier.statut})")
    dossier.statut = data.decision
    dossier.correction = data.correction
    dossier.expert_id = expert.id
    dossier.traite_le = datetime.now()
    db.commit()
    db.refresh(dossier)
    return dossier_out(db, dossier)


@router.post("/dossiers/{dossier_id}/base", response_model=DossierExpert)
async def ajouter_a_la_base(dossier_id: int, db: Session = Depends(get_db), expert: User = Depends(expert_requis)):
    """F7 : « les corrections des experts servent à améliorer la base de connaissances ».
    La question et la bonne réponse (corrigée ou validée) deviennent un document du RAG :
    l'assistant pourra s'en servir pour les prochaines questions semblables."""
    dossier = _get_dossier(db, dossier_id)
    if dossier.statut not in ("valide", "corrige"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Seule une réponse validée ou corrigée peut entrer dans la base")
    infos = dossier_out(db, dossier)
    if infos.dans_base:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette réponse est déjà dans la base de connaissances")
    bonne_reponse = dossier.correction if dossier.statut == "corrige" else dossier.message.contenu
    langue = dossier.message.langue or "fr"

    # Document Word court : question, diagnostic, réponse de l'expert
    import docx
    fichier = fichier_correction(dossier.id)
    document = docx.Document()
    document.add_heading(f"Réponse vérifiée par un expert (dossier {dossier.id})", level=1)
    if infos.culture:
        document.add_paragraph(f"Culture : {infos.culture}")
    if infos.question:
        document.add_paragraph(f"Question de l'agriculteur : {infos.question.contenu}")
    if dossier.message.diagnostic:
        document.add_paragraph(f"Diagnostic : {dossier.message.diagnostic}")
    for ligne in (bonne_reponse or "").splitlines():
        if ligne.strip():
            document.add_paragraph(ligne.strip())
    dossier_docs = base_documents.DOSSIER_DOCUMENTS   # lu ici : les tests le remplacent par un dossier temporaire
    dossier_docs.mkdir(parents=True, exist_ok=True)
    document.save(dossier_docs / fichier)

    titre = f"Correction d'expert : {dossier.message.diagnostic}" if dossier.message.diagnostic \
        else f"Correction d'expert n° {dossier.id}"
    doc = Document(titre=titre[:255], fichier=fichier, type="docx", culture=infos.culture,
                   theme="correction d'expert", langue=langue, uploaded_by=expert.id)
    db.add(doc)
    db.commit()
    try:
        await run_in_threadpool(base_documents.indexer, doc)
    except base_documents.RAGIndisponible as e:
        db.delete(doc)
        db.commit()
        (dossier_docs / fichier).unlink(missing_ok=True)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    db.commit()
    return dossier_out(db, dossier)


@router.get("/export-finetuning", summary="Exporter les réponses vérifiées par les experts (JSONL pour le fine-tuning LoRA)")
def exporter_pour_finetuning(db: Session = Depends(get_db), expert: User = Depends(expert_requis)):
    """F7 : « les corrections des experts servent au fine-tuning ».
    Une ligne JSON par réponse validée ou corrigée : question, photos, bonne réponse, culture, langue.
    Ce fichier est lu par le notebook evaluation/notebooks/finetuning_lora_vlm.ipynb."""
    dossiers = db.scalars(select(ExpertValidation).where(ExpertValidation.statut.in_(("valide", "corrige")))
                          .order_by(ExpertValidation.id)).all()
    lignes = []
    for d in dossiers:
        infos = dossier_out(db, d)
        if not infos.question:
            continue
        bonne = d.correction if d.statut == "corrige" else d.message.contenu
        lignes.append(json.dumps({
            "id": d.id,
            "statut": d.statut,
            "culture": infos.culture,
            "langue": d.message.langue or "fr",
            "question": infos.question.contenu,
            "photos": [p.url for p in infos.question.photos],     # /uploads/photos/...
            "diagnostic": d.message.diagnostic,
            "reponse": bonne,
        }, ensure_ascii=False))
    return Response("\n".join(lignes) + ("\n" if lignes else ""), media_type="application/x-ndjson",
                    headers={"Content-Disposition": 'attachment; filename="corrections_experts.jsonl"'})

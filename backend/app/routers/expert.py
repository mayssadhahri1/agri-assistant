"""F7 : file de l'expert (rôles expert et admin).

L'expert voit les réponses de l'assistant peu sûres (confiance basse) ou jugées
« pas utiles » par l'agriculteur, puis les valide, les corrige ou les rejette.
"""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Conversation, ExpertValidation, Message, Parcelle, User
from ..schemas import AvisDetail, DecisionExpert, DossierExpert
from ..security import require_roles
from .conversations import message_out

router = APIRouter(prefix="/expert", tags=["Expert"])
expert_requis = require_roles("expert", "admin")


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

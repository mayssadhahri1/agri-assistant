"""F8 : supervision par l'administrateur — parcelles, conversations, journal de l'agent, réglages de l'assistant.

Toutes ces routes demandent le rôle « admin ». Pour lire ou supprimer une conversation,
l'admin utilise GET / DELETE /conversations/{id} (déjà autorisés pour lui).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AgentTrace, Conversation, ExpertValidation, Message, Parcelle, Photo, Traitement, User
from ..schemas import (
    ConversationAdminOut, ParametresIn, ParametresOut, ParcelleAdminOut, ProprietaireOut, TraceOut,
)
from ..security import require_roles
from ..services import parametres
from ..services.vlm import etat_ollama

router = APIRouter(prefix="/admin", tags=["Supervision (admin)"])
admin_requis = require_roles("admin")


def _court(texte: str | None, n: int = 160) -> str | None:
    """Début d'un texte, sur une seule ligne."""
    if not texte:
        return texte
    texte = " ".join(texte.split())
    return texte if len(texte) <= n else texte[: n - 1] + "…"


# ---------- Parcelles ----------
@router.get("/parcelles", response_model=list[ParcelleAdminOut])
def lister_parcelles(
    culture: str | None = Query(default=None, description="olivier, tomate, ble, agrumes, palmier_dattier, autre"),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_requis),
):
    """Toutes les parcelles, avec leur propriétaire et leur activité (questions, traitements)."""
    query = select(Parcelle, User).join(User, User.id == Parcelle.user_id) \
        .order_by(Parcelle.created_at.desc(), Parcelle.id.desc())
    if culture:
        query = query.where(Parcelle.culture == culture)
    lignes = db.execute(query).all()
    convs = dict(db.execute(select(Conversation.parcelle_id, func.count()).group_by(Conversation.parcelle_id)).all())
    questions = {pid: (n, d) for pid, n, d in db.execute(
        select(Conversation.parcelle_id, func.count(Message.id), func.max(Message.created_at))
        .join(Message, Message.conversation_id == Conversation.id)
        .where(Message.role == "user").group_by(Conversation.parcelle_id)).all()}
    traitements = dict(db.execute(select(Traitement.parcelle_id, func.count()).group_by(Traitement.parcelle_id)).all())
    return [ParcelleAdminOut(
        id=p.id, nom=p.nom, culture=p.culture,
        surface_ha=float(p.surface_ha) if p.surface_ha is not None else None,
        gps=p.latitude is not None and p.longitude is not None,
        date_plantation=p.date_plantation, created_at=p.created_at,
        proprietaire=ProprietaireOut(id=u.id, nom=u.nom),
        nb_conversations=convs.get(p.id, 0),
        nb_questions=questions.get(p.id, (0, None))[0],
        derniere_question=questions.get(p.id, (0, None))[1],
        nb_traitements=traitements.get(p.id, 0),
    ) for p, u in lignes]


@router.delete("/parcelles/{parcelle_id}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer_parcelle(parcelle_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """Supprime une parcelle et son journal de traitements ; ses conversations sont gardées (sans parcelle)."""
    parcelle = db.get(Parcelle, parcelle_id)
    if parcelle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Parcelle introuvable")
    db.delete(parcelle)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Conversations ----------
@router.get("/conversations", response_model=list[ConversationAdminOut])
def lister_conversations(
    q: str | None = Query(default=None, max_length=100, description="Mot cherché dans les questions ou le nom"),
    culture: str | None = Query(default=None),
    langue: str | None = Query(default=None, pattern="^(fr|ar)$"),
    limite: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_requis),
):
    """Les conversations des agriculteurs, les plus récentes d'abord."""
    query = select(Conversation, User, Parcelle) \
        .join(User, User.id == Conversation.user_id) \
        .outerjoin(Parcelle, Parcelle.id == Conversation.parcelle_id)
    if culture:
        query = query.where(Parcelle.culture == culture)
    if q:
        motif = f"%{q.strip()}%"
        query = query.where(or_(User.nom.ilike(motif), Conversation.titre.ilike(motif), Conversation.id.in_(
            select(Message.conversation_id).where(Message.role == "user", Message.contenu.ilike(motif)))))
    if langue:
        query = query.where(Conversation.id.in_(
            select(Message.conversation_id).where(Message.role == "user", Message.langue == langue)))
    # Les plus récentes : date de la dernière question (ou de création)
    derniere = select(Message.conversation_id, func.max(Message.id).label("dernier")) \
        .where(Message.role == "user").group_by(Message.conversation_id).subquery()
    query = query.outerjoin(derniere, derniere.c.conversation_id == Conversation.id) \
        .order_by(func.coalesce(derniere.c.dernier, 0).desc(), Conversation.id.desc()).limit(limite)
    lignes = db.execute(query).all()
    ids = [c.id for c, _, _ in lignes]
    if not ids:
        return []
    nb = dict(db.execute(select(Message.conversation_id, func.count()).where(
        Message.conversation_id.in_(ids), Message.role == "user").group_by(Message.conversation_id)).all())
    avec_photos = set(db.scalars(select(Message.conversation_id).join(Photo).where(Message.conversation_id.in_(ids))).all())
    a_verifier = set(db.scalars(select(Message.conversation_id).join(ExpertValidation).where(
        Message.conversation_id.in_(ids), ExpertValidation.statut == "en_attente")).all())
    sortie = []
    for conv, user, parcelle in lignes:
        question = db.scalar(select(Message).where(Message.conversation_id == conv.id, Message.role == "user")
                             .order_by(Message.id.desc()).limit(1))
        reponse = db.scalar(select(Message).where(Message.conversation_id == conv.id, Message.role == "assistant")
                            .order_by(Message.id.desc()).limit(1))
        sortie.append(ConversationAdminOut(
            id=conv.id, titre=conv.titre, created_at=conv.created_at,
            agriculteur=ProprietaireOut(id=user.id, nom=user.nom),
            parcelle=parcelle.nom if parcelle else None, culture=parcelle.culture if parcelle else None,
            nb_questions=nb.get(conv.id, 0),
            derniere_question=_court(question.contenu) if question else None,
            derniere_date=question.created_at if question else None,
            dernier_diagnostic=reponse.diagnostic if reponse else None,
            langue=question.langue if question else None,
            avec_photos=conv.id in avec_photos, a_verifier=conv.id in a_verifier,
        ))
    return sortie


# ---------- Journal de l'agent ----------
@router.get("/journal", response_model=list[TraceOut])
def journal_agent(
    echecs: bool = Query(default=False, description="true = seulement les appels en échec"),
    outil: str | None = Query(default=None, pattern="^(historique|meteo|maladie|rag|vlm)$"),
    limite: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_requis),
):
    """F8 « suivi des performances » : chaque outil lancé par l'agent, avec sa durée et son résultat."""
    query = select(AgentTrace, Message).join(Message, Message.id == AgentTrace.message_id) \
        .order_by(AgentTrace.id.desc()).limit(limite)
    if echecs:
        query = query.where(AgentTrace.succes.is_(False))
    if outil:
        query = query.where(AgentTrace.outil == outil)
    lignes = db.execute(query).all()
    sortie = []
    for trace, reponse in lignes:
        question = db.scalar(select(Message.contenu).where(
            Message.conversation_id == reponse.conversation_id, Message.role == "user", Message.id < reponse.id)
            .order_by(Message.id.desc()).limit(1))
        sortie.append(TraceOut(
            id=trace.id, outil=trace.outil, succes=trace.succes, entree=_court(trace.entree, 300),
            sortie=_court(trace.sortie, 300), duree_ms=trace.duree_ms, created_at=trace.created_at,
            message_id=reponse.id, conversation_id=reponse.conversation_id, question=_court(question, 120),
        ))
    return sortie


# ---------- Réglages de l'assistant ----------
async def _parametres_out(db: Session) -> ParametresOut:
    etat = await run_in_threadpool(etat_ollama)
    derniere = parametres.derniere_modification(db)
    auteur = db.get(User, derniere.modifie_par) if derniere and derniere.modifie_par else None
    return ParametresOut(
        vlm_modele=settings.vlm_modele, modeles_installes=etat.get("modeles", []), ollama=etat.get("ollama", False),
        seuil_confiance=settings.seuil_confiance, rag_actif=settings.rag_actif,
        rag_nb_passages=settings.rag_nb_passages, vlm_max_mots=settings.vlm_max_mots,
        modifie_le=derniere.modifie_le if derniere else None, modifie_par=auteur.nom if auteur else None,
    )


@router.get("/parametres", response_model=ParametresOut)
async def lire_parametres(db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """Modèle VLM utilisé, modèles installés dans Ollama, seuil de confiance, réglages du RAG."""
    return await _parametres_out(db)


@router.patch("/parametres", response_model=ParametresOut)
async def modifier_parametres(data: ParametresIn, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """Change les réglages tout de suite (et les garde après un redémarrage)."""
    valeurs = data.model_dump(exclude_unset=True, exclude_none=True)
    if "vlm_modele" in valeurs:
        etat = await run_in_threadpool(etat_ollama)
        installes = etat.get("modeles", [])
        if etat.get("ollama") and valeurs["vlm_modele"] not in installes:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"Modèle « {valeurs['vlm_modele']} » absent d'Ollama : lancez ollama pull {valeurs['vlm_modele']}")
    parametres.enregistrer(db, valeurs, admin.id)
    return await _parametres_out(db)

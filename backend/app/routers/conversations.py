import time

from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AgentTrace, Conversation, ExpertValidation, Feedback, Message, MessageSource, Parcelle, Photo, User
from ..schemas import (
    AvisIn,
    AvisOut,
    ConversationDetail,
    ConversationIn,
    ConversationOut,
    MessageOut,
    PhotoOut,
    ProblemePhoto,
    OutilOut,
    QuestionOut,
    SourceOut,
    VerificationOut,
)
from ..security import get_current_user
from ..services.agent import Trace, lignes_agent, preparer
from ..services.expert import confiance_trop_basse, envoyer_a_expert
from ..services.langue import detecter_langue
from ..services.photos import (
    MAX_PHOTOS,
    PhotoInvalide,
    enregistrer_photo,
    ouvrir_image,
    supprimer_fichier,
    verifier_qualite,
)
from ..services.vlm import VLMIndisponible, repondre
from .parcelles import get_parcelle_autorisee

router = APIRouter(prefix="/conversations", tags=["Conversations"])


# ---------- conversions modèle -> réponse ----------
def photo_out(photo: Photo) -> PhotoOut:
    return PhotoOut(id=photo.id, url=f"/uploads/{photo.chemin}", qualite_ok=photo.qualite_ok)


def verification_out(dossier: ExpertValidation | None) -> VerificationOut | None:
    if dossier is None:
        return None
    return VerificationOut(
        statut=dossier.statut,
        motif=dossier.motif,
        correction=dossier.correction,
        expert_nom=dossier.expert.nom if dossier.expert else None,
        traite_le=dossier.traite_le,
    )


def message_out(message: Message) -> MessageOut:
    # Avis de l'agriculteur propriétaire de la conversation (un seul par réponse)
    avis = next((f for f in message.feedbacks if f.user_id == message.conversation.user_id), None) \
        if message.role == "assistant" else None
    return MessageOut(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        contenu=message.contenu,
        langue=message.langue,
        diagnostic=message.diagnostic,
        confiance=message.confiance,
        created_at=message.created_at,
        photos=[photo_out(p) for p in message.photos],
        avis_utile=avis.utile if avis else None,
        verification=verification_out(message.validation),
        sources=[SourceOut(source=x.source, page=x.page, extrait=x.extrait) for x in message.sources],
        outils=[OutilOut(outil=t.outil, succes=t.succes, resultat=t.sortie, duree_ms=t.duree_ms)
                for t in message.traces],
    )


def conversation_out(conv: Conversation) -> ConversationOut:
    return ConversationOut(
        id=conv.id,
        parcelle_id=conv.parcelle_id,
        titre=conv.titre,
        created_at=conv.created_at,
        nb_messages=len(conv.messages),
    )


def conversation_detail(conv: Conversation) -> ConversationDetail:
    return ConversationDetail(
        **conversation_out(conv).model_dump(),
        messages=[message_out(m) for m in conv.messages],
    )


def get_conversation_autorisee(conversation_id: int, user: User, db: Session) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if not conv or (conv.user_id != user.id and user.role != "admin"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    return conv


# ---------- routes ----------
@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def creer_conversation(data: ConversationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.parcelle_id is not None:
        get_parcelle_autorisee(data.parcelle_id, user, db)  # 404 si ce n'est pas sa parcelle
    conv = Conversation(user_id=user.id, parcelle_id=data.parcelle_id, titre=data.titre)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conversation_out(conv)


@router.get("", response_model=list[ConversationOut])
def lister_conversations(
    parcelle_id: int | None = Query(default=None, description="Filtrer par parcelle"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Conversation).where(Conversation.user_id == user.id)
    if parcelle_id is not None:
        query = query.where(Conversation.parcelle_id == parcelle_id)
    query = query.order_by(Conversation.created_at.desc(), Conversation.id.desc())
    return [conversation_out(c) for c in db.scalars(query).all()]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def lire_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return conversation_detail(get_conversation_autorisee(conversation_id, user, db))


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer_conversation(
    conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    conv = get_conversation_autorisee(conversation_id, user, db)
    chemins = [p.chemin for m in conv.messages for p in m.photos]
    db.delete(conv)
    db.commit()
    for chemin in chemins:  # supprime aussi les fichiers photo du disque
        supprimer_fichier(chemin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    response_model=QuestionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Poser une question (texte + jusqu'à 3 photos)",
)
async def poser_question(
    conversation_id: int,
    question: str = Form(min_length=1, max_length=2000, description="Question de l'agriculteur (fr ou ar)"),
    photos: list[UploadFile] = File(default=[], description="0 à 3 photos (JPEG, PNG, WEBP)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = get_conversation_autorisee(conversation_id, user, db)

    photos = [p for p in photos if p.filename]  # Swagger envoie parfois un champ fichier vide
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{MAX_PHOTOS} photos maximum par question")

    # 1) Vérifier toutes les photos AVANT d'enregistrer quoi que ce soit
    images = []
    for upload in photos:
        try:
            image = ouvrir_image(await upload.read())
        except PhotoInvalide as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{upload.filename} : {e}")
        images.append((upload.filename, image, verifier_qualite(image)))

    # 2) Enregistrer le message puis les photos
    message = Message(
        conversation_id=conv.id,
        role="user",
        contenu=question.strip(),
        langue=detecter_langue(question),
    )
    db.add(message)
    db.flush()  # pour obtenir message.id

    a_reprendre = []
    chemins = []
    try:
        for filename, image, qualite in images:
            chemin = enregistrer_photo(image)
            chemins.append(chemin)
            db.add(Photo(message_id=message.id, chemin=chemin, qualite_ok=qualite.ok))
            if not qualite.ok:
                a_reprendre.append(ProblemePhoto(fichier=filename, probleme=qualite.probleme))

        if not conv.titre:  # titre automatique = début de la première question
            conv.titre = question.strip()[:80]
        db.commit()
    except Exception:
        db.rollback()
        for chemin in chemins:
            supprimer_fichier(chemin)
        raise

    db.refresh(message)

    # 3) Réponse de l'assistant (VLM via Ollama). Si Ollama ne répond pas,
    #    la question reste enregistrée et on renvoie un message clair.
    parcelle = db.get(Parcelle, conv.parcelle_id) if conv.parcelle_id else None
    # F3 : l'agent lance ses outils (historique, météo, maladies, documents) avant le VLM
    prep = await run_in_threadpool(preparer, db, question.strip(), parcelle, message.id)
    passages = prep.passages
    debut_vlm = time.perf_counter()
    try:
        resultat = await run_in_threadpool(
            repondre,
            question.strip(),
            message.langue or "fr",
            [image for _, image, _ in images],
            parcelle,
            [p.fichier for p in a_reprendre],
            passages,
            prep.infos_pour_modele(),
        )
    except VLMIndisponible as e:
        return QuestionOut(message=message_out(message), photos_a_reprendre=a_reprendre,
                           assistant_erreur=str(e))

    prep.traces.append(Trace("vlm", f"{len(images)} photo(s)", resultat.diagnostic or "réponse sans diagnostic",
                             resultat.temps_ms or int((time.perf_counter() - debut_vlm) * 1000)))
    contenu = resultat.contenu
    infos = lignes_agent(prep, message.langue or "fr")
    if infos:  # météo et risques, ajoutés avant la liste des documents
        contenu = contenu.replace("\n\nDocuments consultés", f"\n\n{infos}\n\nDocuments consultés", 1) \
            if "\n\nDocuments consultés" in contenu else f"{contenu}\n\n{infos}"
    reponse = Message(
        conversation_id=conv.id,
        role="assistant",
        contenu=contenu,
        langue=message.langue,
        diagnostic=resultat.diagnostic,
        confiance=resultat.confiance,
        temps_reponse_ms=resultat.temps_ms,
    )
    db.add(reponse)
    db.flush()  # pour obtenir reponse.id
    for ordre, t in enumerate(prep.traces, start=1):  # F3 : ce que l'agent a fait
        db.add(AgentTrace(message_id=reponse.id, ordre=ordre, outil=t.outil, entree=t.entree[:2000],
                          sortie=t.sortie[:2000], duree_ms=t.duree_ms, succes=t.succes))
    for p in passages:  # F2 : garder la trace des documents consultés
        db.add(MessageSource(message_id=reponse.id, source=p.source, page=p.page, extrait=p.extrait[:2000]))
    # F7 : réponse peu sûre -> elle part directement dans la file de l'expert
    if confiance_trop_basse(resultat.confiance):
        envoyer_a_expert(db, reponse, "confiance_basse")
    db.commit()
    db.refresh(reponse)
    return QuestionOut(message=message_out(message), photos_a_reprendre=a_reprendre,
                       reponse=message_out(reponse))


# ---------- F7 : avis de l'agriculteur ----------
@router.post(
    "/{conversation_id}/messages/{message_id}/avis",
    response_model=AvisOut,
    summary="Donner son avis sur une réponse de l'assistant (utile / pas utile)",
)
def donner_avis(
    conversation_id: int,
    message_id: int,
    data: AvisIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Un seul avis par réponse : un nouvel envoi remplace l'ancien.
    Si la réponse n'a pas aidé (utile = false), elle est envoyée à un expert."""
    conv = db.get(Conversation, conversation_id)
    if not conv or conv.user_id != user.id:  # seul l'agriculteur de la conversation donne son avis
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    message = db.get(Message, message_id)
    if not message or message.conversation_id != conv.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message introuvable")
    if message.role != "assistant":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "On ne peut donner un avis que sur une réponse de l'assistant")

    avis = db.scalar(select(Feedback).where(Feedback.message_id == message.id, Feedback.user_id == user.id))
    if avis is None:
        avis = Feedback(message_id=message.id, user_id=user.id, utile=data.utile, commentaire=data.commentaire)
        db.add(avis)
    else:
        avis.utile, avis.commentaire = data.utile, data.commentaire

    if not data.utile:
        envoyer_a_expert(db, message, "avis_negatif")
    db.commit()
    db.refresh(avis)
    db.refresh(message)
    dossier = message.validation
    return AvisOut(
        message_id=message.id,
        utile=avis.utile,
        commentaire=avis.commentaire,
        created_at=avis.created_at,
        envoye_a_expert=dossier is not None and dossier.statut == "en_attente",
    )

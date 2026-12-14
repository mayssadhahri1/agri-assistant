from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
import asyncio
import json

from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal, get_db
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
from ..services.agent import diagnostic_du_modele, executer_agent, lignes_agent
from ..services.expert import confiance_trop_basse, envoyer_a_expert
from ..services.limites import limiteur
from ..services.langue import arabizi_vers_arabe, detecter_langue, est_arabizi
from ..services.photos import (
    MAX_PHOTOS,
    UPLOAD_DIR,
    PhotoInvalide,
    enregistrer_photo,
    ouvrir_image,
    supprimer_fichier,
    verifier_qualite,
)
from ..services.voix import (
    EXTENSIONS_AUDIO, MAX_AUDIO_OCTETS, AudioInvalide, VoixIndisponible, synthetiser, texte_a_lire, transcrire,
)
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
    # F4 : lectures vocales gardées sur le disque
    chemins += [f"audio/reponse_{m.id}.mp3" for m in conv.messages if m.role == "assistant"]
    db.delete(conv)
    db.commit()
    for chemin in chemins:  # supprime aussi les fichiers photo et audio du disque
        supprimer_fichier(chemin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def limiter_questions(user: User) -> None:
    """Étape 15 : l'assistant coûte cher (CPU) : quelques questions par minute et par compte."""
    limiteur.verifier(f"questions:{user.id}", settings.limite_questions_minute, 60,
                      "Trop de questions en une minute : attendez un peu avant de reposer une question")


async def traiter_question(conv: Conversation, question: str, photos: list[UploadFile], db: Session,
                           rappel=None) -> QuestionOut:
    """Enregistre la question (+ photos), fait répondre l'agent, enregistre la réponse.
    Utilisé pour les questions écrites, vocales (F4) et en direct (étape 15)."""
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
    tunisien_latin = est_arabizi(question)   # F4 : « 3lech wra9 zitouna sfaret ? »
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
    # F3 : l'agent (graphe LangGraph) choisit ses outils puis appelle le VLM
    question_vlm = question.strip()
    if tunisien_latin:  # F4 : aide le modèle avec une translittération en lettres arabes
        question_vlm += (f"\n(Question en dialecte tunisien écrit en lettres latines ; "
                         f"en lettres arabes, approximativement : {arabizi_vers_arabe(question_vlm)})")
    prep, resultat, erreur = await run_in_threadpool(
        executer_agent, db, question.strip(), question_vlm, message.langue or "fr", parcelle, message.id,
        [image for _, image, _ in images], [p.fichier for p in a_reprendre], rappel,
    )
    passages = prep.passages
    if erreur:  # Ollama arrêté, modèle absent... : la question reste enregistrée
        return QuestionOut(message=message_out(message), photos_a_reprendre=a_reprendre,
                           assistant_erreur=erreur, tunisien_latin=tunisien_latin)

    contenu, diagnostic = resultat.contenu, resultat.diagnostic
    sur = diagnostic_du_modele(prep, message.langue or "fr")
    if sur:   # le modèle de maladies est très sûr : son diagnostic passe en premier
        diagnostic, phrase = sur
        contenu = f"{phrase}\n\n{contenu}"
    infos = lignes_agent(prep, message.langue or "fr")
    if infos:  # météo et risques, ajoutés avant la liste des documents
        contenu = contenu.replace("\n\nDocuments consultés", f"\n\n{infos}\n\nDocuments consultés", 1) \
            if "\n\nDocuments consultés" in contenu else f"{contenu}\n\n{infos}"
    reponse = Message(
        conversation_id=conv.id,
        role="assistant",
        contenu=contenu,
        langue=message.langue,
        diagnostic=diagnostic,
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
                       reponse=message_out(reponse), tunisien_latin=tunisien_latin)




@router.post(
    "/{conversation_id}/messages",
    response_model=QuestionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Poser une question (texte + jusqu'à 3 photos)",
)
async def poser_question(
    conversation_id: int,
    question: str = Form(min_length=1, max_length=2000,
                         description="Question en français, en arabe ou en tunisien (lettres latines acceptées)"),
    photos: list[UploadFile] = File(default=[], description="0 à 3 photos (JPEG, PNG, WEBP)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = get_conversation_autorisee(conversation_id, user, db)
    limiter_questions(user)
    return await traiter_question(conv, question, photos, db)


class FichierLu:
    """Photo déjà lue en mémoire (la réponse en direct continue après la fin de la requête)."""

    def __init__(self, filename: str, contenu: bytes):
        self.filename, self._contenu = filename, contenu

    async def read(self) -> bytes:
        return self._contenu


@router.post(
    "/{conversation_id}/messages/flux",
    summary="Poser une question et suivre la réponse en direct (Server-Sent Events)",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}},
                     "description": "Événements : debut, outil, outil_debut, generation, fin (ou erreur)"}},
)
async def poser_question_flux(
    conversation_id: int,
    question: str = Form(min_length=1, max_length=2000),
    photos: list[UploadFile] = File(default=[], description="0 à 3 photos (JPEG, PNG, WEBP)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Étape 15 : même chose que POST /messages, mais l'application voit chaque étape de l'agent
    (« météo OK », « documents trouvés », « génération : 120 jetons »…) au lieu d'attendre en silence.
    Le dernier événement « fin » contient la réponse complète (même format que POST /messages)."""
    conv_id = get_conversation_autorisee(conversation_id, user, db).id
    limiter_questions(user)
    photos_lues = [FichierLu(p.filename, await p.read()) for p in photos if p.filename]
    file = asyncio.Queue()
    boucle = asyncio.get_running_loop()

    def rappel(evenement: dict):  # appelé depuis le thread de l'agent
        boucle.call_soon_threadsafe(file.put_nowait, evenement)

    async def travail():
        with SessionLocal() as session:   # session à part : la réponse continue après la requête
            try:
                conv = session.get(Conversation, conv_id)
                sortie = await traiter_question(conv, question, photos_lues, session, rappel)
                await file.put({"type": "fin", "resultat": sortie.model_dump(mode="json")})
            except HTTPException as e:
                await file.put({"type": "erreur", "code": e.status_code, "detail": e.detail})
            except Exception as e:
                await file.put({"type": "erreur", "code": 500, "detail": f"{type(e).__name__}"})

    async def evenements():
        tache = asyncio.create_task(travail())
        yield f"data: {json.dumps({'type': 'debut'})}\n\n"
        while True:
            evenement = await file.get()
            yield f"data: {json.dumps(evenement, ensure_ascii=False)}\n\n"
            if evenement["type"] in ("fin", "erreur"):
                break
        await tache

    return StreamingResponse(evenements(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------- F4 : la voix ----------
@router.post(
    "/{conversation_id}/messages/vocal",
    response_model=QuestionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Poser une question à voix haute (enregistrement audio + jusqu'à 3 photos)",
)
async def poser_question_vocale(
    conversation_id: int,
    audio: UploadFile = File(description="Enregistrement de la question (mp3, wav, m4a, ogg, webm…), 10 Mo max"),
    photos: list[UploadFile] = File(default=[], description="0 à 3 photos (JPEG, PNG, WEBP)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Whisper transforme l'enregistrement en texte (français, arabe ou tunisien),
    puis la question suit le même chemin qu'une question écrite."""
    conv = get_conversation_autorisee(conversation_id, user, db)
    limiter_questions(user)
    extension = "." + (audio.filename or "").rsplit(".", 1)[-1].lower() if "." in (audio.filename or "") else ""
    if extension not in EXTENSIONS_AUDIO:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Format audio non accepté : " + ", ".join(sorted(EXTENSIONS_AUDIO)))
    octets = await audio.read()
    if len(octets) > MAX_AUDIO_OCTETS:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Enregistrement trop long (10 Mo maximum)")
    try:
        trans = await run_in_threadpool(transcrire, octets)
    except AudioInvalide as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
    except VoixIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    resultat = await traiter_question(conv, trans.texte[:2000], photos, db)
    resultat.transcription, resultat.langue_audio = trans.texte, trans.langue
    return resultat


@router.get(
    "/{conversation_id}/messages/{message_id}/audio",
    response_class=FileResponse,
    summary="Écouter une réponse de l'assistant (mp3)",
    responses={200: {"content": {"audio/mpeg": {}}, "description": "Fichier mp3"}},
)
async def ecouter_reponse(
    conversation_id: int,
    message_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lecture vocale de la réponse (voix française ou tunisienne). Le mp3 est gardé pour les écoutes suivantes."""
    conv = get_conversation_autorisee(conversation_id, user, db)
    message = db.get(Message, message_id)
    if not message or message.conversation_id != conv.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message introuvable")
    if message.role != "assistant":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Seules les réponses de l'assistant peuvent être lues")
    fichier = UPLOAD_DIR / "audio" / f"reponse_{message.id}.mp3"
    if not fichier.exists():
        try:
            mp3 = await run_in_threadpool(synthetiser, texte_a_lire(message.contenu), message.langue or "fr")
        except VoixIndisponible as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_bytes(mp3)
    return FileResponse(fichier, media_type="audio/mpeg", filename=f"reponse_{message.id}.mp3")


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

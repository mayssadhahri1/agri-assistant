"""Routes réservées à l'administrateur : validation des comptes."""
from datetime import datetime

from fastapi import APIRouter, Depends, Response, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AgentTrace, Conversation, Document, ExpertValidation, Feedback, Message, Parcelle, Photo, User
from ..schemas import (
    CompteAdminOut, CompteCreeParAdmin, CompteModifie, MessageInfo, NouveauMotDePasse,
    MaladieFrequente, StatsAdmin, StatsAssistant, StatsComptes, StatsExpert, StatsOutil, StatsParcelles, StatsPhotos, StatsQuestions, StatsSatisfaction, StatutCompte, UserOut,
)
from ..security import hash_password, require_roles
from ..services.photos import supprimer_fichier

# Toutes les routes de ce fichier exigent un token d'un compte "admin"
router = APIRouter(prefix="/admin", tags=["Administration"])
admin_requis = require_roles("admin")


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable")
    return user


def appliquer_decision(db: Session, admin: User, user: User, nouveau_statut: str) -> User:
    """Valide ou refuse un compte (dashboard ou Swagger)."""
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas modifier votre propre compte")
    if user.role == "admin":
        raise HTTPException(status_code=400, detail="Impossible de modifier un autre administrateur")
    user.statut = nouveau_statut
    user.valide_par = admin.id
    user.valide_le = datetime.now()
    db.commit()
    db.refresh(user)
    return user


def _decider(db: Session, admin: User, user_id: int, nouveau_statut: str) -> User:
    return appliquer_decision(db, admin, _get_user(db, user_id), nouveau_statut)


@router.get("/users", response_model=list[CompteAdminOut])
def lister_comptes(
    statut: StatutCompte | None = Query(default=None, description="Filtrer : en_attente, valide ou refuse"),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_requis),
):
    """Liste des comptes (les plus récents d'abord), avec leur activité. `statut=en_attente` = les demandes."""
    query = select(User).order_by(User.created_at.desc(), User.id.desc())
    if statut:
        query = query.where(User.statut == statut)
    users = db.scalars(query).all()
    # Activité de chaque compte en 2 requêtes (et pas une par compte)
    parcelles = dict(db.execute(select(Parcelle.user_id, func.count()).group_by(Parcelle.user_id)).all())
    questions = {uid: (n, derniere) for uid, n, derniere in db.execute(
        select(Conversation.user_id, func.count(Message.id), func.max(Message.created_at))
        .join(Message, Message.conversation_id == Conversation.id)
        .where(Message.role == "user").group_by(Conversation.user_id)).all()}
    return [CompteAdminOut.model_validate(u).model_copy(update={
        "nb_parcelles": parcelles.get(u.id, 0),
        "nb_questions": questions.get(u.id, (0, None))[0],
        "derniere_activite": questions.get(u.id, (0, None))[1],
    }) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def creer_compte(data: CompteCreeParAdmin, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """F6 : l'admin crée un compte déjà validé (le plus souvent un **expert**)."""
    conditions = [User.email == data.email] if data.email else []
    if data.telephone:
        conditions.append(User.telephone == data.telephone)
    if db.scalar(select(User).where(or_(*conditions))):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email ou téléphone déjà utilisé")
    user = User(nom=data.nom, email=data.email, telephone=data.telephone, password_hash=hash_password(data.password),
                role=data.role, langue=data.langue, statut="valide", valide_par=admin.id, valide_le=datetime.now())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email ou téléphone déjà utilisé")
    db.refresh(user)
    return user


@router.get("/users/{user_id}", response_model=UserOut)
def voir_compte(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    return _get_user(db, user_id)


@router.patch("/users/{user_id}/valider", response_model=UserOut)
def valider_compte(user_id: int, db: Session = Depends(get_db),
                   admin: User = Depends(admin_requis)):
    """Autorise le compte : la personne peut maintenant se connecter (elle reçoit un email)."""
    return _decider(db, admin, user_id, "valide")


def _changer_actif(db: Session, admin: User, user_id: int, actif: bool) -> User:
    user = _get_user(db, user_id)
    if user.id == admin.id or user.role == "admin":
        raise HTTPException(status_code=400, detail="Impossible de désactiver un administrateur")
    user.actif = actif
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}/desactiver", response_model=UserOut)
def desactiver_compte(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """F8 : bloque temporairement un compte (ses données sont gardées)."""
    return _changer_actif(db, admin, user_id, False)


@router.patch("/users/{user_id}/reactiver", response_model=UserOut)
def reactiver_compte(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """F8 : débloque un compte désactivé."""
    return _changer_actif(db, admin, user_id, True)


@router.patch("/users/{user_id}/refuser", response_model=UserOut)
def refuser_compte(user_id: int, db: Session = Depends(get_db),
                   admin: User = Depends(admin_requis)):
    """Refuse le compte : la connexion est bloquée (un token déjà donné ne marche plus)."""
    return _decider(db, admin, user_id, "refuse")


@router.patch("/users/{user_id}", response_model=UserOut)
def modifier_compte(user_id: int, data: CompteModifie, db: Session = Depends(get_db),
                    admin: User = Depends(admin_requis)):
    """F6 : modifie le nom, l'email, le téléphone, le rôle ou la langue d'un compte."""
    user = _get_user(db, user_id)
    champs = data.model_dump(exclude_unset=True)
    if "role" in champs and champs["role"] != user.role and user.role == "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Impossible de retirer le rôle d'un administrateur")
    if champs.get("email", user.email) is None and champs.get("telephone", user.telephone) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Il faut garder au moins un email ou un téléphone")
    for cle, valeur in champs.items():
        if cle in ("nom", "role", "langue") and valeur is None:
            continue
        setattr(user, cle, valeur)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email ou téléphone déjà utilisé par un autre compte")
    db.refresh(user)
    return user


@router.post("/users/{user_id}/mot-de-passe", response_model=MessageInfo)
def changer_mot_de_passe_compte(user_id: int, data: NouveauMotDePasse, db: Session = Depends(get_db),
                                admin: User = Depends(admin_requis)):
    """F6 : l'admin donne un nouveau mot de passe (la personne l'a oublié)."""
    user = _get_user(db, user_id)
    user.password_hash = hash_password(data.nouveau_mot_de_passe)
    db.commit()
    return MessageInfo(message="Mot de passe modifié")


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer_compte(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """F6 : supprime un compte et toutes ses données (parcelles, conversations, photos).
    Un administrateur ne peut pas être supprimé ; pour bloquer un compte sans rien effacer : « désactiver »."""
    user = _get_user(db, user_id)
    if user.id == admin.id or user.role == "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Impossible de supprimer un administrateur")
    # Fichiers à effacer du disque (photos et lectures vocales de ses conversations)
    messages = db.scalars(select(Message).join(Conversation).where(Conversation.user_id == user.id)).all()
    chemins = [p.chemin for m in messages for p in m.photos]
    chemins += [f"audio/reponse_{m.id}.mp3" for m in messages if m.role == "assistant"]
    db.delete(user)        # parcelles, conversations, avis... : supprimés par la base (ON DELETE CASCADE)
    db.commit()
    for chemin in chemins:
        supprimer_fichier(chemin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _compter_par(db: Session, colonne, *conditions) -> dict[str, int]:
    """{valeur: nombre} pour une colonne, ex. {'olivier': 3, 'tomate': 1}."""
    requete = select(colonne, func.count()).where(*conditions).group_by(colonne)
    return {str(v): n for v, n in db.execute(requete).all() if v is not None}


def _pourcentage(part: int, total: int) -> float | None:
    return round(100 * part / total, 1) if total else None


@router.get("/stats", response_model=StatsAdmin)
def statistiques(db: Session = Depends(get_db), admin: User = Depends(admin_requis)):
    """Tableau de bord : comptes, parcelles, questions, qualité des photos, satisfaction."""
    nb_questions = db.scalar(select(func.count()).select_from(Message).where(Message.role == "user"))
    nb_reponses = db.scalar(select(func.count()).select_from(Message).where(Message.role == "assistant"))
    nb_photos = db.scalar(select(func.count()).select_from(Photo))
    nb_mauvaises = db.scalar(select(func.count()).select_from(Photo).where(Photo.qualite_ok.is_(False)))
    nb_avis = db.scalar(select(func.count()).select_from(Feedback))
    nb_utiles = db.scalar(select(func.count()).select_from(Feedback).where(Feedback.utile.is_(True)))
    return StatsAdmin(
        comptes=StatsComptes(
            total=db.scalar(select(func.count()).select_from(User)),
            par_statut=_compter_par(db, User.statut),
            par_role=_compter_par(db, User.role),
        ),
        parcelles=StatsParcelles(
            total=db.scalar(select(func.count()).select_from(Parcelle)),
            par_culture=_compter_par(db, Parcelle.culture),
        ),
        conversations=db.scalar(select(func.count()).select_from(Conversation)),
        questions=StatsQuestions(
            total=nb_questions,
            par_langue=_compter_par(db, Message.langue, Message.role == "user"),
            reponses_assistant=nb_reponses,
        ),
        photos=StatsPhotos(total=nb_photos, a_reprendre=nb_mauvaises,
                           taux_qualite_ok=_pourcentage(nb_photos - nb_mauvaises, nb_photos)),
        satisfaction=StatsSatisfaction(nb_avis=nb_avis, taux_utile=_pourcentage(nb_utiles, nb_avis)),
        expert=StatsExpert(**_compter_par(db, ExpertValidation.statut)),
        assistant=_stats_assistant(db, nb_questions, nb_reponses),
        documents=db.scalar(select(func.count()).select_from(Document)),
    )


def _stats_assistant(db: Session, nb_questions: int, nb_reponses: int) -> StatsAssistant:
    """F8 : temps de réponse, maladies les plus fréquentes, outils de l'agent."""
    reponses = Message.role == "assistant"
    moyenne, maximum = db.execute(
        select(func.avg(Message.temps_reponse_ms), func.max(Message.temps_reponse_ms)).where(reponses)
    ).one()
    maladies = db.execute(
        select(Message.diagnostic, func.count())
        .where(reponses, Message.diagnostic.is_not(None))
        .group_by(Message.diagnostic)
        .order_by(func.count().desc())
        .limit(5)
    ).all()
    outils = db.execute(
        select(AgentTrace.outil, func.count(), func.sum(case((AgentTrace.succes.is_(False), 1), else_=0)),
               func.avg(AgentTrace.duree_ms))
        .group_by(AgentTrace.outil)
    ).all()
    ordre = ["historique", "meteo", "maladie", "rag", "vlm"]
    return StatsAssistant(
        temps_moyen_s=round(float(moyenne) / 1000, 1) if moyenne is not None else None,
        temps_max_s=round(maximum / 1000, 1) if maximum is not None else None,
        questions_sans_reponse=max(nb_questions - nb_reponses, 0),
        maladies_frequentes=[MaladieFrequente(diagnostic=d, nombre=n) for d, n in maladies],
        outils=sorted(
            [StatsOutil(outil=o, appels=n, echecs=int(e or 0), duree_moyenne_ms=int(d) if d is not None else None)
             for o, n, e, d in outils],
            key=lambda x: ordre.index(x.outil) if x.outil in ordre else 99),
    )

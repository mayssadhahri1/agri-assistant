import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

Role = Literal["agriculteur", "expert", "admin"]
Langue = Literal["fr", "ar"]
StatutCompte = Literal["en_attente", "valide", "refuse"]
StatutExpert = Literal["en_attente", "valide", "corrige", "rejete"]
MotifExpert = Literal["confiance_basse", "avis_negatif"]

# Rôles qu'on peut choisir dans le formulaire d'inscription.
# "admin" n'est jamais autorisé ici (à créer à la main en base).
# Retirez "expert" si vous voulez qu'un admin valide les experts.
ROLES_INSCRIPTION = ("agriculteur", "expert")


def normaliser_telephone(v: str) -> str:
    """'+216 20-123.456' -> '+21620123456'"""
    return re.sub(r"[\s\-.()]", "", v)


def verifier_mot_de_passe(v: str) -> str:
    """Règles communes à tous les mots de passe (inscription, changement, oubli)."""
    if len(v) < 8:
        raise ValueError("Le mot de passe doit faire au moins 8 caractères")
    if len(v.encode("utf-8")) > 72:
        raise ValueError("Mot de passe trop long (72 octets maximum)")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Le mot de passe doit contenir au moins une lettre et un chiffre")
    return v


def verifier_telephone(v):
    """Nettoie le numéro ('+216 20 123 456' -> '+21620123456') et vérifie son format."""
    if isinstance(v, str):
        v = normaliser_telephone(v.strip())
        if not v:
            return None
        if not re.fullmatch(r"\+?\d{8,15}", v):
            raise ValueError("Numéro de téléphone invalide")
    return v


class UserCreate(BaseModel):
    nom: str = Field(min_length=2, max_length=100)
    email: EmailStr | None = None
    telephone: str | None = Field(default=None, max_length=25)
    password: str = Field(min_length=8)
    role: Role = "agriculteur"
    langue: Langue = "fr"

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v):
        if isinstance(v, str):
            v = v.strip().lower()
            return v or None          # "" envoyé par un formulaire -> None
        return v

    @field_validator("telephone", mode="before")
    @classmethod
    def clean_phone(cls, v):
        if isinstance(v, str):
            v = normaliser_telephone(v.strip())
            if not v:
                return None
            if not re.fullmatch(r"\+?\d{8,15}", v):
                raise ValueError("Numéro de téléphone invalide")
        return v

    @field_validator("nom")
    @classmethod
    def clean_nom(cls, v: str):
        return v.strip()

    @field_validator("password")
    @classmethod
    def password_rules(cls, v: str):
        return verifier_mot_de_passe(v)

    @model_validator(mode="after")
    def check_contact_and_role(self):
        if not self.email and not self.telephone:
            raise ValueError("Renseignez au moins un email ou un téléphone")
        if self.role not in ROLES_INSCRIPTION:
            raise ValueError("Ce rôle n'est pas disponible à l'inscription")
        return self


class CompteCreeParAdmin(UserCreate):
    """F6 : l'admin crée directement un compte (expert, agriculteur ou admin), déjà validé."""
    role: Role = "expert"

    @model_validator(mode="after")
    def check_contact_and_role(self):   # remplace la règle de l'inscription : tous les rôles sont permis
        if not self.email and not self.telephone:
            raise ValueError("Renseignez au moins un email ou un téléphone")
        return self


class CompteModifie(BaseModel):
    """F6 : l'admin modifie un compte. Seuls les champs envoyés changent."""
    nom: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    telephone: str | None = Field(default=None, max_length=25)
    role: Role | None = None
    langue: Langue | None = None

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v):
        return (v.strip().lower() or None) if isinstance(v, str) else v

    @field_validator("telephone", mode="before")
    @classmethod
    def clean_phone(cls, v):
        return verifier_telephone(v)

    @field_validator("nom")
    @classmethod
    def clean_nom(cls, v: str | None):
        return v.strip() if v else v


class NouveauMotDePasse(BaseModel):
    """F6 : l'admin donne un nouveau mot de passe (compte bloqué, mot de passe oublié)."""
    nouveau_mot_de_passe: str

    @field_validator("nouveau_mot_de_passe")
    @classmethod
    def regles(cls, v: str):
        return verifier_mot_de_passe(v)


class ProfilUpdate(BaseModel):
    """PATCH /auth/me : seuls les champs envoyés sont modifiés."""

    nom: str | None = Field(default=None, min_length=2, max_length=100)
    telephone: str | None = Field(default=None, max_length=25)
    langue: Langue | None = None

    @field_validator("nom")
    @classmethod
    def clean_nom(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("telephone", mode="before")
    @classmethod
    def clean_phone(cls, v):
        return verifier_telephone(v)


class ChangementMotDePasse(BaseModel):
    ancien_mot_de_passe: str
    nouveau_mot_de_passe: str

    @field_validator("nouveau_mot_de_passe")
    @classmethod
    def regles(cls, v: str):
        return verifier_mot_de_passe(v)


class MessageInfo(BaseModel):
    message: str


class LoginJSON(BaseModel):
    identifiant: str      # email OU téléphone
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    email: str | None
    telephone: str | None
    role: Role
    langue: Langue
    actif: bool
    statut: StatutCompte
    valide_le: datetime | None = None
    created_at: datetime


class InscriptionOut(UserOut):
    """Réponse de /auth/register : le compte est créé mais doit être validé."""

    message: str = "Compte créé. Il doit être validé par un administrateur avant de pouvoir se connecter."


class CompteAdminOut(UserOut):
    """Compte vu par l'admin, avec son activité."""
    nb_parcelles: int = 0
    nb_questions: int = 0
    derniere_activite: datetime | None = None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# =====================================================================
#  Conversations / messages / photos  (utilisés par routers/conversations.py)
# =====================================================================
class PhotoOut(BaseModel):
    id: int
    url: str
    qualite_ok: bool | None = None


class SourceOut(BaseModel):
    """F2 : extrait de document utilisé pour la réponse."""
    source: str | None = None
    page: int | None = None
    extrait: str | None = None


class OutilOut(BaseModel):
    """F3 : un outil lancé par l'agent (dans l'ordre)."""
    outil: Literal["historique", "meteo", "maladie", "rag", "vlm"]
    succes: bool
    resultat: str | None = None
    duree_ms: int | None = None


class VerificationOut(BaseModel):
    """Ce que l'agriculteur voit de la vérification par l'expert."""
    statut: StatutExpert
    motif: MotifExpert | None = None
    correction: str | None = None
    expert_nom: str | None = None
    traite_le: datetime | None = None


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: Literal["user", "assistant"]
    contenu: str
    langue: Langue | None = None
    diagnostic: str | None = None
    confiance: float | None = None
    created_at: datetime
    photos: list[PhotoOut] = []
    avis_utile: bool | None = None                 # F7 : avis de l'agriculteur (réponses seulement)
    verification: VerificationOut | None = None    # F7 : vérification par un expert
    sources: list[SourceOut] = []                  # F2 : documents consultés (RAG)
    outils: list[OutilOut] = []                    # F3 : ce que l'agent a fait avant de répondre


class ProblemePhoto(BaseModel):
    fichier: str
    probleme: str | None = None


class ConversationIn(BaseModel):
    parcelle_id: int | None = None
    titre: str | None = Field(default=None, max_length=200)


class ConversationOut(BaseModel):
    id: int
    parcelle_id: int | None = None
    titre: str | None = None
    created_at: datetime
    nb_messages: int = 0


class ConversationDetail(ConversationOut):
    messages: list[MessageOut] = []


class QuestionOut(BaseModel):
    message: MessageOut                          # la question enregistrée
    photos_a_reprendre: list[ProblemePhoto] = []
    reponse: MessageOut | None = None            # réponse de l'assistant (VLM)
    assistant_erreur: str | None = None          # si l'assistant n'a pas pu répondre
    transcription: str | None = None             # F4 : texte reconnu dans l'enregistrement vocal
    langue_audio: str | None = None              # F4 : langue reconnue par Whisper
    tunisien_latin: bool = False                 # F4 : question en tunisien écrit en lettres latines


# =====================================================================
#  F7 : avis de l'agriculteur et vérification par un expert
# =====================================================================
class AvisIn(BaseModel):
    utile: bool = Field(description="true = la réponse m'a aidé, false = elle ne m'a pas aidé")
    commentaire: str | None = Field(default=None, max_length=1000)

    @field_validator("commentaire", mode="before")
    @classmethod
    def nettoyer(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v


class AvisOut(BaseModel):
    message_id: int
    utile: bool
    commentaire: str | None = None
    created_at: datetime
    envoye_a_expert: bool        # la réponse est dans la file de l'expert


class AvisDetail(BaseModel):
    utile: bool
    commentaire: str | None = None
    created_at: datetime


class DecisionExpert(BaseModel):
    decision: Literal["valide", "corrige", "rejete"]
    correction: str | None = Field(default=None, max_length=3000,
                                   description="Obligatoire si la décision est « corrige »")

    @model_validator(mode="after")
    def correction_obligatoire(self):
        if self.correction is not None:
            self.correction = self.correction.strip() or None
        if self.decision == "corrige" and not self.correction:
            raise ValueError("La correction est obligatoire quand la décision est « corrige »")
        return self


class DossierExpert(BaseModel):
    """Une réponse de l'assistant à vérifier, avec la question et l'avis de l'agriculteur."""
    id: int
    statut: StatutExpert
    motif: MotifExpert | None = None
    created_at: datetime
    culture: str | None = None             # culture de la parcelle liée
    question: MessageOut | None = None     # question de l'agriculteur (avec ses photos)
    reponse: MessageOut                    # réponse de l'assistant
    avis: list[AvisDetail] = []
    correction: str | None = None
    expert_nom: str | None = None
    traite_le: datetime | None = None
    dans_base: bool = False                # F7 : la réponse validée / corrigée a été ajoutée au RAG


class JourMeteo(BaseModel):
    date: str
    t_min: float | None = None
    t_max: float | None = None
    pluie_mm: float | None = None
    proba_pluie: int | None = None
    humidite: int | None = None


class RisqueOut(BaseModel):
    maladie: str
    niveau: Literal["élevé", "moyen"]
    raison: str


class MeteoParcelleOut(BaseModel):
    """F3 : météo de la parcelle et risques de maladies (règles indicatives)."""
    parcelle_id: int
    culture: str
    resume: str
    temperature: float | None = None
    humidite: int | None = None
    vent: float | None = None
    jours: list[JourMeteo] = []
    conseils: list[str] = []
    risques: list[RisqueOut] = []


class EtatAssistant(BaseModel):
    ollama: bool              # Ollama répond-il ?
    modele: str               # modèle configuré (VLM_MODELE)
    modele_installe: bool
    modeles: list[str] = []
    rag: bool = False         # F2 : recherche dans les documents disponible ?
    rag_extraits: int = 0     # nombre d'extraits indexés dans ChromaDB
    rag_erreur: str | None = None
    voix_entree: bool = False # F4 : faster-whisper installé (questions vocales)
    voix_lecture: bool = False  # F4 : edge-tts installé (lecture des réponses)
    agent: str = "?"            # F3 : « langgraph » ou « séquentiel »
    modele_maladies: bool = False  # F3 : transformers installé (reconnaissance sur photo)


# =====================================================================
#  Parcelles  (utilisés par routers/parcelles.py)
# =====================================================================
Culture = Literal["olivier", "tomate", "ble", "agrumes", "palmier_dattier", "autre"]


class ParcelleIn(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    culture: Culture
    surface_ha: float | None = Field(default=None, gt=0, le=99999999)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    date_plantation: date | None = None

    @field_validator("nom")
    @classmethod
    def clean_nom(cls, v: str):
        v = v.strip()
        if not v:
            raise ValueError("Le nom est obligatoire")
        return v


class ParcelleUpdate(BaseModel):
    """PATCH : tous les champs sont facultatifs, seuls ceux envoyés sont modifiés."""

    nom: str | None = Field(default=None, min_length=1, max_length=100)
    culture: Culture | None = None
    surface_ha: float | None = Field(default=None, gt=0, le=99999999)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    date_plantation: date | None = None

    @field_validator("nom")
    @classmethod
    def clean_nom(cls, v: str | None):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Le nom ne peut pas être vide")
        return v


class ParcelleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    nom: str
    culture: Culture
    surface_ha: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    date_plantation: date | None = None
    created_at: datetime

# =====================================================================
#  Statistiques administrateur  (GET /admin/stats)
# =====================================================================
class StatsComptes(BaseModel):
    total: int
    par_statut: dict[str, int]
    par_role: dict[str, int]


class StatsParcelles(BaseModel):
    total: int
    par_culture: dict[str, int]


class StatsQuestions(BaseModel):
    total: int
    par_langue: dict[str, int]
    reponses_assistant: int


class StatsPhotos(BaseModel):
    total: int
    a_reprendre: int
    taux_qualite_ok: float | None = None   # en %, None s'il n'y a aucune photo


class StatsSatisfaction(BaseModel):
    nb_avis: int
    taux_utile: float | None = None        # en %, None s'il n'y a aucun avis


class DocumentOut(BaseModel):
    """F8 : document de la base de connaissances."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    titre: str
    fichier: str
    type: str
    culture: str | None = None
    theme: str | None = None
    langue: Langue | None = None
    region: str | None = None
    saison: str | None = None
    statut: Literal["en_attente", "indexe", "erreur"]
    nb_chunks: int
    uploaded_by: int | None = None
    created_at: datetime


Saison = Literal["printemps", "ete", "automne", "hiver", "toute_annee"]


class DocumentInfos(BaseModel):
    """Étape 13 : métadonnées d'un document (servent aux filtres de la recherche)."""
    titre: str | None = Field(default=None, max_length=255)
    culture: Culture | Literal["toutes"] | None = None
    theme: str | None = Field(default=None, max_length=100)
    langue: Langue | None = None
    region: str | None = Field(default=None, max_length=100, description="Ex. : Sahel, Cap Bon, Sud")
    saison: Saison | None = None


class DocumentWebIn(DocumentInfos):
    url: str = Field(min_length=10, max_length=255, pattern=r"^https?://")


class RechercheIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    culture: Culture | None = None
    region: str | None = None
    saison: Saison | None = None
    langue: Langue | None = None
    mode: Literal["hybride", "semantique", "mots_cles"] = "hybride"
    nb: int = Field(default=5, ge=1, le=10)


class ResultatOut(BaseModel):
    source: str
    page: int | None = None
    extrait: str
    culture: str | None = None
    distance: float | None = None
    score_bm25: float | None = None
    score: float


class MaladieFrequente(BaseModel):
    diagnostic: str
    nombre: int


class StatsOutil(BaseModel):
    outil: str
    appels: int
    echecs: int
    duree_moyenne_ms: int | None = None


class StatsAssistant(BaseModel):
    """F8 : qualité et fonctionnement de l'assistant."""
    temps_moyen_s: float | None = None       # temps de réponse moyen du VLM
    temps_max_s: float | None = None
    questions_sans_reponse: int = 0          # Ollama arrêté, erreur…
    maladies_frequentes: list[MaladieFrequente] = []
    outils: list[StatsOutil] = []            # outils de l'agent (étape 9)


TypeTraitement = Literal["engrais", "fongicide", "insecticide", "herbicide", "irrigation", "taille", "recolte", "autre"]


class TraitementIn(BaseModel):
    """F5 : ce que l'agriculteur a fait sur sa parcelle."""
    date: date
    type: TypeTraitement
    produit: str | None = Field(default=None, max_length=150)
    quantite: str | None = Field(default=None, max_length=100, description="Texte libre, ex. « 2 kg »")
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("date")
    @classmethod
    def pas_dans_le_futur(cls, v):
        if v > date.today():
            raise ValueError("La date ne peut pas être dans le futur")
        return v

    @field_validator("produit", "quantite", "notes", mode="before")
    @classmethod
    def vide_en_none(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


class TraitementOut(TraitementIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parcelle_id: int
    created_at: datetime

    @field_validator("date")
    @classmethod
    def pas_dans_le_futur(cls, v):   # pas de contrôle à la lecture
        return v


class StatsExpert(BaseModel):
    en_attente: int = 0
    valide: int = 0
    corrige: int = 0
    rejete: int = 0


class StatsAdmin(BaseModel):
    comptes: StatsComptes
    parcelles: StatsParcelles
    conversations: int
    questions: StatsQuestions
    photos: StatsPhotos
    satisfaction: StatsSatisfaction
    expert: StatsExpert = StatsExpert()
    assistant: StatsAssistant = StatsAssistant()
    documents: int = 0                       # documents dans la base de connaissances


# =====================================================================
#  Supervision par l'administrateur (F8) : parcelles, conversations, journal, réglages
# =====================================================================
class ProprietaireOut(BaseModel):
    id: int
    nom: str


class ParcelleAdminOut(BaseModel):
    id: int
    nom: str
    culture: Culture
    surface_ha: float | None = None
    gps: bool = False
    date_plantation: date | None = None
    created_at: datetime
    proprietaire: ProprietaireOut
    nb_conversations: int = 0
    nb_questions: int = 0
    nb_traitements: int = 0
    derniere_question: datetime | None = None


class ConversationAdminOut(BaseModel):
    id: int
    titre: str | None = None
    created_at: datetime
    agriculteur: ProprietaireOut
    parcelle: str | None = None
    culture: str | None = None
    nb_questions: int = 0
    derniere_question: str | None = None
    derniere_date: datetime | None = None
    dernier_diagnostic: str | None = None
    langue: Langue | None = None
    avec_photos: bool = False
    a_verifier: bool = False


class TraceOut(BaseModel):
    """F3 / F8 : un appel d'outil de l'agent (journal)."""
    id: int
    outil: str
    succes: bool
    entree: str | None = None
    sortie: str | None = None
    duree_ms: int | None = None
    created_at: datetime
    message_id: int
    conversation_id: int
    question: str | None = None


class ParametresOut(BaseModel):
    """F8 : réglages de l'assistant (« gérer les modèles » du cahier des charges)."""
    vlm_modele: str
    modeles_installes: list[str] = []
    ollama: bool = False
    seuil_confiance: float
    rag_actif: bool
    rag_nb_passages: int
    vlm_max_mots: int
    modifie_le: datetime | None = None
    modifie_par: str | None = None


class ParametresIn(BaseModel):
    vlm_modele: str | None = Field(default=None, min_length=1, max_length=100)
    seuil_confiance: float | None = Field(default=None, ge=0, le=1)
    rag_actif: bool | None = None
    rag_nb_passages: int | None = Field(default=None, ge=1, le=8)
    vlm_max_mots: int | None = Field(default=None, ge=100, le=4000)

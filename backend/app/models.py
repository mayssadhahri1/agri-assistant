from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Les ENUM ont un nom : obligatoire pour PostgreSQL (MySQL l'ignore)
from .database import Base


# Statuts possibles d'un compte
STATUTS_COMPTE = ("en_attente", "valide", "refuse")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(150), unique=True)
    telephone: Mapped[str | None] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(Enum("agriculteur", "expert", "admin", name="role_utilisateur"), default="agriculteur")
    langue: Mapped[str] = mapped_column(Enum("fr", "ar", name="langue"), default="fr")
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    # Un compte créé par /auth/register attend la validation d'un administrateur
    statut: Mapped[str] = mapped_column(Enum(*STATUTS_COMPTE, name="statut_compte"), default="en_attente")
    valide_par: Mapped[int | None] = mapped_column(Integer)      # id de l'admin qui a décidé
    valide_le: Mapped[datetime | None] = mapped_column(DateTime)  # date de la décision
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


CULTURES = ("olivier", "tomate", "ble", "agrumes", "palmier_dattier", "autre")


class Parcelle(Base):
    __tablename__ = "parcelles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    nom: Mapped[str] = mapped_column(String(100))
    culture: Mapped[str] = mapped_column(Enum(*CULTURES, name="culture"))
    surface_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    date_plantation: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    parcelle_id: Mapped[int | None] = mapped_column(ForeignKey("parcelles.id", ondelete="SET NULL"))
    titre: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.id", cascade="all, delete-orphan", passive_deletes=True
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(Enum("user", "assistant", name="role_message"))
    contenu: Mapped[str] = mapped_column(Text)
    langue: Mapped[str | None] = mapped_column(Enum("fr", "ar", name="langue"))
    diagnostic: Mapped[str | None] = mapped_column(String(200))
    confiance: Mapped[float | None] = mapped_column(Float)
    temps_reponse_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    photos: Mapped[list["Photo"]] = relationship(
        back_populates="message", order_by="Photo.id", cascade="all, delete-orphan", passive_deletes=True
    )
    # F7 : avis de l'agriculteur et vérification par un expert (pour les réponses de l'assistant)
    feedbacks: Mapped[list["Feedback"]] = relationship(
        order_by="Feedback.id", cascade="all, delete-orphan", passive_deletes=True
    )
    # F3 : outils lancés par l'agent pour cette réponse
    traces: Mapped[list["AgentTrace"]] = relationship(
        order_by="AgentTrace.ordre", cascade="all, delete-orphan", passive_deletes=True
    )
    # F2 : extraits de documents donnés au modèle pour cette réponse
    sources: Mapped[list["MessageSource"]] = relationship(
        order_by="MessageSource.id", cascade="all, delete-orphan", passive_deletes=True
    )
    validation: Mapped["ExpertValidation | None"] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    chemin: Mapped[str] = mapped_column(String(255))
    qualite_ok: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    message: Mapped[Message] = relationship(back_populates="photos")


class Feedback(Base):
    """F7 : avis de l'agriculteur sur une réponse (table feedbacks)."""

    __tablename__ = "feedbacks"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    utile: Mapped[bool] = mapped_column(Boolean)
    commentaire: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# Statuts d'un dossier envoyé à l'expert
STATUTS_EXPERT = ("en_attente", "valide", "corrige", "rejete")
# Pourquoi la réponse est envoyée à l'expert
MOTIFS_EXPERT = ("confiance_basse", "avis_negatif")


class ExpertValidation(Base):
    """F7 : une réponse de l'assistant à vérifier par un expert (table expert_validations)."""

    __tablename__ = "expert_validations"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), unique=True)
    expert_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    statut: Mapped[str] = mapped_column(Enum(*STATUTS_EXPERT, name="statut_expert"), default="en_attente")
    motif: Mapped[str | None] = mapped_column(Enum(*MOTIFS_EXPERT, name="motif_expert"))
    correction: Mapped[str | None] = mapped_column(Text)        # réponse corrigée ou commentaire de l'expert
    traite_le: Mapped[datetime | None] = mapped_column(DateTime)  # date de la décision de l'expert
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    message: Mapped[Message] = relationship(back_populates="validation")
    expert: Mapped[User | None] = relationship()


class MessageSource(Base):
    """F2 : un extrait de document (RAG) utilisé pour une réponse (table message_sources)."""

    __tablename__ = "message_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    document_id: Mapped[int | None] = mapped_column(Integer)  # table documents (plus tard, F8)
    source: Mapped[str | None] = mapped_column(String(255))   # nom du PDF
    page: Mapped[int | None] = mapped_column(Integer)
    extrait: Mapped[str | None] = mapped_column(Text)


OUTILS_AGENT = ("maladie", "vlm", "rag", "meteo", "historique")


class AgentTrace(Base):
    """F3 : un outil lancé par l'agent pour une réponse (table agent_traces)."""

    __tablename__ = "agent_traces"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    ordre: Mapped[int] = mapped_column(Integer)
    outil: Mapped[str] = mapped_column(Enum(*OUTILS_AGENT, name="outil_agent"))
    entree: Mapped[str | None] = mapped_column(Text)
    sortie: Mapped[str | None] = mapped_column(Text)
    duree_ms: Mapped[int | None] = mapped_column(Integer)
    succes: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Document(Base):
    """F8 : un document de la base de connaissances (PDF indexé dans ChromaDB)."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(String(255))
    fichier: Mapped[str] = mapped_column(String(255))       # nom du fichier (documents/agriculture) ou adresse web
    type: Mapped[str] = mapped_column(Enum("pdf", "docx", "web", name="type_document"), default="pdf")
    culture: Mapped[str | None] = mapped_column(String(50))
    theme: Mapped[str | None] = mapped_column(String(100))
    langue: Mapped[str | None] = mapped_column(Enum("fr", "ar", name="langue"))
    region: Mapped[str | None] = mapped_column(String(100))
    saison: Mapped[str | None] = mapped_column(String(20))      # printemps, ete, automne, hiver, toute_annee
    statut: Mapped[str] = mapped_column(Enum("en_attente", "indexe", "erreur", name="statut_document"), default="en_attente")
    nb_chunks: Mapped[int] = mapped_column(Integer, default=0)   # nombre d'extraits dans ChromaDB
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


TYPES_TRAITEMENT = ("engrais", "fongicide", "insecticide", "herbicide", "irrigation", "taille", "recolte", "autre")


class Traitement(Base):
    """F5 : un travail ou un traitement fait sur une parcelle (journal de la parcelle)."""

    __tablename__ = "traitements"

    id: Mapped[int] = mapped_column(primary_key=True)
    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelles.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    type: Mapped[str] = mapped_column(Enum(*TYPES_TRAITEMENT, name="type_traitement"))
    produit: Mapped[str | None] = mapped_column(String(150))   # ex. « bouillie bordelaise »
    quantite: Mapped[str | None] = mapped_column(String(100))  # texte libre, noté par l'agriculteur
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Parametre(Base):
    """F8 : réglage de l'assistant modifié par l'administrateur (modèle VLM, seuil de confiance, RAG...).
    Les valeurs de cette table remplacent celles du fichier .env au démarrage du serveur."""

    __tablename__ = "parametres"

    cle: Mapped[str] = mapped_column(String(50), primary_key=True)
    valeur: Mapped[str] = mapped_column(String(255))
    modifie_par: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    modifie_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

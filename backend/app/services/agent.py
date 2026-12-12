"""F3 : l'agent qui prépare la réponse de l'assistant.

Avant d'appeler le VLM, l'agent choisit et lance des « outils » :
  1. historique : les derniers diagnostics et traitements de la même parcelle
  2. meteo      : la météo à la position de la parcelle (si elle a des coordonnées)
  3. maladie    : le risque de maladies selon la culture et la météo
  4. rag        : les extraits des documents agricoles
  5. vlm        : la réponse finale (question + photos + tout ce qui précède)
Chaque appel est noté (table agent_traces) pour savoir ce que l'agent a fait.
"""
import time
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Conversation, Message, Traitement
from .documents import Passage, chercher_passages
from .maladies import Risque, evaluer_risques
from .meteo import Meteo, MeteoIndisponible, conseils_traitement, lire_meteo


@dataclass
class Trace:
    outil: str          # historique | meteo | maladie | rag | vlm
    entree: str
    sortie: str
    duree_ms: int
    succes: bool = True


@dataclass
class Preparation:
    """Ce que les outils ont trouvé, à donner au VLM."""
    traces: list[Trace] = field(default_factory=list)
    historique: list[str] = field(default_factory=list)
    traitements: list[str] = field(default_factory=list)
    meteo: Meteo | None = None
    conseils_meteo: list[str] = field(default_factory=list)
    risques: list[Risque] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)

    def infos_pour_modele(self) -> str:
        """Texte ajouté à la question envoyée au VLM."""
        lignes = []
        if self.historique:
            lignes.append("Diagnostics précédents sur cette parcelle : " + " ; ".join(self.historique))
        if self.traitements:
            lignes.append("Traitements faits récemment : " + " ; ".join(self.traitements))
        if self.meteo:
            lignes.append("Météo à la parcelle : " + self.meteo.resume())
        for c in self.conseils_meteo:
            lignes.append("Conseil météo : " + c)
        for r in self.risques:
            lignes.append(f"Risque {r.niveau} : {r.maladie} ({r.raison}) — règle indicative")
        return "\n".join(lignes)


def _chrono(debut: float) -> int:
    return int((time.perf_counter() - debut) * 1000)


def il_y_a(jour: date) -> str:
    """« aujourd'hui », « hier », « il y a 12 jours »."""
    n = (date.today() - jour).days
    return "aujourd'hui" if n <= 0 else "hier" if n == 1 else f"il y a {n} jours"


def outil_historique(db: Session, parcelle_id: int, avant_message_id: int) -> list[str]:
    """Les 3 derniers diagnostics de l'assistant pour cette parcelle."""
    requete = (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.parcelle_id == parcelle_id, Message.role == "assistant",
               Message.diagnostic.is_not(None), Message.id < avant_message_id)
        .order_by(Message.id.desc())
        .limit(3)
    )
    return [f"{il_y_a(m.created_at.date())} ({m.created_at:%d/%m/%Y}) : {m.diagnostic}"
            for m in db.scalars(requete).all()]


def outil_traitements(db: Session, parcelle_id: int) -> list[str]:
    """F5 : les 5 derniers traitements notés par l'agriculteur."""
    requete = (select(Traitement).where(Traitement.parcelle_id == parcelle_id)
               .order_by(Traitement.date.desc(), Traitement.id.desc()).limit(5))
    return [f"{il_y_a(t.date)} ({t.date:%d/%m/%Y}) : {t.type}" + (f" — {t.produit}" if t.produit else "")
            + (f" ({t.quantite})" if t.quantite else "")
            for t in db.scalars(requete).all()]


def preparer(db: Session, question: str, parcelle, message_id: int) -> Preparation:
    """Lance les outils utiles avant la réponse. Un outil qui échoue n'arrête pas l'agent."""
    prep = Preparation()

    # 1. Historique de la parcelle
    if parcelle is not None:
        debut = time.perf_counter()
        prep.historique = outil_historique(db, parcelle.id, message_id)
        prep.traitements = outil_traitements(db, parcelle.id)   # F5 : journal de la parcelle
        resume = " ; ".join(prep.historique) or "aucun diagnostic précédent"
        if prep.traitements:
            resume += " | traitements : " + " ; ".join(prep.traitements)
        prep.traces.append(Trace("historique", f"parcelle {parcelle.id}", resume, _chrono(debut)))

    # 2. Météo (seulement si la parcelle a une position GPS)
    if parcelle is not None and parcelle.latitude is not None and parcelle.longitude is not None:
        lat, lon = float(parcelle.latitude), float(parcelle.longitude)
        debut = time.perf_counter()
        try:
            prep.meteo = lire_meteo(lat, lon)
            prep.conseils_meteo = conseils_traitement(prep.meteo)
            prep.traces.append(Trace("meteo", f"{lat}, {lon}", prep.meteo.resume(), _chrono(debut)))
        except MeteoIndisponible as e:
            prep.traces.append(Trace("meteo", f"{lat}, {lon}", str(e), _chrono(debut), succes=False))

    # 3. Risque de maladies (il faut la culture et la météo)
    if prep.meteo is not None and parcelle is not None:
        debut = time.perf_counter()
        prep.risques = evaluer_risques(parcelle.culture, prep.meteo)
        sortie = " ; ".join(f"{r.maladie} : risque {r.niveau}" for r in prep.risques) or "pas de risque particulier"
        prep.traces.append(Trace("maladie", parcelle.culture, sortie, _chrono(debut)))

    # 4. Documents agricoles (RAG)
    debut = time.perf_counter()
    culture = parcelle.culture if parcelle is not None else None
    prep.passages = chercher_passages(question, culture)
    prep.traces.append(Trace("rag", question[:200],
                             " ; ".join(f"{p.source} p.{p.page}" for p in prep.passages) or "aucun extrait pertinent",
                             _chrono(debut)))
    return prep


def lignes_agent(prep: Preparation, langue: str) -> str:
    """Partie « météo et risques » ajoutée à la fin de la réponse pour l'agriculteur."""
    if not prep.meteo and not prep.risques:
        return ""
    if langue == "ar":
        titre, risque, indic = "الطقس ومخاطر الأمراض", "خطر", "(تقدير تقريبي)"
    else:
        titre, risque, indic = "Météo et risques", "Risque", "(estimation indicative)"
    lignes = [titre + " :"]
    if prep.meteo:
        lignes.append("- " + prep.meteo.resume())
    lignes += [f"- {c}" for c in prep.conseils_meteo]
    lignes += [f"- {risque} {r.niveau} : {r.maladie} {indic}" for r in prep.risques]
    return "\n".join(lignes)

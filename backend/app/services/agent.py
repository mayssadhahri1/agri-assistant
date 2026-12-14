"""F3 : l'agent de l'assistant, construit comme un graphe LangGraph.

L'agent CHOISIT son chemin selon la situation (arêtes conditionnelles) :

    START ─► historique ─┬─► meteo ─┬─► maladie ─► rag ─► vlm ─► END
          (si parcelle)  │ (si GPS) │  (météo et/ou photo d'une culture connue)
                         └──────────┴─────────────► rag

  - historique : derniers diagnostics et traitements de la parcelle
  - meteo      : météo à la position GPS de la parcelle (Open-Meteo)
  - maladie    : risque selon la météo (règles) + reconnaissance sur la photo (modèle d'images)
  - rag        : extraits des documents (recherche hybride)
  - vlm        : réponse finale avec tout ce qui précède
Chaque outil est noté (table agent_traces). Sans LangGraph installé, le même chemin
est suivi pas à pas (mode « séquentiel »).
"""
import time
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Conversation, Message, Traitement
from .documents import Passage, chercher_passages
from .maladies import Risque, evaluer_risques
from .maladies_image import ModeleIndisponible, Prediction, culture_connue, nom_maladie, reconnaitre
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
    predictions: list[Prediction] = field(default_factory=list)   # modèle d'images
    passages: list[Passage] = field(default_factory=list)

    def infos_pour_modele(self) -> str:
        """Texte ajouté à la question envoyée au VLM."""
        lignes = []
        if self.historique:
            # Contexte seulement : un petit modèle a tendance à répéter l'ancien diagnostic même si la
            # nouvelle question parle d'autre chose (taille, irrigation...) — d'où la consigne explicite.
            lignes.append("Diagnostics précédents sur cette parcelle (contexte seulement : réponds à la NOUVELLE "
                          "question, ne reprends un ancien diagnostic que si elle décrit les mêmes symptômes) : "
                          + " ; ".join(self.historique))
        if self.traitements:
            lignes.append("Traitements faits récemment : " + " ; ".join(self.traitements))
        if self.meteo:
            lignes.append("Météo à la parcelle : " + self.meteo.resume())
        for c in self.conseils_meteo:
            lignes.append("Conseil météo : " + c)
        for r in self.risques:
            lignes.append(f"Risque {r.niveau} : {r.maladie} ({r.raison}) — règle indicative")
        if self.predictions:
            lignes.append("Modèle de reconnaissance d'images (indicatif) : "
                          + ", ".join(f"{p.maladie} {round(p.probabilite * 100)} %" for p in self.predictions))
            meilleur = self.predictions[0]
            if meilleur.probabilite >= 0.6:
                # modèle spécialisé entraîné sur les feuilles (F1 0,99) : plus fiable que le VLM pour nommer la maladie
                lignes.append(f"Ce modèle spécialisé est très fiable sur les photos de feuilles : si les symptômes "
                              f"visibles correspondent, donne « {meilleur.maladie} » comme diagnostic.")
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


def _signaler(etat: dict, evenement: dict) -> None:
    """Étape 15 : prévient l'application en direct (route /messages/flux), si elle écoute."""
    rappel = etat.get("rappel")
    if rappel is not None:
        try:
            rappel(evenement)
        except Exception:
            pass


def _signaler_trace(etat: dict) -> None:
    t = etat["prep"].traces[-1]
    _signaler(etat, {"type": "outil", "outil": t.outil, "succes": t.succes, "resultat": t.sortie[:300],
                     "duree_ms": t.duree_ms})


# ------------------------------------------------------------------ les nœuds (outils)
def noeud_historique(etat: dict) -> dict:
    prep, parcelle, db = etat["prep"], etat["parcelle"], etat["db"]
    debut = time.perf_counter()
    prep.historique = outil_historique(db, parcelle.id, etat["message_id"])
    prep.traitements = outil_traitements(db, parcelle.id)   # F5 : journal de la parcelle
    resume = " ; ".join(prep.historique) or "aucun diagnostic précédent"
    if prep.traitements:
        resume += " | traitements : " + " ; ".join(prep.traitements)
    prep.traces.append(Trace("historique", f"parcelle {parcelle.id}", resume, _chrono(debut)))
    _signaler_trace(etat)
    return {"prep": prep}


def noeud_meteo(etat: dict) -> dict:
    prep, parcelle = etat["prep"], etat["parcelle"]
    lat, lon = float(parcelle.latitude), float(parcelle.longitude)
    debut = time.perf_counter()
    try:
        prep.meteo = lire_meteo(lat, lon)
        prep.conseils_meteo = conseils_traitement(prep.meteo)
        prep.traces.append(Trace("meteo", f"{lat}, {lon}", prep.meteo.resume(), _chrono(debut)))
    except MeteoIndisponible as e:
        prep.traces.append(Trace("meteo", f"{lat}, {lon}", str(e), _chrono(debut), succes=False))
    _signaler_trace(etat)
    return {"prep": prep}


def noeud_maladie(etat: dict) -> dict:
    """Risque selon la météo (règles) + reconnaissance sur la photo (modèle d'images)."""
    prep, parcelle, images = etat["prep"], etat["parcelle"], etat["images"]
    culture = parcelle.culture if parcelle is not None else None
    debut = time.perf_counter()
    morceaux, succes, entree = [], True, []
    if prep.meteo is not None:
        entree.append("météo")
        prep.risques = evaluer_risques(culture, prep.meteo)
        morceaux.append(" ; ".join(f"{r.maladie} : risque {r.niveau}" for r in prep.risques)
                        or "pas de risque particulier")
    if images and _photo_utile(etat):
        entree.append(f"{len(images)} photo(s)")
        try:
            prep.predictions = reconnaitre(images, culture)
            morceaux.append("photo : " + ", ".join(f"{p.maladie} {round(p.probabilite * 100)} %"
                                                     for p in prep.predictions))
        except ModeleIndisponible as e:
            succes = False
            morceaux.append(f"photo : {e}")
    prep.traces.append(Trace("maladie", f"{culture} ({' + '.join(entree)})", " | ".join(morceaux),
                             _chrono(debut), succes=succes))
    _signaler_trace(etat)
    return {"prep": prep}


def noeud_rag(etat: dict) -> dict:
    prep, parcelle = etat["prep"], etat["parcelle"]
    debut = time.perf_counter()
    prep.passages = chercher_passages(etat["question"], parcelle.culture if parcelle is not None else None)
    prep.traces.append(Trace("rag", etat["question"][:200],
                             " ; ".join(f"{p.source} p.{p.page}" for p in prep.passages) or "aucun extrait pertinent",
                             _chrono(debut)))
    _signaler_trace(etat)
    return {"prep": prep}


def noeud_vlm(etat: dict) -> dict:
    from .vlm import VLMIndisponible, repondre
    prep = etat["prep"]
    debut = time.perf_counter()
    _signaler(etat, {"type": "outil_debut", "outil": "vlm"})
    def progression(jetons: int):
        # réponse en direct : nombre de mots déjà écrits par le modèle
        _signaler(etat, {"type": "generation", "jetons": jetons})
    try:
        resultat = repondre(etat["question_vlm"], etat["langue"], etat["images"], etat["parcelle"],
                            etat["photos_floues"], prep.passages, prep.infos_pour_modele(),
                            progression if etat.get("rappel") is not None else None)
    except VLMIndisponible as e:
        return {"erreur": str(e)}
    sortie = (resultat.diagnostic or "réponse sans diagnostic") + (" (cache)" if resultat.depuis_cache else "")
    prep.traces.append(Trace("vlm", f"{len(etat['images'])} photo(s)", sortie,
                             0 if resultat.depuis_cache else (resultat.temps_ms or _chrono(debut))))
    _signaler_trace(etat)
    return {"prep": prep, "resultat": resultat}


# ------------------------------------------------------------------ les choix de l'agent
def _photo_utile(etat: dict) -> bool:
    from ..config import settings
    parcelle = etat["parcelle"]
    return settings.maladie_actif and parcelle is not None and culture_connue(parcelle.culture)


def choix_depart(etat: dict) -> str:
    return "historique" if etat["parcelle"] is not None else "rag"


def choix_apres_historique(etat: dict) -> str:
    from .intentions import besoin_meteo
    p = etat["parcelle"]
    question = f"{etat['question']} {etat.get('question_vlm') or ''}"
    if p.latitude is not None and p.longitude is not None and besoin_meteo(question, bool(etat["images"])):
        return "meteo"
    return "maladie" if etat["images"] and _photo_utile(etat) else "rag"


def choix_apres_meteo(etat: dict) -> str:
    return "maladie" if etat["prep"].meteo is not None or (etat["images"] and _photo_utile(etat)) else "rag"


NOEUDS = {"historique": noeud_historique, "meteo": noeud_meteo, "maladie": noeud_maladie,
          "rag": noeud_rag, "vlm": noeud_vlm}
CHOIX = {"historique": choix_apres_historique, "meteo": choix_apres_meteo}
SUIVANT = {"maladie": "rag", "rag": "vlm", "vlm": None}

_graphe = None
MOTEUR = ["?"]


def construire_graphe():
    """Le graphe LangGraph (compilé une seule fois)."""
    global _graphe
    if _graphe is None:
        from typing import Any, TypedDict

        from langgraph.graph import END, START, StateGraph

        class Etat(TypedDict, total=False):
            db: Any
            question: str
            question_vlm: str
            langue: str
            parcelle: Any
            message_id: int
            images: list
            photos_floues: list
            prep: Any
            resultat: Any
            erreur: str
            rappel: Any

        g = StateGraph(Etat)
        for nom, fonction in NOEUDS.items():
            g.add_node(nom, fonction)
        g.add_conditional_edges(START, choix_depart, {"historique": "historique", "rag": "rag"})
        g.add_conditional_edges("historique", choix_apres_historique, {"meteo": "meteo", "maladie": "maladie", "rag": "rag"})
        g.add_conditional_edges("meteo", choix_apres_meteo, {"maladie": "maladie", "rag": "rag"})
        g.add_edge("maladie", "rag")
        g.add_edge("rag", "vlm")
        g.add_edge("vlm", END)
        _graphe = g.compile()
    return _graphe


def moteur_agent() -> str:
    """« langgraph » si LangGraph est installé, sinon « séquentiel »."""
    try:
        construire_graphe()
        return "langgraph"
    except ImportError:
        return "séquentiel"


def executer_agent(db: Session, question: str, question_vlm: str, langue: str, parcelle, message_id: int,
                   images: list, photos_floues: list[str], rappel=None):
    """Lance l'agent. Renvoie (preparation, resultat du VLM ou None, erreur ou None).
    rappel(evenement) est appelé à chaque étape (réponse en direct, étape 15)."""
    etat = {"db": db, "question": question, "question_vlm": question_vlm, "langue": langue, "parcelle": parcelle,
            "message_id": message_id, "images": images, "photos_floues": photos_floues, "prep": Preparation(),
            "rappel": rappel}
    try:
        final = construire_graphe().invoke(etat)
    except ImportError:
        # Sans LangGraph : même chemin, pas à pas
        nom = choix_depart(etat)
        final = dict(etat)
        while nom:
            final.update(NOEUDS[nom](final))
            nom = CHOIX[nom](final) if nom in CHOIX else SUIVANT[nom]
    return final["prep"], final.get("resultat"), final.get("erreur")


def lignes_agent(prep: Preparation, langue: str) -> str:
    """Partie « météo et risques » ajoutée à la fin de la réponse pour l'agriculteur."""
    if not prep.meteo and not prep.risques and not prep.predictions:
        return ""
    if langue == "ar":
        titre, risque, indic = "الطقس ومخاطر الأمراض", "خطر", "(تقدير تقريبي)"
    else:
        titre, risque, indic = "Météo et risques", "Risque", "(estimation indicative)"
    if not prep.meteo and not prep.risques:
        titre = "الأمراض المحتملة" if langue == "ar" else "Maladies possibles"
    lignes = [titre + " :"]
    if prep.meteo:
        lignes.append("- " + prep.meteo.resume())
    lignes += [f"- {c}" for c in prep.conseils_meteo]
    lignes += [f"- {risque} {r.niveau} : {r.maladie} {indic}" for r in prep.risques]
    if prep.predictions:
        photo = "التعرف على الصورة" if langue == "ar" else "Reconnaissance sur la photo"
        lignes.append(f"- {photo} : " + ", ".join(f"{nom_maladie(p.maladie, langue)} ({round(p.probabilite * 100)} %)"
                                                    for p in prep.predictions) + f" {indic}")
    return "\n".join(lignes)


SEUIL_MODELE_SUR = 0.8   # au-dessus, le modèle de maladies (F1 0,99 sur les feuilles) l'emporte sur le VLM


def diagnostic_du_modele(prep: Preparation, langue: str) -> tuple[str, str] | None:
    """Si le modèle spécialisé est très sûr d'une maladie, renvoie (diagnostic, phrase à ajouter en tête).
    Le petit VLM se trompe souvent de nom de maladie ; le modèle entraîné sur les feuilles est bien plus fiable."""
    if not prep.predictions:
        return None
    p = prep.predictions[0]
    if p.probabilite < SEUIL_MODELE_SUR or p.maladie == "Feuille saine":
        return None
    nom, pourcent = nom_maladie(p.maladie, langue), round(p.probabilite * 100)
    if langue == "ar":
        phrase = f"نموذج التعرف على الأمراض (متخصص في صور الأوراق) يشير إلى: {nom} ({pourcent} %)."
    else:
        phrase = f"Le modèle de reconnaissance des maladies (spécialisé sur les photos de feuilles) indique : {nom} ({pourcent} %)."
    return nom, phrase

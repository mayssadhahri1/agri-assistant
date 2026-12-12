"""F2 : chercher dans les documents agricoles (RAG de Nour) avant de répondre.

Le RAG (ChromaDB + sentence-transformers) est facultatif : s'il n'est pas installé
ou s'il plante, l'assistant répond quand même, simplement sans documents.
"""
import logging
from dataclasses import dataclass

from ..config import settings

log = logging.getLogger(__name__)


@dataclass
class Passage:
    source: str        # nom du PDF
    page: int | None
    extrait: str
    distance: float | None


_retrieve = None   # fonction retrieve_context, chargée au premier appel (le modèle met du temps)
_erreur = None     # raison pour laquelle le RAG n'est pas disponible


def _charger():
    """Importe le RAG une seule fois. Renvoie la fonction de recherche, ou None."""
    global _retrieve, _erreur
    if _retrieve is None and _erreur is None:
        try:
            from .rag.retriever import retrieve_context
            _retrieve = retrieve_context
        except Exception as e:  # chromadb / sentence-transformers absents, base illisible...
            _erreur = f"{type(e).__name__} : {e}"
            log.warning("RAG indisponible : %s", _erreur)
    return _retrieve


def etat_rag() -> tuple[bool, int, str | None]:
    """(RAG disponible ?, nombre d'extraits indexés, erreur éventuelle)."""
    if not settings.rag_actif:
        return False, 0, "RAG désactivé (RAG_ACTIF=false)"
    if _charger() is None:
        return False, 0, _erreur
    try:
        from .rag.vector_store import collection
        return True, collection.count(), None
    except Exception as e:
        return False, 0, str(e)


def chercher_passages(question: str, culture: str | None = None) -> list[Passage]:
    """Les extraits de documents les plus proches de la question (liste vide si rien de pertinent)."""
    if not settings.rag_actif or _charger() is None:
        return []
    requete = f"{question} ({culture})" if culture else question  # la culture aide la recherche
    try:
        resultat = _retrieve(requete, top_k=settings.rag_nb_passages)
    except Exception as e:
        log.warning("Recherche RAG impossible : %s", e)
        return []
    passages = []
    for p in resultat.get("passages", []):
        distance = p.get("score_distance")
        if distance is not None and distance > settings.rag_distance_max:
            continue  # extrait trop éloigné : il risque d'induire le modèle en erreur
        extrait = " ".join(str(p.get("contenu") or "").split())
        if any(extrait == deja.extrait for deja in passages):
            continue  # même morceau indexé deux fois : on ne le garde qu'une fois
        page = p.get("page")
        passages.append(Passage(
            source=str(p.get("source") or "document"),
            page=page if isinstance(page, int) else None,
            extrait=extrait,  # espaces et retours à la ligne nettoyés
            distance=distance,
        ))
    return passages

"""Étape 13 (F2) : recherche HYBRIDE dans la base de connaissances.

- recherche sémantique (sens de la phrase) : ChromaDB + embeddings (RAG de Nour) ;
- recherche par mots-clés : BM25 (utile pour les noms précis : « cycloconium », « mildiou ») ;
- fusion des deux classements (Reciprocal Rank Fusion) ;
- filtres : culture, région, saison, langue (un document « général » passe tous les filtres).
"""
import re
import threading
import unicodedata
from dataclasses import dataclass

from ..config import settings

MOTS_VIDES = set("""le la les un une des de du d l et ou a au aux en dans sur pour par avec sans ce cet cette ces
mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous vous ils elles me te se
qui que quoi dont est sont etre ai as avons avez ont fait faire plus tres pas ne n y si comment pourquoi quand
quel quelle quels quelles the of and to is in it""".split())
K_RRF = 60     # constante classique de la fusion de classements

_verrou = threading.Lock()
_cache = {"cle": None, "bm25": None, "ids": [], "docs": [], "metas": [], "mots": []}
VERSION = [0]  # augmente quand un document est ajouté ou supprimé (le cache BM25 est refait)


@dataclass
class Resultat:
    id: str
    source: str
    page: int | None
    extrait: str
    culture: str | None
    distance: float | None      # recherche sémantique (plus petit = plus proche)
    score_bm25: float | None    # recherche par mots-clés (plus grand = mieux)
    score: float                # score final après fusion


def mots(texte: str) -> list[str]:
    """Minuscules, sans accents (ni voyelles courtes arabes), sans mots vides."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return [m for m in re.findall(r"\w+", texte) if len(m) > 1 and m not in MOTS_VIDES and not m.isdigit()]


def invalider_cache() -> None:
    VERSION[0] += 1


def _index_bm25(collection):
    """Construit (ou réutilise) l'index BM25 de tous les extraits."""
    from rank_bm25 import BM25Okapi
    cle = (collection.count(), VERSION[0])
    with _verrou:
        if _cache["cle"] != cle:
            data = collection.get(include=["documents", "metadatas"])
            _cache["ids"] = data.get("ids") or []
            _cache["docs"] = data.get("documents") or []
            _cache["metas"] = data.get("metadatas") or [{} for _ in _cache["ids"]]
            _cache["mots"] = [mots(d or "") for d in _cache["docs"]]
            _cache["bm25"] = BM25Okapi(_cache["mots"]) if _cache["mots"] else None
            _cache["cle"] = cle
        return _cache


def _passe_filtres(meta: dict, culture, region, saison, langue) -> bool:
    meta = meta or {}

    def ok(cle, valeur, generales):
        v = meta.get(cle)
        return valeur is None or v in (None, "") or v in generales or v == valeur

    return (ok("culture", culture, ("toutes",)) and ok("region", region, ("toutes",))
            and ok("saison", saison, ("toute_annee",)) and ok("langue", langue, ()))


def rechercher(question: str, culture: str | None = None, region: str | None = None, saison: str | None = None,
               langue: str | None = None, nb: int = 3, mode: str = "hybride",
               distance_max: float | None = None) -> list[Resultat]:
    """Les meilleurs extraits pour la question. mode : hybride, semantique ou mots_cles."""
    from .rag.vector_store import collection, search_documents
    if collection.count() == 0 or not question.strip():
        return []
    distance_max = settings.rag_distance_max if distance_max is None else distance_max
    candidats: dict[str, Resultat] = {}
    rangs: dict[str, float] = {}

    if mode in ("hybride", "semantique"):
        brut = search_documents(question, top_k=min(20, collection.count()))
        classement = 0
        for i, doc, meta, dist in zip(brut["ids"][0], brut["documents"][0], brut["metadatas"][0], brut["distances"][0]):
            if not _passe_filtres(meta, culture, region, saison, langue):
                continue
            if mode == "hybride" and dist is not None and dist > distance_max:
                continue   # trop loin en sens ; il peut encore venir par les mots-clés
            classement += 1
            rangs[i] = rangs.get(i, 0) + 1 / (K_RRF + classement)
            candidats[i] = Resultat(i, (meta or {}).get("source", "document"), (meta or {}).get("page"), doc or "",
                                    (meta or {}).get("culture"), round(float(dist), 4), None, 0)

    if mode in ("hybride", "mots_cles"):
        index = _index_bm25(collection)
        requete = mots(question)
        if index["bm25"] is not None and requete:
            scores = index["bm25"].get_scores(requete)
            requete_set = set(requete)
            # Question courte : 1 mot en commun suffit ; sinon il en faut au moins 2 (évite le « bruit »)
            min_communs = 1 if len(requete_set) <= 2 or mode == "mots_cles" else 2
            ordre = sorted(range(len(scores)), key=lambda k: scores[k], reverse=True)
            classement = 0
            for k in ordre:
                if classement >= 20 or len(requete_set & set(index["mots"][k])) < min_communs:
                    continue   # pas assez de mots de la question dans cet extrait
                meta = index["metas"][k] or {}
                if not _passe_filtres(meta, culture, region, saison, langue):
                    continue
                classement += 1
                i = index["ids"][k]
                rangs[i] = rangs.get(i, 0) + 1 / (K_RRF + classement)
                if i in candidats:
                    candidats[i].score_bm25 = round(float(scores[k]), 3)
                else:
                    candidats[i] = Resultat(i, meta.get("source", "document"), meta.get("page"), index["docs"][k] or "",
                                            meta.get("culture"), None, round(float(scores[k]), 3), 0)

    for i, r in candidats.items():
        r.score = round(rangs[i] * 1000, 2)
    return sorted(candidats.values(), key=lambda r: r.score, reverse=True)[:nb]

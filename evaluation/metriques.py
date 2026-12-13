"""Métriques de l'évaluation (cahier des charges § 8), sans bibliothèque lourde.

- couverture des mots-clés attendus (exactitude approchée du diagnostic) ;
- ROUGE-L et BLEU (réponse comparée à la réponse de référence validée) ;
- Recall@k, MRR et précision du contexte (RAG) ;
- WER (voix) ;
- accuracy, F1 et matrice de confusion (modèle de maladies).
"""
import math
import re
import unicodedata
from collections import Counter

_ARABE = re.compile(r"[؀-ۿ]")


def normaliser(texte: str) -> str:
    """Minuscules, sans accents (lettres latines), sans signes diacritiques arabes, sans ponctuation."""
    texte = unicodedata.normalize("NFKD", (texte or "").lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = texte.replace("œ", "oe").replace("ـ", "")
    texte = re.sub(r"[أإآ]", "ا", texte).replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"[^\w؀-ۿ]+", " ", texte).strip()


def mots(texte: str) -> list[str]:
    return normaliser(texte).split()


# ------------------------------------------------------------------ réponses
def couverture_mots_cles(reponse: str, mots_cles: list[str]) -> float:
    """Part des mots-clés présents. « a|b » : l'un ou l'autre suffit."""
    if not mots_cles:
        return 1.0
    texte = " " + normaliser(reponse) + " "
    trouves = sum(any(" " + normaliser(alt) in texte for alt in cle.split("|")) for cle in mots_cles)
    return trouves / len(mots_cles)


def rouge_l(reponse: str, reference: str) -> float:
    """F-mesure ROUGE-L (plus longue sous-suite commune de mots)."""
    a, b = mots(reponse), mots(reference)
    if not a or not b:
        return 0.0
    precedente = [0] * (len(b) + 1)
    for x in a:
        ligne = [0]
        for j, y in enumerate(b, 1):
            ligne.append(precedente[j - 1] + 1 if x == y else max(precedente[j], ligne[j - 1]))
        precedente = ligne
    lcs = precedente[-1]
    if lcs == 0:
        return 0.0
    p, r = lcs / len(a), lcs / len(b)
    return 2 * p * r / (p + r)


def bleu(reponse: str, reference: str, n_max: int = 4) -> float:
    """BLEU d'une phrase (lissage +1, pénalité de brièveté)."""
    a, b = mots(reponse), mots(reference)
    if not a or not b:
        return 0.0
    logs = []
    for n in range(1, n_max + 1):
        ca = Counter(tuple(a[i:i + n]) for i in range(len(a) - n + 1))
        cb = Counter(tuple(b[i:i + n]) for i in range(len(b) - n + 1))
        communs = sum(min(c, cb[g]) for g, c in ca.items())
        logs.append(math.log((communs + 1) / (max(sum(ca.values()), 0) + 1)))
    bp = 1.0 if len(a) > len(b) else math.exp(1 - len(b) / len(a))
    return bp * math.exp(sum(logs) / n_max)


# ------------------------------------------------------------------ RAG
def rang_premier_pertinent(sources: list[str], attendues: list[str]) -> int | None:
    """Position (1, 2, ...) du premier extrait qui vient d'un document attendu."""
    for i, s in enumerate(sources, 1):
        if s in attendues:
            return i
    return None


def recall_at_k(sources: list[str], attendues: list[str], k: int) -> float:
    rang = rang_premier_pertinent(sources[:k], attendues)
    return 1.0 if rang else 0.0


def precision_contexte(sources: list[str], attendues: list[str]) -> float:
    """Part des extraits donnés au modèle qui viennent d'un bon document."""
    return sum(s in attendues for s in sources) / len(sources) if sources else 0.0


# ------------------------------------------------------------------ voix
def wer(hypothese: str, reference: str) -> float:
    """Word Error Rate = (substitutions + suppressions + insertions) / nombre de mots de la référence."""
    h, r = mots(hypothese), mots(reference)
    if not r:
        return 0.0 if not h else 1.0
    d = list(range(len(h) + 1))
    for i, mr in enumerate(r, 1):
        precedent, d[0] = d[0], i
        for j, mh in enumerate(h, 1):
            courant = min(d[j] + 1, d[j - 1] + 1, precedent + (mr != mh))
            precedent, d[j] = d[j], courant
    return d[-1] / len(r)


# ------------------------------------------------------------------ classification
def classification(vrais: list[str], predits: list[str]) -> dict:
    """Accuracy, F1 macro et matrice de confusion (lignes = vraie classe, colonnes = prédite)."""
    classes = sorted(set(vrais) | set(predits))
    matrice = [[0] * len(classes) for _ in classes]
    index = {c: i for i, c in enumerate(classes)}
    for v, p in zip(vrais, predits):
        matrice[index[v]][index[p]] += 1
    f1s = {}
    for c in sorted(set(vrais)):
        i = index[c]
        vp = matrice[i][i]
        fp = sum(matrice[k][i] for k in range(len(classes))) - vp
        fn = sum(matrice[i]) - vp
        p = vp / (vp + fp) if vp + fp else 0.0
        r = vp / (vp + fn) if vp + fn else 0.0
        f1s[c] = 2 * p * r / (p + r) if p + r else 0.0
    return {"accuracy": sum(v == p for v, p in zip(vrais, predits)) / len(vrais) if vrais else 0.0,
            "f1_macro": sum(f1s.values()) / len(f1s) if f1s else 0.0, "f1_par_classe": f1s,
            "classes": classes, "matrice": matrice}


def moyenne(valeurs) -> float | None:
    valeurs = [v for v in valeurs if v is not None]
    return sum(valeurs) / len(valeurs) if valeurs else None


def centile(valeurs, q: float) -> float | None:
    valeurs = sorted(v for v in valeurs if v is not None)
    if not valeurs:
        return None
    k = (len(valeurs) - 1) * q
    bas, haut = math.floor(k), math.ceil(k)
    return valeurs[bas] + (valeurs[haut] - valeurs[bas]) * (k - bas)

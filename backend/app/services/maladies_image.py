"""F3 : reconnaître une maladie sur la photo d'une feuille (modèle d'images pré-entraîné).

Modèle par défaut : MobileNetV2 affiné sur PlantVillage (≈ 95 % de précision sur ce jeu de données,
38 classes : tomate, agrumes, pomme de terre, vigne...). Téléchargé au 1er usage (≈ 15 Mo, dans HF_HOME).
Il ne connaît pas l'olivier, le blé ni le palmier : pour ces cultures, l'agent garde les règles météo.
Le résultat est INDICATIF : il aide le VLM et l'expert, il ne remplace pas un diagnostic.
"""
import logging
import threading
from dataclasses import dataclass

from ..config import settings

log = logging.getLogger("uvicorn.error")

# culture de la parcelle -> nom de la plante dans les étiquettes PlantVillage
# (l'olivier sert au modèle affiné par evaluation/notebooks/entrainement_modele_maladies.ipynb)
PLANTES = {"tomate": "tomato", "agrumes": "orange", "olivier": "olive"}

# mots-clés de l'étiquette -> nom français
TRADUCTIONS = [
    ("healthy", "Feuille saine"),
    ("late_blight", "Mildiou"), ("late blight", "Mildiou"),
    ("early_blight", "Alternariose"), ("early blight", "Alternariose"),
    ("bacterial_spot", "Tache bactérienne"), ("bacterial spot", "Tache bactérienne"),
    ("leaf_mold", "Cladosporiose (moisissure des feuilles)"), ("leaf mold", "Cladosporiose (moisissure des feuilles)"),
    ("septoria", "Septoriose"),
    ("spider_mite", "Acariens (tétranyque)"), ("spider mite", "Acariens (tétranyque)"),
    ("target_spot", "Tache cible (corynesporiose)"), ("target spot", "Tache cible (corynesporiose)"),
    ("yellow_leaf_curl", "Virus des feuilles jaunes en cuillère (TYLCV)"),
    ("yellow leaf curl", "Virus des feuilles jaunes en cuillère (TYLCV)"),
    ("mosaic", "Virus de la mosaïque"),
    ("peacock", "Œil de paon"), ("aculus", "Acariose (Aculus olearius)"),
    ("haunglongbing", "Huanglongbing (verdissement des agrumes)"),
    ("greening", "Huanglongbing (verdissement des agrumes)"),
]


# nom français -> nom arabe (réponses en arabe)
NOMS_AR = {
    "Feuille saine": "ورقة سليمة", "Mildiou": "البياض الزغبي (الميلديو)", "Alternariose": "اللفحة المبكرة (الألترناريا)",
    "Tache bactérienne": "التبقع البكتيري", "Cladosporiose (moisissure des feuilles)": "عفن الأوراق (الكلادوسبوريوم)",
    "Septoriose": "تبقع الأوراق السبتوري", "Acariens (tétranyque)": "العنكبوت الأحمر (الأكاروس)",
    "Tache cible (corynesporiose)": "التبقع الهدفي", "Virus des feuilles jaunes en cuillère (TYLCV)":
    "فيروس تجعد واصفرار أوراق الطماطم", "Virus de la mosaïque": "فيروس الموزاييك",
    "Huanglongbing (verdissement des agrumes)": "مرض اخضرار الحمضيات", "Œil de paon": "عين الطاووس",
    "Acariose (Aculus olearius)": "أكاروس الزيتون",
}


def nom_maladie(maladie: str, langue: str) -> str:
    return NOMS_AR.get(maladie, maladie) if langue == "ar" else maladie


@dataclass
class Prediction:
    maladie: str       # en français
    etiquette: str     # étiquette brute du modèle
    probabilite: float # entre 0 et 1


class ModeleIndisponible(Exception):
    """transformers absent ou modèle impossible à télécharger."""


_pipe = None
_verrou = threading.Lock()


def culture_connue(culture: str | None) -> bool:
    """Culture que le modèle d'images sait reconnaître (MALADIE_CULTURES dans le .env)."""
    cultures = {c.strip() for c in settings.maladie_cultures.split(",")}
    return bool(culture) and culture in PLANTES and culture in cultures


def traduire(etiquette: str) -> str:
    bas = etiquette.lower()
    return next((fr for cle, fr in TRADUCTIONS if cle in bas), etiquette.replace("___", " : ").replace("_", " "))


def _classifieur():
    global _pipe
    with _verrou:
        if _pipe is None:
            try:
                from transformers import pipeline
                _pipe = pipeline("image-classification", model=settings.maladie_modele, device=-1)
            except Exception as e:
                raise ModeleIndisponible(f"Modèle de maladies indisponible ({type(e).__name__})")
    return _pipe


def reconnaitre(images, culture: str) -> list[Prediction]:
    """Les 2 maladies les plus probables pour cette culture (moyenne sur les photos)."""
    if not culture_connue(culture) or not images:
        return []
    plante = PLANTES[culture]
    pipe = _classifieur()
    # Il faut au moins 2 classes pour cette plante (ex. malade / saine) : avec une seule classe
    # (l'oranger de PlantVillage n'a que le Huanglongbing), le score serait toujours 100 %.
    config = getattr(getattr(pipe, "model", None), "config", None)
    if config is not None:
        etiquettes = [e for e in config.id2label.values() if plante in e.lower()]
        if len(etiquettes) < 2:
            return []
    totaux: dict[str, float] = {}
    for image in images:
        scores = pipe(image.convert("RGB"), top_k=None)   # toutes les classes
        # on ne garde que les classes de la bonne plante, puis on renormalise
        de_la_plante = [s for s in scores if plante in s["label"].lower()]
        somme = sum(s["score"] for s in de_la_plante) or 1
        for s in de_la_plante:
            totaux[s["label"]] = totaux.get(s["label"], 0) + s["score"] / somme / len(images)
    meilleurs = sorted(totaux.items(), key=lambda kv: kv[1], reverse=True)[:2]
    return [Prediction(traduire(e), e, round(p, 3)) for e, p in meilleurs]

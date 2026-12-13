"""F3 : l'agent lit la question pour décider si l'outil météo est utile.

Le cahier des charges demande que l'agent « appelle seulement les outils utiles ».
- historique et base de connaissances : toujours (rapides, et chaque conseil doit citer une source) ;
- maladie : dès qu'il y a une photo d'une culture connue, ou des données météo (risques) ;
- météo : seulement si la question parle de traitement, d'irrigation, de temps qu'il fait, de moment,
  ou d'un problème sanitaire (le risque de maladie dépend de la pluie et de l'humidité).
Une question de connaissance pure (« quelle distance entre les oliviers ? ») n'appelle pas Open-Meteo.
Mots en français, en arabe et en tunisien écrit en lettres latines (3 = ع, 7 = ح, 9 = ق, 5 = خ).
"""
import re
import unicodedata

# Temps qu'il fait, moment, traitement, irrigation
_METEO = (
    "meteo", "temps qu", "climat", "pluie", "pleu", "orage", "grele", "chaleur", "chaud", "canicule", "froid", "gel",
    "vent", "humid", "secheresse", "sec", "aujourd", "demain", "semaine", "week", "prochains jours", "quand",
    "moment", "maintenant", "attendre", "traiter", "traitement", "pulveris", "asperg", "epandre", "epandage",
    "arros", "irrig", "goutte a goutte", "eau",
    "طقس", "مطر", "أمطار", "امطار", "حرارة", "برد", "صقيع", "رياح", "ريح", "رطوبة", "جفاف", "اليوم", "غدا",
    "الأسبوع", "الاسبوع", "متى", "وقت", "الآن", "رش", "مداواة", "علاج", "سقي", "الري", "ماء",
    "chta", "matar", "s5ana", "skhana", "bard", "ri7", "lyoum", "lyouma", "ghodwa", "ghadwa", "jem3a", "w9tech",
    "wa9tech", "nrach", "rach", "nesqi", "sqi", "dwa", "na3mel",
)
# Problème sanitaire : maladie, ravageur, carence, symptôme
_SANITAIRE = (
    "tache", "malad", "champignon", "fong", "mildiou", "rouille", "oidium", "pourri", "jaun", "fletri", "seche",
    "insecte", "ravageur", "puceron", "cochenille", "mouche", "chenille", "acarien", "symptom", "attaque", "infect",
    "brul", "carence", "piqur", "galerie", "larve", "trous", "pustule", "gomme", "ecorce", "depot", "toile", "oeil de paon", "tavelure", "septoriose", "bayoud", "noir",
    "مرض", "امراض", "صفر", "يبس", "أمراض", "بقع", "فطر", "اصفر", "صفراء", "يابس", "ذبول", "حشر", "آفة", "آفات", "ذباب", "سوس",
    "عنكبوت", "تعفن", "نقص",
    "mrodh", "sfar", "sfaret", "ybes", "7chra", "hachra", "tbe9a", "nmel", "dbeb", "mrid",
)


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation -> espaces (les lettres arabes sont gardées telles quelles)."""
    texte = unicodedata.normalize("NFKD", (texte or "").lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c) or "\u0600" <= c <= "\u06ff")
    return " " + re.sub(r"[^\w\u0600-\u06ff]+", " ", texte).strip() + " "


def _contient(texte: str, mots: tuple[str, ...]) -> bool:
    """Mot latin : doit commencer un mot (« eau » oui, « beaucoup » non).
    Mot arabe : début de mot, avec les préfixes collés possibles (و، ف، ب، ل + ال, ou أ، ن، ي، ت des verbes :
    « أرش », « والمطر »), mais « إرشاد » ne compte pas pour « رش »."""
    for mot in mots:
        m = _normaliser(mot).strip()
        if not m:
            continue
        if re.search(r"[\u0600-\u06ff]", m):
            if re.search(r" [وفبلك]?(?:ال|[أانيت])?" + re.escape(m), texte):
                return True
        elif " " + m in texte:
            return True
    return False


def question_sanitaire(question: str) -> bool:
    return _contient(_normaliser(question), _SANITAIRE)


def besoin_meteo(question: str, avec_photo: bool = False) -> bool:
    """Vrai si la météo de la parcelle aide à répondre à cette question."""
    texte = _normaliser(question)
    return avec_photo or _contient(texte, _METEO) or _contient(texte, _SANITAIRE)

"""Langue de la question (cahier des charges F4) : français, arabe, ou dialecte
tunisien écrit en lettres latines (« arabizi » : « 3lech wra9 zitouna sfaret ? »)."""
import re

_ARABE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LETTRE = re.compile(r"[^\W\d_]")
_MOT = re.compile(r"[a-z0-9']+")
# Chiffres utilisés comme lettres en arabizi : 3 = ع, 7 = ح, 9 = ق, 5 = خ, 2 = ء, 8 = غ
_MOT_CHIFFRE = re.compile(r"^(?=.*[a-z])(?=.*[235789])[a-z235789']+$")

# Mots très courants du dialecte tunisien écrit en lettres latines
MOTS_TUNISIENS = {
    "chnowa", "chnoua", "chniya", "chnia", "3lech", "alech", "3leh", "kifech", "kifeh", "kifach",
    "barcha", "barsha", "mta3", "mte3", "fama", "famma", "nheb", "n7eb", "n7ebb", "nhebb",
    "zitouna", "zitoun", "zitoune", "zaytoun", "chajra", "sjar", "wra9", "war9a", "sfar", "sfaret",
    "3andi", "andi", "mochkla", "mouchkla", "behi", "bech", "9adech", "qadech", "wa9tech",
    "chbih", "ena", "inti", "houwa", "hiya", "lyoum", "ghodwa", "tawa", "taw", "mouch", "ma3adech",
    "nakhdem", "na3mel", "n3ml", "ndir", "nrach", "nsa9i", "s9aya", "ma", "chwaya", "9a3da", "fil",
}


def est_arabizi(texte: str) -> bool:
    """Vrai si le texte ressemble à du tunisien écrit en lettres latines."""
    if _ARABE.search(texte):
        return False
    mots = _MOT.findall(texte.lower())
    if not mots:
        return False
    avec_chiffre = sum(1 for m in mots if _MOT_CHIFFRE.match(m))
    tunisiens = sum(1 for m in mots if m in MOTS_TUNISIENS)
    return avec_chiffre >= 1 and (avec_chiffre + tunisiens) >= 2 or tunisiens >= 3


def detecter_langue(texte: str) -> str:
    """'ar' pour l'arabe et le tunisien en lettres latines, sinon 'fr'."""
    if est_arabizi(texte):
        return "ar"
    lettres = _LETTRE.findall(texte)
    if not lettres:
        return "fr"
    nb_arabe = sum(1 for c in lettres if _ARABE.match(c))
    return "ar" if nb_arabe / len(lettres) >= 0.5 else "fr"


# Translittération APPROXIMATIVE arabizi -> lettres arabes (aide le modèle à comprendre)
_GROUPES = [("ch", "ش"), ("sh", "ش"), ("gh", "غ"), ("kh", "خ"), ("th", "ث"), ("dh", "ذ"), ("ou", "و"), ("oo", "و")]
_LETTRES = {
    "3": "ع", "7": "ح", "9": "ق", "5": "خ", "2": "ء", "8": "غ",
    "a": "ا", "b": "ب", "t": "ت", "j": "ج", "d": "د", "r": "ر", "z": "ز", "s": "س", "f": "ف", "q": "ق",
    "k": "ك", "l": "ل", "m": "م", "n": "ن", "h": "ه", "w": "و", "y": "ي", "i": "ي", "o": "و", "u": "و",
    "g": "ڨ", "p": "ب", "v": "ف", "c": "ك", "x": "كس", "e": "",
}


def arabizi_vers_arabe(texte: str) -> str:
    """« 3lech wra9 zitouna » -> « علاش وراق زيتونا » (approximatif : voyelles courtes devinées)."""
    sortie = []
    for mot in texte.lower().split():
        lettres, i = [], 0
        while i < len(mot):
            groupe = next((ar for lat, ar in _GROUPES if mot.startswith(lat, i)), None)
            if groupe:
                lettres.append(groupe)
                i += 2
                continue
            c = mot[i]
            lettres.append(_LETTRES.get(c, c if not c.isalpha() else ""))
            i += 1
        sortie.append("".join(lettres))
    return " ".join(sortie)

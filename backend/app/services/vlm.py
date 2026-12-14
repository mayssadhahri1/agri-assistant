"""Réponse de l'assistant avec un modèle vision-langage (VLM) servi par Ollama (F1).

Le backend envoie à Ollama la question, les photos et le contexte de la parcelle.
Le modèle répond en JSON (diagnostic, confiance, causes, actions...) et on en fait
un texte clair, dans la langue de la question (fr ou ar).

Ollama doit tourner sur le PC : https://ollama.com puis `ollama pull qwen3-vl:2b-instruct`.
F2 : des extraits de documents agricoles (RAG) peuvent être ajoutés à la question.
"""
import base64
import hashlib
import io
import json
import re
import time
from typing import Callable
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from PIL import Image

from ..config import settings

# Format de réponse imposé au modèle (Ollama « structured outputs »)
SCHEMA_REPONSE = {
    "type": "object",
    "properties": {
        "observations": {"type": "string"},
        "diagnostic": {"type": "string"},
        "confiance": {"type": "number"},
        "causes": {"type": "array", "items": {"type": "string"}},
        "actions": {"type": "array", "items": {"type": "string"}},
        "contacter_expert": {"type": "string"},
        "questions_complementaires": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["diagnostic", "confiance", "causes", "actions"],
}

CONSIGNES = {
    "fr": (
        "Tu es un ingénieur agronome tunisien qui aide des agriculteurs. "
        "Réponds en FRANÇAIS simple, avec des phrases courtes. "
        "Regarde bien les photos (taches, couleur, déformation, insectes) avant de répondre. "
        "Si tu n'es pas sûr, dis-le : mets une confiance basse et pose des questions complémentaires. "
        "N'invente rien. Ne donne pas de dose précise de pesticide : renvoie vers un technicien agricole."
    ),
    "ar": (
        "أنت مهندس فلاحي تونسي تساعد الفلاحين. "
        "أجب باللغة العربية البسيطة وبجمل قصيرة. "
        "انظر جيداً إلى الصور (البقع، اللون، التشوه، الحشرات) قبل الإجابة. "
        "إذا لم تكن متأكداً، قل ذلك: ضع ثقة منخفضة واطرح أسئلة إضافية. "
        "لا تخترع معلومات. لا تعطِ جرعة دقيقة للمبيدات: انصح بمراجعة تقني فلاحي."
    ),
}

FORMAT_JSON = (
    "Réponds uniquement avec un objet JSON : observations (ce que tu vois sur les photos), "
    "diagnostic (problème le plus probable, en quelques mots), confiance (nombre entre 0 et 1), "
    "causes (liste), actions (liste de conseils concrets), contacter_expert (quand appeler un expert), "
    "questions_complementaires (liste, vide si tu es sûr). Le texte des valeurs est dans la langue demandée."
)

# Question sans photo : le modèle ne doit pas parler d'une photo qu'il n'a pas, et une question de
# connaissance (taille, irrigation, calendrier) n'est pas forcément un « problème » à diagnostiquer.
SANS_PHOTO = {
    "fr": ("AUCUNE photo n'est jointe : ne parle jamais de photo ou d'image. Réponds à partir de la question, "
           "du contexte et des extraits. Observations = ce que décrit l'agriculteur. Si la question ne décrit pas "
           "un problème (taille, irrigation, semis, récolte...), mets dans diagnostic la réponse courte à la question."),
    "ar": ("لا توجد أي صورة مرفقة: لا تتحدث أبداً عن صورة. أجب انطلاقاً من السؤال والسياق والمقتطفات. "
           "الملاحظات = ما يصفه الفلاح. إذا لم يصف السؤال مشكلة (تقليم، ري، زراعة، جني...)، "
           "ضع في التشخيص الجواب القصير عن السؤال."),
}

TITRES = {
    "fr": {"obs": "Ce que je vois", "diag": "Diagnostic probable", "conf": "confiance",
           "causes": "Causes possibles", "actions": "Ce que je conseille",
           "expert": "Quand contacter un expert", "questions": "Pour mieux vous aider",
           "doute": "Je ne suis pas sûr de ce diagnostic : un expert va vérifier la réponse.",
           "sources": "Documents consultés", "page": "page"},
    "ar": {"obs": "ما ألاحظه", "diag": "التشخيص المرجح", "conf": "درجة الثقة",
           "causes": "الأسباب المحتملة", "actions": "نصائحي",
           "expert": "متى تتصل بخبير", "questions": "لمساعدتك أكثر",
           "doute": "لست متأكداً من هذا التشخيص: سيتحقق خبير من الإجابة.",
           "sources": "الوثائق المرجعية", "page": "صفحة"},
}


# F2 : comment le modèle doit utiliser les extraits de documents
CONSIGNE_DOCUMENTS = {
    "fr": "Extraits de documents agricoles. Utilise-les s'ils répondent à la question, "
          "sinon ignore-les. Ne cite rien qui n'y est pas :",
    "ar": "مقتطفات من وثائق فلاحية. استعملها إذا كانت تجيب عن السؤال، وإلا تجاهلها. "
          "لا تنسب إليها ما ليس فيها:",
}
TAILLE_EXTRAIT = 600   # caractères par extrait envoyé au modèle (temps de réponse sur CPU)


class VLMIndisponible(Exception):
    """Ollama ne répond pas, ou le modèle n'est pas installé."""


@dataclass
class ReponseVLM:
    contenu: str                      # texte affiché à l'agriculteur
    diagnostic: str | None
    confiance: float | None
    temps_ms: int
    details: dict = field(default_factory=dict)
    depuis_cache: bool = False        # étape 15 : réponse déjà calculée pour exactement la même demande


# ---------------------------------------------------------------- appels HTTP
def _post(chemin: str, donnees: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        settings.ollama_url.rstrip("/") + chemin,
        data=json.dumps(donnees).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        if e.code == 404:
            raise VLMIndisponible(f"Modèle « {settings.vlm_modele} » absent : lancez ollama pull {settings.vlm_modele}")
        raise VLMIndisponible(f"Erreur Ollama {e.code} : {detail}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise VLMIndisponible(f"Ollama ne répond pas sur {settings.ollama_url} ({e}). Lancez l'application Ollama.")


def _post_flux(chemin: str, donnees: dict, timeout: float, progression: Callable[[int], None]) -> dict:
    """Étape 15 : même appel, mais Ollama envoie la réponse morceau par morceau (stream).
    progression(nb_jetons) est appelée pendant la génération (pour l'application)."""
    req = urllib.request.Request(
        settings.ollama_url.rstrip("/") + chemin,
        data=json.dumps({**donnees, "stream": True}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    contenu, jetons, final = [], 0, {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for ligne in r:
                if not ligne.strip():
                    continue
                morceau = json.loads(ligne)
                if morceau.get("error"):
                    raise VLMIndisponible(f"Erreur Ollama : {morceau['error']}")
                contenu.append((morceau.get("message") or {}).get("content", ""))
                jetons += 1
                if jetons % 10 == 0:
                    progression(jetons)
                if morceau.get("done"):
                    final = morceau
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise VLMIndisponible(f"Modèle « {settings.vlm_modele} » absent : lancez ollama pull {settings.vlm_modele}")
        raise VLMIndisponible(f"Erreur Ollama {e.code}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise VLMIndisponible(f"Ollama ne répond pas sur {settings.ollama_url} ({e}). Lancez l'application Ollama.")
    progression(jetons)
    final["message"] = {"role": "assistant", "content": "".join(contenu)}
    return final


def prechauffer() -> bool:
    """Étape 15 : charge le modèle dans Ollama au démarrage (la 1re question n'attend plus le chargement)."""
    try:
        _post("/api/generate", {"model": settings.vlm_modele, "prompt": "", "keep_alive": settings.vlm_keep_alive},
              timeout=settings.vlm_timeout_s)
        return True
    except Exception:
        return False


def etat_ollama() -> dict:
    """Pour GET /assistant/etat : Ollama tourne-t-il et le modèle est-il installé ?"""
    try:
        with urllib.request.urlopen(settings.ollama_url.rstrip("/") + "/api/tags", timeout=5) as r:
            modeles = [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return {"ollama": False, "modele": settings.vlm_modele, "modele_installe": False, "modeles": []}
    installe = any(m == settings.vlm_modele or m.split(":")[0] == settings.vlm_modele for m in modeles)
    return {"ollama": True, "modele": settings.vlm_modele, "modele_installe": installe, "modeles": modeles}


# ---------------------------------------------------------------- préparation
def image_en_base64(image: Image.Image, cote_max: int = 1024) -> str:
    """Réduit la photo (plus rapide pour le modèle) et la convertit en base64 JPEG."""
    img = image.convert("RGB")
    img.thumbnail((cote_max, cote_max))
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG", quality=85)
    return base64.b64encode(tampon.getvalue()).decode()


def _contexte(parcelle, photos_floues: list[str]) -> str:
    lignes = []
    if parcelle is not None:
        lignes.append(f"Culture : {parcelle.culture}")
        if parcelle.surface_ha:
            lignes.append(f"Surface : {parcelle.surface_ha} ha")
        if parcelle.date_plantation:
            lignes.append(f"Plantée le : {parcelle.date_plantation}")
    if photos_floues:
        lignes.append("Photos de mauvaise qualité (à interpréter avec prudence) : " + ", ".join(photos_floues))
    return "\n".join(lignes)


def _documents(passages, langue: str) -> str:
    if not passages:
        return ""
    lignes = [CONSIGNE_DOCUMENTS.get(langue, CONSIGNE_DOCUMENTS["fr"])]
    for i, p in enumerate(passages, start=1):
        page = f", page {p.page}" if p.page else ""
        lignes.append(f"[{i}] ({p.source}{page}) {p.extrait[:TAILLE_EXTRAIT]}")
    return "\n".join(lignes)


def ligne_sources(passages, langue: str) -> str:
    """Documents consultés, ajoutés à la fin de la réponse : une ligne par document et par page,
    avec les numéros [1], [2]… que le modèle peut citer dans ses conseils."""
    if not passages:
        return ""
    t = TITRES.get(langue, TITRES["fr"])
    groupes: dict[str, list[int]] = {}
    for i, p in enumerate(passages, start=1):
        nom = p.source + (f" ({t['page']} {p.page})" if p.page else "")
        groupes.setdefault(nom, []).append(i)
    lignes = ["".join(f"[{i}]" for i in numeros) + f" {nom}" for nom, numeros in groupes.items()]
    return t["sources"] + " :\n" + "\n".join(lignes)


# ---------------------------------------------------------------- mise en forme
def _sans_repetition(texte: str) -> str:
    """Supprime les phrases répétées dans un texte (« Conseil : ... Conseil : ... » en boucle)."""
    phrases = re.split(r"(?<=[.!?؟])\s+", str(texte or "").strip())
    vues, gardees = set(), []
    for ph in phrases:
        cle = ph.strip().lower()
        if cle and cle not in vues:
            vues.add(cle)
            gardees.append(ph.strip())
    return " ".join(gardees)


def _liste(valeur) -> list[str]:
    if isinstance(valeur, list):
        # sans doublons : un petit modèle répète parfois la même ligne plusieurs fois
        vus, sortie = set(), []
        for v in valeur:
            texte = _sans_repetition(v)
            if texte and texte.lower() not in vus:
                vus.add(texte.lower())
                sortie.append(texte)
        return sortie
    if isinstance(valeur, str) and valeur.strip():
        return [valeur.strip()]
    return []


def _confiance(valeur) -> float | None:
    try:
        c = float(valeur)
    except (TypeError, ValueError):
        return None
    if c > 1:            # le modèle répond parfois 85 au lieu de 0.85
        c = c / 100
    return round(min(max(c, 0.0), 1.0), 2)


def lire_json(brut: str) -> dict | None:
    """Lit la réponse JSON du modèle. Si elle a été coupée (limite VLM_MAX_MOTS atteinte), on la répare :
    on ferme le texte, les listes et les accolades restés ouverts, pour garder tout ce qui a été écrit
    au lieu d'afficher du JSON brut à l'agriculteur."""
    try:
        donnees = json.loads(brut)
        return donnees if isinstance(donnees, dict) else None
    except ValueError:
        pass
    debut = brut.find("{")
    if debut < 0:
        return None
    texte = brut[debut:]
    for fin in range(len(texte), max(len(texte) - 400, 0), -1):   # on recule si la coupure tombe mal
        morceau, pile, dans_texte, echappe = texte[:fin], [], False, False
        for c in morceau:
            if dans_texte:
                if echappe:
                    echappe = False
                elif c == "\\":
                    echappe = True
                elif c == '"':
                    dans_texte = False
            elif c == '"':
                dans_texte = True
            elif c in "{[":
                pile.append("}" if c == "{" else "]")
            elif c in "}]" and pile:
                pile.pop()
        reparation = morceau + ('"' if dans_texte else "")
        reparation = reparation.rstrip().rstrip(",").rstrip(":")
        try:
            donnees = json.loads(reparation + "".join(reversed(pile)))
            if isinstance(donnees, dict) and donnees:
                return donnees
        except ValueError:
            continue
    return None


def mettre_en_forme(donnees: dict, langue: str) -> tuple[str, str | None, float | None]:
    """JSON du modèle -> (texte pour l'agriculteur, diagnostic, confiance)."""
    t = TITRES.get(langue, TITRES["fr"])
    diagnostic = _sans_repetition(donnees.get("diagnostic") or "") or None
    confiance = _confiance(donnees.get("confiance"))
    parties = []
    if donnees.get("observations"):
        parties.append(f"{t['obs']} : {_sans_repetition(donnees['observations'])}")
    if diagnostic:
        pourcent = f" ({t['conf']} {round(confiance * 100)} %)" if confiance is not None else ""
        parties.append(f"{t['diag']} : {diagnostic}{pourcent}")
    for cle, titre in (("causes", t["causes"]), ("actions", t["actions"])):
        elements = _liste(donnees.get(cle))
        if elements:
            parties.append(titre + " :\n" + "\n".join(f"- {e}" for e in elements))
    if donnees.get("contacter_expert"):
        parties.append(f"{t['expert']} : {_sans_repetition(donnees['contacter_expert'])}")
    questions = _liste(donnees.get("questions_complementaires"))
    if confiance is not None and confiance < settings.seuil_confiance:
        parties.append(t["doute"])
    if questions:
        parties.append(t["questions"] + " :\n" + "\n".join(f"- {q}" for q in questions))
    return "\n\n".join(parties), (diagnostic[:200] if diagnostic else None), confiance


# ---------------------------------------------------------------- appel principal
_cache = None


def cache_reponses():
    global _cache
    if _cache is None:
        from .cache import CacheTTL
        _cache = CacheTTL(settings.cache_ttl_s, settings.cache_max)
    return _cache


def repondre(question: str, langue: str, images: list[Image.Image], parcelle=None,
             photos_floues: list[str] | None = None, passages=None, infos_agent: str = "",
             progression: Callable[[int], None] | None = None) -> ReponseVLM:
    """Envoie la question, les photos et les extraits de documents (F2) au VLM
    et renvoie la réponse mise en forme."""
    passages = passages or []
    contexte = _contexte(parcelle, photos_floues or [])
    documents = _documents(passages, langue)
    if infos_agent:  # F3 : météo, risques de maladies, historique trouvés par l'agent
        contexte = (contexte + "\n" if contexte else "") + infos_agent
    texte = (f"Contexte de la parcelle :\n{contexte}\n\n" if contexte else "") \
        + (f"{documents}\n\n" if documents else "") + f"Question : {question}"
    message_user = {"role": "user", "content": texte}
    if images:
        message_user["images"] = [image_en_base64(img) for img in images]

    demande = {
        "model": settings.vlm_modele,
        "messages": [
            {"role": "system", "content": CONSIGNES.get(langue, CONSIGNES["fr"]) + "\n" + FORMAT_JSON
             + ("" if images else "\n" + SANS_PHOTO.get(langue, SANS_PHOTO["fr"]))},
            message_user,
        ],
        "format": SCHEMA_REPONSE,
        "stream": False,
        "think": False,   # pas de « réflexion » cachée : sur CPU elle prend plusieurs minutes
        "keep_alive": settings.vlm_keep_alive,   # étape 15 : le modèle reste chargé entre deux questions
        # num_predict limite la longueur de la réponse (temps de réponse maîtrisé sur CPU)
        # repeat_penalty : évite qu'un petit modèle répète la même phrase en boucle
        "options": {"temperature": 0.2, "num_predict": settings.vlm_max_mots, "repeat_penalty": 1.15},
    }

    # Étape 15 : exactement la même demande (texte, contexte, photos) -> réponse déjà calculée
    cle = hashlib.sha256(json.dumps(demande, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if settings.cache_actif:
        deja = cache_reponses().lire(cle)
        if deja is not None:
            return ReponseVLM(contenu=deja.contenu, diagnostic=deja.diagnostic, confiance=deja.confiance,
                              temps_ms=0, details=deja.details, depuis_cache=True)

    debut = time.perf_counter()
    if progression is not None:
        resultat = _post_flux("/api/chat", demande, settings.vlm_timeout_s, progression)
    else:
        resultat = _post("/api/chat", demande, timeout=settings.vlm_timeout_s)
    temps_ms = int((time.perf_counter() - debut) * 1000)

    brut = (resultat.get("message") or {}).get("content", "").strip()
    donnees = lire_json(brut)
    if donnees is None:
        # Le modèle n'a pas respecté le JSON : on garde son texte tel quel
        return ReponseVLM(contenu=brut or "…", diagnostic=None, confiance=None, temps_ms=temps_ms)

    contenu, diagnostic, confiance = mettre_en_forme(donnees, langue)
    sources = ligne_sources(passages, langue)
    if contenu and sources:
        contenu += "\n\n" + sources
    reponse = ReponseVLM(contenu=contenu or brut, diagnostic=diagnostic, confiance=confiance,
                         temps_ms=temps_ms, details=donnees)
    if settings.cache_actif:
        cache_reponses().ecrire(cle, reponse)
    return reponse

"""F4 : la voix.

- Entrée vocale : faster-whisper (Whisper d'OpenAI, version rapide sur CPU), en local.
  Le modèle (WHISPER_MODELE, « small » ≈ 0,5 Go) est téléchargé au 1er usage (dans HF_HOME).
- Lecture vocale : edge-tts (voix Microsoft Edge, dont des voix TUNISIENNES ar-TN).
  Il faut internet ; si ça ne marche pas, l'assistant reste utilisable à l'écrit.
"""
import asyncio
import logging
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from ..config import settings

log = logging.getLogger("uvicorn.error")
# Fichiers audio temporaires à côté des photos (sur D:, pas dans le dossier temporaire de C:)
DOSSIER_TMP = Path(__file__).resolve().parents[2] / "uploads" / "tmp"

EXTENSIONS_AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus", ".webm", ".aac", ".flac", ".mp4"}
MAX_AUDIO_OCTETS = 10 * 1024 * 1024   # 10 Mo (environ 10 minutes en mp3)


class VoixIndisponible(Exception):
    """Bibliothèque absente, modèle impossible à charger, ou pas d'internet (lecture vocale)."""


class AudioInvalide(Exception):
    """Fichier audio illisible, vide ou sans parole."""


@dataclass
class Transcription:
    texte: str
    langue: str          # langue détectée par Whisper (fr, ar…)
    duree_s: float       # durée de l'enregistrement
    temps_ms: int        # temps de transcription


_whisper = None


def _modele_whisper():
    """Charge Whisper une seule fois (le 1er appel est lent : téléchargement + chargement)."""
    global _whisper
    if _whisper is None:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise VoixIndisponible("faster-whisper n'est pas installé : pip install -r requirements.txt")
        try:
            _whisper = WhisperModel(settings.whisper_modele, device="cpu", compute_type="int8")
        except Exception as e:
            raise VoixIndisponible(f"Modèle Whisper « {settings.whisper_modele} » impossible à charger : {e}")
    return _whisper


def voix_installee() -> tuple[bool, bool]:
    """(entrée vocale possible ?, lecture vocale possible ?) — sans charger les modèles."""
    import importlib.util
    return (importlib.util.find_spec("faster_whisper") is not None,
            importlib.util.find_spec("edge_tts") is not None)


def decoder_audio(chemin: str):
    """Fichier audio -> son mono 16 kHz (tableau numpy float32), le format attendu par Whisper.

    On décode nous-mêmes avec PyAV : la fonction de faster-whisper utilise une option
    (metadata_errors) qui n'existe plus dans les versions récentes de PyAV.
    """
    import av
    import numpy as np

    reechantillonneur = av.AudioResampler(format="s16", layout="mono", rate=16000)
    morceaux = []
    with av.open(chemin, mode="r") as conteneur:
        if not conteneur.streams.audio:
            raise AudioInvalide("Le fichier ne contient pas de son")
        for trame in conteneur.decode(conteneur.streams.audio[0]):
            for t in reechantillonneur.resample(trame):
                morceaux.append(t.to_ndarray().reshape(-1))
        for t in reechantillonneur.resample(None):  # vide la fin du tampon
            morceaux.append(t.to_ndarray().reshape(-1))
    if not morceaux:
        raise AudioInvalide("Fichier audio vide")
    return np.concatenate(morceaux).astype(np.float32) / 32768.0


def transcrire(octets: bytes) -> Transcription:
    """Enregistrement audio -> texte. Whisper reconnaît la langue (français ou arabe/tunisien)."""
    if not octets:
        raise AudioInvalide("Fichier audio vide")
    modele = _modele_whisper()
    debut = time.perf_counter()
    DOSSIER_TMP.mkdir(parents=True, exist_ok=True)
    # Whisper lit l'audio depuis un fichier (plus fiable qu'un objet en mémoire avec PyAV)
    with tempfile.NamedTemporaryFile(suffix=".audio", dir=DOSSIER_TMP, delete=False) as f:
        f.write(octets)
        chemin = f.name

    def lancer(langue=None, vad=True):
        segments, info = modele.transcribe(son, language=langue, beam_size=1, vad_filter=vad)
        return " ".join(s.text.strip() for s in segments).strip(), info

    try:
        son = decoder_audio(chemin)
        try:
            texte, info = lancer()
        except Exception:
            # Le filtre de silence (VAD) peut échouer selon les versions : 2e essai sans lui
            log.exception("Whisper avec filtre de silence : erreur, nouvel essai sans")
            texte, info = lancer(vad=False)
        if info.language not in ("fr", "ar"):
            # Le tunisien est parfois pris pour une autre langue : on force l'arabe
            texte, info = lancer("ar", vad=False)
    except (VoixIndisponible, AudioInvalide):
        raise
    except Exception as e:
        log.exception("Transcription impossible")
        raise AudioInvalide(f"Audio illisible ({type(e).__name__} : {str(e)[:200]})")
    finally:
        Path(chemin).unlink(missing_ok=True)
    if not texte:
        raise AudioInvalide("Aucune parole reconnue dans l'enregistrement")
    return Transcription(texte=texte, langue=info.language, duree_s=round(info.duration, 1),
                         temps_ms=int((time.perf_counter() - debut) * 1000))


def texte_a_lire(contenu: str) -> str:
    """Prépare la réponse pour la lecture : sans la liste des documents ni les [1], [2]…"""
    for titre in ("Documents consultés", "الوثائق المرجعية"):
        contenu = contenu.split("\n\n" + titre)[0]
    contenu = re.sub(r"\s*\[\d+\]", "", contenu)
    contenu = re.sub(r"^- ", "", contenu, flags=re.MULTILINE)   # puces -> phrases
    contenu = re.sub(r"\n+", ". ", contenu)
    contenu = re.sub(r"\s*\.\s*\.+", ".", contenu).replace(":.", ":")
    return contenu.strip()[:3000]


def synthetiser(texte: str, langue: str) -> bytes:
    """Texte -> mp3 avec une voix française ou tunisienne (edge-tts)."""
    try:
        import edge_tts
    except ImportError:
        raise VoixIndisponible("edge-tts n'est pas installé : pip install -r requirements.txt")
    voix = settings.tts_voix_ar if langue == "ar" else settings.tts_voix_fr

    async def lire() -> bytes:
        audio = bytearray()
        async for morceau in edge_tts.Communicate(texte, voix).stream():
            if morceau["type"] == "audio":
                audio += morceau["data"]
        return bytes(audio)

    try:
        audio = asyncio.run(lire())   # appelé dans un thread (run_in_threadpool) : pas de boucle déjà ouverte
    except Exception as e:
        raise VoixIndisponible(f"Lecture vocale indisponible ({type(e).__name__}) : vérifiez internet")
    if not audio:
        raise VoixIndisponible("Lecture vocale : aucun son reçu")
    return audio

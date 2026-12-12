"""Faux Whisper : renvoie une phrase selon la durée de l'enregistrement (son décodé par PyAV)."""
from types import SimpleNamespace


class _Segment:
    def __init__(self, texte):
        self.text = texte


class WhisperModel:
    def __init__(self, *args, **kwargs):
        pass

    def transcribe(self, son, language=None, **kwargs):
        duree = len(son) / 16000
        if duree < 0.5:                       # silence très court : rien de reconnu
            return iter([]), SimpleNamespace(language="fr", duration=duree)
        if duree > 2.5:                       # enregistrement long : tunisien
            if language is None:              # d'abord pris pour une autre langue...
                return iter([_Segment("chi haja")]), SimpleNamespace(language="fa", duration=duree)
            return iter([_Segment("علاش أوراق الزيتونة صفرت؟")]), SimpleNamespace(language="ar", duration=duree)
        return (iter([_Segment("Pourquoi les feuilles"), _Segment("de mon olivier jaunissent ?")]),
                SimpleNamespace(language="fr", duration=duree))

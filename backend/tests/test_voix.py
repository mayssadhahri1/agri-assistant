"""La voix (F4) : question parlée (Whisper) et réponse lue (TTS)."""
import io
import math
import struct
import wave

from .conftest import conversation, poser


def enregistrement(secondes: float) -> bytes:
    """Un vrai fichier WAV (son de 440 Hz) décodé ensuite par PyAV."""
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000)))
                               for i in range(int(16000 * secondes))))
    return tampon.getvalue()


def parler(client, en_tetes, cid, son, nom="question.wav"):
    return client.post(f"/conversations/{cid}/messages/vocal", files=[("audio", (nom, son, "audio/wav"))],
                       headers=en_tetes)


def test_question_vocale_en_francais(client, agriculteur):
    cid = conversation(client, agriculteur, culture="olivier")
    r = parler(client, agriculteur, cid, enregistrement(1.5))
    assert r.status_code == 201
    r = r.json()
    assert r["transcription"] == "Pourquoi les feuilles de mon olivier jaunissent ?" and r["langue_audio"] == "fr"
    assert r["message"]["contenu"] == r["transcription"] and r["reponse"]["role"] == "assistant"


def test_question_vocale_en_tunisien(client, agriculteur):
    cid = conversation(client, agriculteur)
    r = parler(client, agriculteur, cid, enregistrement(3.0)).json()
    assert r["langue_audio"] == "ar" and r["reponse"]["langue"] == "ar"      # langue forcée à l'arabe


def test_audio_refuse(client, agriculteur):
    cid = conversation(client, agriculteur)
    assert parler(client, agriculteur, cid, enregistrement(0.2)).status_code == 422          # pas de parole
    assert parler(client, agriculteur, cid, b"texte", "notes.txt").status_code == 422          # pas un son
    assert parler(client, agriculteur, cid, b"n'importe quoi", "faux.mp3").status_code == 422  # illisible


def test_lecture_vocale(client, agriculteur):
    import edge_tts
    cid = conversation(client, agriculteur)
    r = poser(client, agriculteur, cid, "Pourquoi les feuilles jaunissent ?").json()
    url = f"/conversations/{cid}/messages/{r['reponse']['id']}/audio"
    mp3 = client.get(url, headers=agriculteur)
    assert mp3.status_code == 200 and mp3.headers["content-type"] == "audio/mpeg"
    assert b"fr-FR-DeniseNeural" in mp3.content
    texte_lu = edge_tts.LECTURES[-1][0]
    assert "[1]" not in texte_lu and "Documents consultés" not in texte_lu   # texte nettoyé pour la lecture
    lectures = len(edge_tts.LECTURES)
    client.get(url, headers=agriculteur)
    assert len(edge_tts.LECTURES) == lectures                                 # 2e écoute : fichier gardé
    assert client.get(f"/conversations/{cid}/messages/{r['message']['id']}/audio",
                      headers=agriculteur).status_code == 400                 # une question ne se lit pas


def test_lecture_en_voix_tunisienne(client, agriculteur):
    cid = conversation(client, agriculteur)
    r = poser(client, agriculteur, cid, "علاش أوراق الزيتونة صفرت؟").json()
    mp3 = client.get(f"/conversations/{cid}/messages/{r['reponse']['id']}/audio", headers=agriculteur)
    assert b"ar-TN-HediNeural" in mp3.content

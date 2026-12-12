"""Tests de l'étape 10 (F4) : la voix et le tunisien en lettres latines.

    python test_etape10.py http://127.0.0.1:8001

Le test fabrique une question parlée avec edge-tts (voix française), l'envoie comme un
enregistrement, et vérifie que Whisper la comprend. Il faut internet (edge-tts) et Ollama.
La 1re fois, Whisper télécharge son modèle (≈ 0,5 Go) : comptez 5 à 10 minutes.
À la fin, la réponse lue à voix haute est enregistrée dans reponse_vocale_test.mp3.
Identifiants admin : ADMIN_EMAIL / ADMIN_PASSWORD (défaut admin@agri.tn / Admin1234).
"""
import asyncio
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

from PIL import Image, ImageDraw

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
ADMIN = (os.environ.get("ADMIN_EMAIL", "admin@agri.tn"), os.environ.get("ADMIN_PASSWORD", "Admin1234"))


def call(method, path, body=None, token=None, multipart=None, timeout=300):
    headers, data = {}, None
    if body is not None:
        headers["Content-Type"], data = "application/json", json.dumps(body).encode()
    if multipart is not None:
        b = uuid.uuid4().hex
        parts = []
        for nom, valeur in multipart:
            if isinstance(valeur, tuple):
                fichier, octets = valeur
                parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{nom}"; filename="{fichier}"\r\n'
                             f"Content-Type: {'audio/mpeg' if fichier.endswith('.mp3') else 'image/jpeg'}\r\n\r\n".encode() + octets + b"\r\n")
            else:
                parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
        data = b"".join(parts) + f"--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            corps = r.read()
            if r.headers.get_content_type() == "audio/mpeg":
                return r.status, corps          # fichier mp3
            return r.status, json.loads(corps or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, None


results = []


def check(label, got, expected):
    ok = got == expected
    results.append(ok)
    print(f"[{'OK ' if ok else 'ECHEC'}] {label:<52} attendu {expected}, obtenu {got}")


def photo_feuille():
    img = Image.new("RGB", (640, 480), (110, 150, 70))
    d = ImageDraw.Draw(img)
    d.ellipse([120, 120, 520, 360], fill=(150, 170, 60))
    for x in range(160, 480, 50):
        d.ellipse([x, 200, x + 30, 230], fill=(200, 190, 50))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return buf.getvalue()


def question_parlee(texte, voix="fr-FR-DeniseNeural"):
    """Fabrique un mp3 avec edge-tts, comme si l'agriculteur avait parlé."""
    import edge_tts

    async def lire():
        audio = bytearray()
        async for m in edge_tts.Communicate(texte, voix).stream():
            if m["type"] == "audio":
                audio += m["data"]
        return bytes(audio)
    return asyncio.run(lire())


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
A = adm["access_token"]

print("--- État de la voix ---")
s, etat = call("GET", "/assistant/etat", token=A)
check("Entrée vocale installée (faster-whisper)", etat.get("voix_entree"), True)
check("Lecture vocale installée (edge-tts)", etat.get("voix_lecture"), True)
if not (etat.get("voix_entree") and etat.get("voix_lecture")):
    print("  -> pip install --no-cache-dir -r requirements.txt puis redémarrer le serveur")
    sys.exit(1)

n = int(time.time() * 1000)
email, pwd = f"voix{n}@example.com", "motdepasse1"
_, u = call("POST", "/auth/register", {"nom": "Test voix", "email": email, "password": pwd})
call("PATCH", f"/admin/users/{u['id']}/valider", token=A)
F = call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]
pid = call("POST", "/parcelles", {"nom": "Oliveraie voix", "culture": "olivier"}, F)[1]["id"]
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]

print("\n--- Question vocale en français (1re fois : 5 à 10 minutes) ---")
try:
    audio = question_parlee("Bonjour. Pourquoi les feuilles de mon olivier jaunissent ?")
except Exception as e:
    print("  Impossible de fabriquer la question parlée (internet ?) :", e)
    sys.exit(1)
debut_q = time.time()
s, r = call("POST", f"/conversations/{cid}/messages/vocal", token=F,
            multipart=[("audio", ("question.mp3", audio))], timeout=900)
check("POST /messages/vocal", s, 201)
if s != 201:
    print("  ->", r)
    sys.exit(1)
print(f"  Whisper a compris : « {r['transcription']} » ({r['langue_audio']}) — {time.time() - debut_q:.0f} s en tout")
check("  langue reconnue : français", r["langue_audio"], "fr")
check("  le mot « olivier » est reconnu", "olivier" in r["transcription"].lower(), True)
check("  la question enregistrée = la transcription", r["message"]["contenu"], r["transcription"])
rep = r.get("reponse")
if not rep:
    print("  Pas de réponse :", r.get("assistant_erreur"), "-> démarrez Ollama.")
    sys.exit(1)
check("  l'assistant répond", rep["role"], "assistant")

print("\n--- Écouter la réponse ---")
s, mp3 = call("GET", f"/conversations/{cid}/messages/{rep['id']}/audio", token=F, timeout=120)
check("GET /messages/{id}/audio", s, 200)
if s == 200:
    check("  c'est bien un mp3", isinstance(mp3, bytes) and len(mp3) > 1000, True)
    with open("reponse_vocale_test.mp3", "wb") as f:
        f.write(mp3)
    print(f"  {len(mp3) // 1024} Ko -> écoutez backend/reponse_vocale_test.mp3")
check("Lire une question (pas une réponse) refusé",
      call("GET", f"/conversations/{cid}/messages/{r['message']['id']}/audio", token=F)[0], 400)
check("Format audio refusé (.txt)",
      call("POST", f"/conversations/{cid}/messages/vocal", token=F, multipart=[("audio", ("q.txt", b"abc"))])[0], 422)

print("\n--- Tunisien écrit en lettres latines (1 à 3 minutes) ---")
s, r2 = call("POST", f"/conversations/{cid}/messages", token=F,
             multipart=[("question", "3lech wra9 zitouna sfaret ? chnowa na3mel ?")])
check("POST question en arabizi", s, 201)
check("  reconnue comme tunisien en lettres latines", r2["tunisien_latin"], True)
check("  réponse en arabe", (r2.get("reponse") or {}).get("langue"), "ar")
if r2.get("reponse"):
    print("  Réponse :\n   " + r2["reponse"]["contenu"][:600].replace("\n", "\n   "))

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

"""Tests de l'étape 6 : réponse de l'assistant (VLM via Ollama).

    python test_etape6.py http://127.0.0.1:8001

Marche avec le vrai Ollama ou avec faux_ollama.py. Si Ollama est arrêté, le script
vérifie que la question est quand même enregistrée avec un message d'erreur clair.
Identifiants admin : ADMIN_EMAIL / ADMIN_PASSWORD (défaut admin@agri.tn / Admin1234).
"""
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
                             f"Content-Type: image/jpeg\r\n\r\n".encode() + octets + b"\r\n")
            else:
                parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
        data = b"".join(parts) + f"--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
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


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
n = int(time.time() * 1000)
email, pwd = f"vlm{n}@example.com", "motdepasse1"
_, u = call("POST", "/auth/register", {"nom": "Test VLM", "email": email, "password": pwd})
call("PATCH", f"/admin/users/{u['id']}/valider", token=adm["access_token"])
tok = call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]
pid = call("POST", "/parcelles", {"nom": "Oliveraie test", "culture": "olivier", "surface_ha": 2}, tok)[1]["id"]
cid = call("POST", "/conversations", {"parcelle_id": pid}, tok)[1]["id"]

print("--- État de l'assistant ---")
s, etat = call("GET", "/assistant/etat", token=tok)
check("GET /assistant/etat", s, 200)
check("GET /assistant/etat sans token", call("GET", "/assistant/etat")[0], 401)
print(f"  Ollama : {etat.get('ollama')}, modèle {etat.get('modele')} installé : {etat.get('modele_installe')}")
pret = etat.get("ollama") and etat.get("modele_installe")

print("\n--- Question en français avec une photo ---")
s, r = call("POST", f"/conversations/{cid}/messages", token=tok,
            multipart=[("question", "Pourquoi les feuilles de mon olivier jaunissent ?"),
                       ("photos", ("feuille.jpg", photo_feuille()))])
check("POST question + photo", s, 201)
if not pret:
    check("  question enregistrée même sans Ollama", r["message"]["role"], "user")
    check("  pas de réponse", r["reponse"], None)
    check("  message d'erreur clair", bool(r["assistant_erreur"]), True)
    print("  ->", r["assistant_erreur"])
else:
    rep = r["reponse"] or {}
    check("  réponse de l'assistant", rep.get("role"), "assistant")
    check("  réponse en français", rep.get("langue"), "fr")
    check("  diagnostic rempli", bool(rep.get("diagnostic")), True)
    check("  confiance entre 0 et 1", isinstance(rep.get("confiance"), float) and 0 <= rep["confiance"] <= 1, True)
    print("  Réponse :\n   " + rep.get("contenu", "").replace("\n", "\n   "))

    print("\n--- Question en arabe ---")
    s, r = call("POST", f"/conversations/{cid}/messages", token=tok,
                multipart=[("question", "علاش أوراق الزيتونة صفرت؟"), ("photos", ("f.jpg", photo_feuille()))])
    check("POST question en arabe", s, 201)
    check("  réponse en arabe", (r["reponse"] or {}).get("langue"), "ar")

    print("\n--- Historique ---")
    s, conv = call("GET", f"/conversations/{cid}", token=tok)
    roles = [m["role"] for m in conv["messages"]]
    check("Conversation : question puis réponse", roles[:2], ["user", "assistant"])
    s, st = call("GET", "/admin/stats", token=adm["access_token"])
    check("Stats : réponses de l'assistant comptées", st["questions"]["reponses_assistant"] >= 2, True)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

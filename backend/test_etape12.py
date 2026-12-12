"""Tests de l'étape 12 : journal des traitements (F5) et comptes créés par l'admin (F6).

    python test_etape12.py http://127.0.0.1:8001

Ollama doit tourner pour la dernière partie (1 question : 1 à 3 minutes).
Identifiants admin : ADMIN_EMAIL / ADMIN_PASSWORD (défaut admin@agri.tn / Admin1234).
"""
from datetime import date, timedelta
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
                             f"Content-Type: {'application/pdf' if fichier.endswith('.pdf') else 'image/jpeg'}\r\n\r\n".encode() + octets + b"\r\n")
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


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
A = adm["access_token"]
n = int(time.time() * 1000)

print("--- L'admin crée un compte expert ---")
expert = {"nom": "Dr Test Expert", "email": f"expert{n}@example.com", "password": "motdepasse1", "role": "expert"}
s, ex = call("POST", "/admin/users", expert, A)
check("POST /admin/users", s, 201)
check("  compte expert déjà validé", (ex.get("role"), ex.get("statut")), ("expert", "valide"))
check("Le même email une 2e fois", call("POST", "/admin/users", expert, A)[0], 409)
s, tx = call("POST", "/auth/login/json", {"identifiant": expert["email"], "password": expert["password"]})
check("L'expert se connecte tout de suite", s, 200)
X = tx["access_token"]
check("Un expert ne peut pas créer de compte",
      call("POST", "/admin/users", {**expert, "email": f"autre{n}@example.com"}, X)[0], 403)

print("\n--- Journal des traitements ---")
s, ag = call("POST", "/admin/users", {"nom": "Agri test", "email": f"agri{n}@example.com",
                                      "password": "motdepasse1", "role": "agriculteur"}, A)
F = call("POST", "/auth/login/json", {"identifiant": f"agri{n}@example.com", "password": "motdepasse1"})[1]["access_token"]
pid = call("POST", "/parcelles", {"nom": "Oliveraie journal", "culture": "olivier"}, F)[1]["id"]
il_y_a_14 = (date.today() - timedelta(days=14)).isoformat()
s, t1 = call("POST", f"/parcelles/{pid}/traitements",
             {"date": il_y_a_14, "type": "fongicide", "produit": "bouillie bordelaise", "quantite": "2 kg"}, F)
check("POST traitement (il y a 14 jours)", s, 201)
s, t2 = call("POST", f"/parcelles/{pid}/traitements", {"date": date.today().isoformat(), "type": "irrigation"}, F)
check("POST traitement (aujourd'hui)", s, 201)
futur = (date.today() + timedelta(days=3)).isoformat()
check("Date dans le futur refusée", call("POST", f"/parcelles/{pid}/traitements", {"date": futur, "type": "taille"}, F)[0], 422)
check("Type inconnu refusé", call("POST", f"/parcelles/{pid}/traitements", {"date": il_y_a_14, "type": "magie"}, F)[0], 422)
check("Parcelle d'un autre compte", call("GET", f"/parcelles/{pid}/traitements", token=X)[0], 404)
s, liste = call("GET", f"/parcelles/{pid}/traitements", token=F)
check("GET traitements (le plus récent d'abord)", [t["type"] for t in liste], ["irrigation", "fongicide"])

print("\n--- L'assistant connaît les traitements (attendre 1 à 3 minutes) ---")
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]
s, r = call("POST", f"/conversations/{cid}/messages", token=F,
            multipart=[("question", "Les taches reviennent sur mes oliviers, que faire ?")])
check("POST question", s, 201)
rep = (r or {}).get("reponse")
if rep:
    hist = next((o["resultat"] for o in rep["outils"] if o["outil"] == "historique"), "")
    check("  l'agent a lu le traitement d'il y a 14 jours", "il y a 14 jours" in hist and "bouillie bordelaise" in hist, True)
    print("  Historique donné au modèle :", hist)
    print("  Réponse :\n   " + rep["contenu"][:700].replace("\n", "\n   "))
else:
    print("  Pas de réponse :", (r or {}).get("assistant_erreur"), "-> démarrez Ollama.")
    results.append(False)
check("DELETE traitement", call("DELETE", f"/parcelles/{pid}/traitements/{t1['id']}", token=F)[0], 204)
check("  il reste 1 traitement", len(call("GET", f"/parcelles/{pid}/traitements", token=F)[1]), 1)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

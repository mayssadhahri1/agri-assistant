"""Tests de l'étape 9 (F3) : l'agent (historique, météo, maladies, documents, VLM).

    python test_etape9.py http://127.0.0.1:8001

Avant : « python creer_admin.py » puis redémarrer le serveur. Il faut internet (météo Open-Meteo)
et Ollama (2 questions : 2 à 5 minutes en tout sur un PC sans carte graphique).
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
A = adm["access_token"]
n = int(time.time() * 1000)
email, pwd = f"agent{n}@example.com", "motdepasse1"
_, u = call("POST", "/auth/register", {"nom": "Test agent", "email": email, "password": pwd})
call("PATCH", f"/admin/users/{u['id']}/valider", token=A)
F = call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]
# Oliveraie près de Sousse (avec GPS) et une parcelle sans GPS
pid = call("POST", "/parcelles", {"nom": "Oliveraie Sousse", "culture": "olivier",
                                  "latitude": 35.83, "longitude": 10.64}, F)[1]["id"]
sans_gps = call("POST", "/parcelles", {"nom": "Tomates", "culture": "tomate"}, F)[1]["id"]

print("--- Météo de la parcelle ---")
s, m = call("GET", f"/parcelles/{pid}/meteo", token=F, timeout=30)
check("GET /parcelles/{id}/meteo", s, 200)
if s == 200:
    check("  prévision sur 3 jours", len(m["jours"]), 3)
    print(f"  {m['resume']}")
    print(f"  Conseils : {m['conseils'] or 'aucun'}")
    print(f"  Risques  : {[r['maladie'] + ' (' + r['niveau'] + ')' for r in m['risques']] or 'aucun'}")
else:
    print("  ->", m, "(vérifiez la connexion internet)")
check("Parcelle sans GPS : météo refusée", call("GET", f"/parcelles/{sans_gps}/meteo", token=F)[0], 400)
check("L'admin peut voir la météo de la parcelle", call("GET", f"/parcelles/{pid}/meteo", token=A)[0], 200)

print("\n--- 1re question : l'agent lance ses outils (attendre 1 à 3 minutes) ---")
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]
debut_q = time.time()
s, r = call("POST", f"/conversations/{cid}/messages", token=F,
            multipart=[("question", "Il y a des taches rondes sur les feuilles de mes oliviers. Je peux traiter cette semaine ?"),
                       ("photos", ("feuille.jpg", photo_feuille()))])
check("POST question + photo", s, 201)
rep = (r or {}).get("reponse")
if not rep:
    print("  Pas de réponse :", (r or {}).get("assistant_erreur"), "-> démarrez Ollama.")
    sys.exit(1)
print(f"  Réponse en {time.time() - debut_q:.0f} s")
outils = [o["outil"] for o in rep["outils"]]
check("Outils dans l'ordre", outils, ["historique", "meteo", "maladie", "rag", "vlm"])
check("  météo réussie", next(o["succes"] for o in rep["outils"] if o["outil"] == "meteo"), True)
check("  historique vide (1re question)", rep["outils"][0]["resultat"], "aucun diagnostic précédent")
check("  partie « Météo et risques » dans la réponse", "Météo et risques" in rep["contenu"], True)
for o in rep["outils"]:
    print(f"    {o['outil']:<10} {'OK ' if o['succes'] else 'ÉCHEC'} {o['duree_ms']:>6} ms  {o['resultat'][:90]}")
print("  Réponse :\n   " + rep["contenu"].replace("\n", "\n   "))

print("\n--- 2e question : l'agent se souvient du diagnostic (attendre 1 à 3 minutes) ---")
s, r2 = call("POST", f"/conversations/{cid}/messages", token=F,
             multipart=[("question", "Et pour l'arrosage, je fais comment ?")])
check("POST 2e question", s, 201)
rep2 = (r2 or {}).get("reponse") or {"outils": []}
hist = next((o["resultat"] for o in rep2["outils"] if o["outil"] == "historique"), "")
check("  l'historique contient le 1er diagnostic", bool(rep["diagnostic"]) and rep["diagnostic"] in hist, True)
s, conv = call("GET", f"/conversations/{cid}", token=F)
check("Les traces sont gardées dans l'historique", len(conv["messages"][1]["outils"]), 5)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

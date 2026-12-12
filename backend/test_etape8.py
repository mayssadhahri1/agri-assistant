"""Tests de l'étape 8 (F2) : l'assistant cherche dans les documents agricoles (RAG).

    python test_etape8.py http://127.0.0.1:8001

Avant : pip install -r requirements.txt, « python creer_admin.py », puis redémarrer le serveur.
Ollama doit tourner (une réponse prend 1 à 3 minutes sur un PC sans carte graphique).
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

print("--- Base de documents (RAG) ---")
s, etat = call("GET", "/assistant/etat", token=A)
check("GET /assistant/etat", s, 200)
if not etat.get("rag"):
    print("  RAG indisponible :", etat.get("rag_erreur"))
    print("  -> pip install -r requirements.txt puis redémarrer le serveur.")
    sys.exit(1)
if etat["rag_extraits"] == 0:
    print("  Base vide : indexation des PDF de documents/agriculture ...")
    call("POST", "/rag/index-all", token=A, timeout=600)
    etat = call("GET", "/assistant/etat", token=A)[1]
check("Des extraits sont indexés", etat["rag_extraits"] > 0, True)
print(f"  {etat['rag_extraits']} extraits dans ChromaDB")
s, rech = call("POST", "/rag/search", {"question": "sol bien drainé et eau stagnante autour des racines", "top_k": 3}, A)
check("POST /rag/search", s, 200)
check("  trouve le guide de l'olivier", any(p["source"] == "guide_pratique_olivier.pdf" for p in rech["passages"]), True)

print("\n--- Question de l'agriculteur (attendre 1 à 3 minutes) ---")
n = int(time.time() * 1000)
email, pwd = f"rag{n}@example.com", "motdepasse1"
_, u = call("POST", "/auth/register", {"nom": "Test RAG", "email": email, "password": pwd})
call("PATCH", f"/admin/users/{u['id']}/valider", token=A)
F = call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]
pid = call("POST", "/parcelles", {"nom": "Oliveraie RAG", "culture": "olivier"}, F)[1]["id"]
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]
debut_q = time.time()
s, r = call("POST", f"/conversations/{cid}/messages", token=F,
            multipart=[("question", "Quel sol préfère l'olivier ? L'eau reste longtemps autour des racines après la pluie.")])
check("POST question", s, 201)
rep = (r or {}).get("reponse")
if not rep:
    print("  Pas de réponse :", (r or {}).get("assistant_erreur"), "-> démarrez Ollama.")
    sys.exit(1)
print(f"  Réponse en {time.time() - debut_q:.0f} s")
check("La réponse cite des documents", len(rep["sources"]) > 0, True)
check("  dont le guide de l'olivier", any(x["source"] == "guide_pratique_olivier.pdf" for x in rep["sources"]), True)
check("  liste « Documents consultés » dans le texte", "Documents consultés" in rep["contenu"], True)
print("  Réponse :\n   " + rep["contenu"].replace("\n", "\n   "))
s, conv = call("GET", f"/conversations/{cid}", token=F)
check("L'historique garde les sources", len(conv["messages"][1]["sources"]), len(rep["sources"]))

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

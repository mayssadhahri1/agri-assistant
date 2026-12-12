"""Tests de l'étape 14 (F3) : agent LangGraph et reconnaissance de maladies sur photo.

    python test_etape14.py http://127.0.0.1:8001

Ollama doit tourner (2 questions : 2 à 5 minutes). La 1re fois, le modèle de maladies
(≈ 15 Mo) est téléchargé : il faut internet.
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

print("--- État de l'agent ---")
etat = call("GET", "/assistant/etat", token=A)[1]
check("Agent construit avec LangGraph", etat.get("agent"), "langgraph")
check("Modèle de maladies installé (transformers)", etat.get("modele_maladies"), True)

n = int(time.time() * 1000)
call("POST", "/admin/users", {"nom": "Agri LangGraph", "email": f"lg{n}@example.com", "password": "motdepasse1",
                              "role": "agriculteur"}, A)
F = call("POST", "/auth/login/json", {"identifiant": f"lg{n}@example.com", "password": "motdepasse1"})[1]["access_token"]
tomate = call("POST", "/parcelles", {"nom": "Serre tomates", "culture": "tomate"}, F)[1]["id"]
olivier = call("POST", "/parcelles", {"nom": "Oliveraie", "culture": "olivier"}, F)[1]["id"]


def demander(parcelle, question, avec_photo):
    cid = call("POST", "/conversations", {"parcelle_id": parcelle}, F)[1]["id"]
    champs = [("question", question)] + ([("photos", ("feuille.jpg", photo_feuille()))] if avec_photo else [])
    debut = time.time()
    s, r = call("POST", f"/conversations/{cid}/messages", token=F, multipart=champs)
    rep = (r or {}).get("reponse")
    if not rep:
        print("  Pas de réponse :", (r or {}).get("assistant_erreur"), "-> démarrez Ollama.")
        return None
    print(f"  Réponse en {time.time() - debut:.0f} s")
    for o in rep["outils"]:
        print(f"    {o['outil']:<10} {'OK ' if o['succes'] else 'ÉCHEC'} {o['duree_ms']:>6} ms  {o['resultat'][:100]}")
    return rep


print("\n--- Tomate + photo, sans GPS : l'agent saute la météo (1 à 3 minutes) ---")
rep = demander(tomate, "Il y a des taches sur les feuilles de mes tomates, c'est quoi ?", True)
if rep:
    check("Chemin choisi", [o["outil"] for o in rep["outils"]], ["historique", "maladie", "rag", "vlm"])
    m = next(o for o in rep["outils"] if o["outil"] == "maladie")
    check("  le modèle d'images a analysé la photo", m["succes"] and "photo :" in m["resultat"], True)
    check("  « Reconnaissance sur la photo » dans la réponse", "Reconnaissance sur la photo" in rep["contenu"], True)

print("\n--- Olivier sans photo ni GPS : l'agent va droit aux documents (1 à 3 minutes) ---")
rep = demander(olivier, "Quand faut-il tailler les oliviers ?", False)
if rep:
    check("Chemin choisi", [o["outil"] for o in rep["outils"]], ["historique", "rag", "vlm"])

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

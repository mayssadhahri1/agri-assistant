"""Tests de l'étape 11 (F8) : tableau de bord admin.

    python test_etape11.py http://127.0.0.1:8001

Gestion des documents (ajout d'un PDF, recherche, réindexation, suppression), statistiques
de l'assistant et désactivation d'un compte. Pas besoin d'Ollama (test rapide).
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


def fiche_pdf(nom):
    """Fabrique un petit PDF avec du texte (pymupdf, installé à l'étape 8)."""
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 70), "Fiche pratique : le mildiou de la tomate", fontsize=16)
    lignes = [
        "Le mildiou de la tomate est une maladie due a un champignon (Phytophthora infestans).",
        "Symptomes : taches brunes sur les feuilles, duvet blanc sous les feuilles par temps humide.",
        "Il se developpe quand l'humidite est forte et la temperature entre 10 et 25 degres.",
        "Conseils : aerer les plants, arroser au pied le matin, eviter de mouiller les feuilles,",
        "retirer les feuilles touchees et demander conseil a un technicien agricole.",
    ]
    for i, ligne in enumerate(lignes):
        page.insert_text((50, 110 + 22 * i), ligne, fontsize=11)
    octets = doc.tobytes()
    doc.close()
    return octets


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
A = adm["access_token"]
n = int(time.time() * 1000)
email, pwd = f"tdb{n}@example.com", "motdepasse1"
_, u = call("POST", "/auth/register", {"nom": "Test tableau de bord", "email": email, "password": pwd})
call("PATCH", f"/admin/users/{u['id']}/valider", token=A)
F = call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]

print("--- Liste des documents ---")
check("Un agriculteur n'a pas accès", call("GET", "/documents", token=F)[0], 403)
s, docs = call("GET", "/documents", token=A, timeout=120)
check("GET /documents (admin)", s, 200)
guide = next((d for d in docs if d["fichier"] == "guide_pratique_olivier.pdf"), None)
check("Le guide de l'olivier est dans la liste", bool(guide), True)
check("  et il est indexé", (guide or {}).get("statut"), "indexe")
for d in docs:
    print(f"  #{d['id']} {d['fichier']:<35} {d['statut']:<10} {d['nb_chunks']} extraits")

print("\n--- Ajouter un PDF ---")
nom = f"fiche_mildiou_tomate_{n}.pdf"
s, doc = call("POST", "/documents", token=A, timeout=300,
              multipart=[("fichier", (nom, fiche_pdf(nom))), ("titre", "Fiche mildiou de la tomate"),
                         ("culture", "tomate"), ("theme", "maladies"), ("langue", "fr")])
check("POST /documents", s, 201)
if s != 201:
    print("  ->", doc)
    sys.exit(1)
check("  indexé tout de suite", (doc["statut"], doc["nb_chunks"] > 0), ("indexe", True))
print(f"  #{doc['id']} {doc['fichier']} : {doc['nb_chunks']} extrait(s)")
check("Le même fichier une 2e fois", call("POST", "/documents", token=A,
      multipart=[("fichier", (nom, fiche_pdf(nom)))])[0], 409)
check("Un fichier qui n'est pas un PDF", call("POST", "/documents", token=A,
      multipart=[("fichier", ("notes.pdf", b"bonjour"))])[0], 422)
s, rech = call("POST", "/rag/search", {"question": "taches brunes et duvet blanc sur les feuilles de tomate", "top_k": 3}, A)
check("La recherche trouve le nouveau PDF", any(p["source"] == nom for p in rech.get("passages", [])), True)

print("\n--- Réindexer puis supprimer ---")
s, doc2 = call("POST", f"/documents/{doc['id']}/reindexer", token=A, timeout=300)
check("POST /documents/{id}/reindexer", (s, doc2.get("statut")), (200, "indexe"))
check("  même nombre d'extraits (pas de doublons)", doc2.get("nb_chunks"), doc["nb_chunks"])
check("DELETE /documents/{id}", call("DELETE", f"/documents/{doc['id']}", token=A)[0], 204)
s, rech = call("POST", "/rag/search", {"question": "taches brunes et duvet blanc sur les feuilles de tomate", "top_k": 3}, A)
check("  le PDF n'est plus trouvé", any(p["source"] == nom for p in rech.get("passages", [])), False)
check("  ni dans la liste", any(d["id"] == doc["id"] for d in call("GET", "/documents", token=A)[1]), False)

print("\n--- Statistiques de l'assistant ---")
s, st = call("GET", "/admin/stats", token=A)
check("GET /admin/stats", s, 200)
a = st["assistant"]
check("  temps de réponse moyen calculé", a["temps_moyen_s"] is not None, True)
check("  outils de l'agent comptés", any(o["outil"] == "vlm" for o in a["outils"]), True)
print(f"  Temps de réponse : moyen {a['temps_moyen_s']} s, max {a['temps_max_s']} s ; sans réponse : {a['questions_sans_reponse']}")
print("  Maladies les plus fréquentes :")
for m in a["maladies_frequentes"]:
    print(f"    {m['nombre']} × {m['diagnostic'][:80]}")
print("  Outils de l'agent :")
for o in a["outils"]:
    print(f"    {o['outil']:<10} {o['appels']} appels, {o['echecs']} échecs, {o['duree_moyenne_ms']} ms en moyenne")
print(f"  Documents : {st['documents']}")

print("\n--- Désactiver un compte ---")
check("PATCH /admin/users/{id}/desactiver", call("PATCH", f"/admin/users/{u['id']}/desactiver", token=A)[0], 200)
check("  le compte ne peut plus rien faire", call("GET", "/parcelles", token=F)[0], 401)
check("PATCH /admin/users/{id}/reactiver", call("PATCH", f"/admin/users/{u['id']}/reactiver", token=A)[0], 200)
check("  il refonctionne", call("GET", "/parcelles", token=F)[0], 200)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

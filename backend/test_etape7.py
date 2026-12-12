"""Tests de l'étape 7 (F7) : avis de l'agriculteur et file de l'expert.

    python test_etape7.py http://127.0.0.1:8001

Avant : lancer « 1. Créer admin + migration » (crée les tables) puis redémarrer le serveur.
Ollama doit tourner (une question avec photo prend 2 à 3 minutes sur un PC sans carte graphique).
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
    print("Login admin impossible : lancez « 1. Créer admin + migration »")
    sys.exit(2)
A = adm["access_token"]


def compte(role):
    """Crée un compte du rôle demandé, le fait valider par l'admin et renvoie son token."""
    n = int(time.time() * 1000)
    email, pwd = f"{role}{n}@example.com", "motdepasse1"
    _, u = call("POST", "/auth/register", {"nom": f"Test {role}", "email": email, "password": pwd, "role": role})
    call("PATCH", f"/admin/users/{u['id']}/valider", token=A)
    return call("POST", "/auth/login/json", {"identifiant": email, "password": pwd})[1]["access_token"]


F, X = compte("agriculteur"), compte("expert")
pid = call("POST", "/parcelles", {"nom": "Oliveraie F7", "culture": "olivier"}, F)[1]["id"]
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]

print("--- Question avec photo (attendre 2 à 3 minutes) ---")
debut_q = time.time()
s, r = call("POST", f"/conversations/{cid}/messages", token=F,
            multipart=[("question", "Pourquoi les feuilles de mon olivier jaunissent ?"),
                       ("photos", ("feuille.jpg", photo_feuille()))])
check("POST question + photo", s, 201)
if not r or not r.get("reponse"):
    print("  Pas de réponse de l'assistant :", (r or {}).get("assistant_erreur"))
    print("  -> Démarrez Ollama puis relancez ce test.")
    sys.exit(1)
rep, qid = r["reponse"], r["message"]["id"]
mid = rep["id"]
print(f"  Réponse en {time.time() - debut_q:.0f} s, confiance {rep['confiance']}")
basse = rep["confiance"] is None or rep["confiance"] < 0.5
check("Confiance basse => envoyée à l'expert (sinon non)",
      (rep["verification"] or {}).get("motif"), "confiance_basse" if basse else None)

print("\n--- Avis de l'agriculteur ---")
check("Avis sans token", call("POST", f"/conversations/{cid}/messages/{mid}/avis", {"utile": True})[0], 401)
check("Avis sur sa propre question (pas une réponse)",
      call("POST", f"/conversations/{cid}/messages/{qid}/avis", {"utile": True}, F)[0], 400)
check("Avis par un autre compte", call("POST", f"/conversations/{cid}/messages/{mid}/avis", {"utile": True}, X)[0], 404)
s, av = call("POST", f"/conversations/{cid}/messages/{mid}/avis", {"utile": True}, F)
check("Avis « utile »", s, 200)
s, av = call("POST", f"/conversations/{cid}/messages/{mid}/avis",
             {"utile": False, "commentaire": "Le traitement n'est pas clair"}, F)
check("Changer d'avis : « pas utile » + commentaire", s, 200)
check("  la réponse part chez l'expert", av["envoye_a_expert"], True)
s, conv = call("GET", f"/conversations/{cid}", token=F)
m = next(x for x in conv["messages"] if x["id"] == mid)
check("L'agriculteur voit son avis", m["avis_utile"], False)
check("  et la vérification en attente", m["verification"]["statut"], "en_attente")

print("\n--- File de l'expert ---")
check("Un agriculteur n'a pas accès à la file", call("GET", "/expert/dossiers", token=F)[0], 403)
s, file = call("GET", "/expert/dossiers", token=X)
check("GET /expert/dossiers (expert)", s, 200)
d = next((x for x in file if x["reponse"]["id"] == mid), None)
check("  le dossier est dans la file (une seule fois)", sum(x["reponse"]["id"] == mid for x in file), 1)
check("  avec la question et sa photo", (d["question"]["contenu"][:9], len(d["question"]["photos"])), ("Pourquoi ", 1))
check("  avec le commentaire de l'agriculteur", d["avis"][0]["commentaire"], "Le traitement n'est pas clair")
check("  et la culture de la parcelle", d["culture"], "olivier")
s, _ = call("PATCH", f"/expert/dossiers/{d['id']}", {"decision": "corrige"}, X)
check("« corrige » sans correction refusé", s, 422)
correction = "Carence en azote probable : apporter un engrais azoté en mars, puis arroser le matin."
s, d2 = call("PATCH", f"/expert/dossiers/{d['id']}", {"decision": "corrige", "correction": correction}, X)
check("L'expert corrige la réponse", (s, d2["statut"]), (200, "corrige"))
check("Une 2e décision est refusée", call("PATCH", f"/expert/dossiers/{d['id']}", {"decision": "valide"}, X)[0], 409)

print("\n--- Ce que voit l'agriculteur ---")
s, conv = call("GET", f"/conversations/{cid}", token=F)
v = next(x for x in conv["messages"] if x["id"] == mid)["verification"]
check("Réponse corrigée par l'expert", (v["statut"], v["correction"]), ("corrige", correction))
print(f"  Expert : {v['expert_nom']} — {v['correction']}")

print("\n--- Statistiques admin ---")
s, st = call("GET", "/admin/stats", token=A)
check("Stats : dossiers corrigés comptés", st["expert"]["corrige"] >= 1, True)
check("Stats : avis comptés", st["satisfaction"]["nb_avis"] >= 1, True)
print(f"  Expert : {st['expert']}  Satisfaction : {st['satisfaction']}")

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

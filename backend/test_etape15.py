"""Tests de l'étape 15 : performance (réponse en direct, cache) et sécurité.

    python test_etape15.py http://127.0.0.1:8001

Ollama doit tourner (2 questions : 2 à 4 minutes ; la 3e vient du cache, immédiate).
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


def flux(chemin, champs, token):
    """Appelle la route en direct et renvoie la liste des événements reçus."""
    b = uuid.uuid4().hex
    corps = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in champs)
    corps += f"--{b}--\r\n".encode()
    req = urllib.request.Request(BASE + chemin, data=corps, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={b}", "Authorization": f"Bearer {token}"})
    evenements = []
    with urllib.request.urlopen(req, timeout=600) as r:
        for ligne in r:
            ligne = ligne.decode().strip()
            if ligne.startswith("data: "):
                e = json.loads(ligne[6:])
                evenements.append(e)
                if e["type"] == "outil":
                    print(f"    [direct] {e['outil']:<10} {'OK' if e['succes'] else 'ÉCHEC'}  {e['resultat'][:70]}")
                elif e["type"] == "generation" and e["jetons"] % 50 == 0:
                    print(f"    [direct] génération : {e['jetons']} jetons")
    return evenements


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
A = adm["access_token"]
n = int(time.time() * 1000)
email = f"perf{n}@example.com"
call("POST", "/admin/users", {"nom": "Test perf", "email": email, "password": "motdepasse1", "role": "agriculteur"}, A)
F = call("POST", "/auth/login/json", {"identifiant": email, "password": "motdepasse1"})[1]["access_token"]

print("--- Sécurité : en-têtes ---")
req = urllib.request.Request(BASE + "/health")
with urllib.request.urlopen(req) as r:
    entetes = {k.lower(): v for k, v in r.headers.items()}
check("X-Content-Type-Options: nosniff", entetes.get("x-content-type-options"), "nosniff")
check("X-Frame-Options: DENY", entetes.get("x-frame-options"), "DENY")

print("\n--- Sécurité : trop d'essais de mot de passe ---")
codes = [call("POST", "/auth/login/json", {"identifiant": email, "password": "mauvais123"})[0] for _ in range(11)]
check("10 essais ratés puis bloqué (429)", (codes[0], codes[-1]), (401, 429))
check("  même le bon mot de passe est bloqué un moment",
      call("POST", "/auth/login/json", {"identifiant": email, "password": "motdepasse1"})[0], 429)
check("  les autres comptes ne sont pas bloqués", call("POST", "/auth/login/json",
      {"identifiant": ADMIN[0], "password": ADMIN[1]})[0], 200)

print("\n--- Réponse en direct (flux) : 1 à 3 minutes ---")
pid = call("POST", "/parcelles", {"nom": "Oliveraie perf", "culture": "olivier", "latitude": 35.83, "longitude": 10.64}, F)[1]["id"]
cid = call("POST", "/conversations", {"parcelle_id": pid}, F)[1]["id"]
debut = time.time()
evs = flux(f"/conversations/{cid}/messages/flux", [("question", "Faut-il arroser mes oliviers cette semaine ?")], F)
types_ev = [e["type"] for e in evs]
check("Le flux commence par « debut » et finit par « fin »", (types_ev[0], types_ev[-1]), ("debut", "fin"))
check("  on voit les outils en direct", [e["outil"] for e in evs if e["type"] == "outil"][:4], ["historique", "meteo", "maladie", "rag"])
check("  on voit la génération avancer", any(t == "generation" for t in types_ev), True)
rep = evs[-1].get("resultat", {}).get("reponse") if evs[-1]["type"] == "fin" else None
check("  la réponse complète arrive à la fin", bool(rep and rep["contenu"]), True)
print(f"  Réponse en {time.time() - debut:.0f} s")

print("\n--- Cache : la même question deux fois (sans parcelle) ---")
c2 = call("POST", "/conversations", {}, F)[1]["id"]
q = [("question", "Comment protéger mes jeunes plants du froid ?")]
t0 = time.time(); s1, r1 = call("POST", f"/conversations/{c2}/messages", token=F, multipart=q); d1 = time.time() - t0
t0 = time.time(); s2, r2 = call("POST", f"/conversations/{c2}/messages", token=F, multipart=q); d2 = time.time() - t0
vlm2 = next((o for o in (r2.get("reponse") or {}).get("outils", []) if o["outil"] == "vlm"), {})
check("2e fois : réponse venue du cache", "(cache)" in vlm2.get("resultat", ""), True)
check("  et beaucoup plus rapide", d2 < d1 / 5, True)
print(f"  1re fois {d1:.0f} s, 2e fois {d2:.1f} s")

print("\n--- Limite de questions par minute ---")
photos4 = [("photos", ("f.jpg", photo_feuille()))] * 4   # refusée tout de suite (4 photos), mais comptée
codes = [call("POST", f"/conversations/{c2}/messages", token=F, multipart=[("question", "x")] + photos4)[0] for _ in range(10)]
check("Au-delà de 10 questions par minute : 429", codes[-1], 429)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

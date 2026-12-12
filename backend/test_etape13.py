"""Tests de l'étape 13 (F2 complet) : Word, pages web, recherche hybride BM25, filtres.

    python test_etape13.py http://127.0.0.1:8001

Pas besoin d'Ollama. Il faut internet pour la page web (Wikipédia).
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
                             f"Content-Type: application/octet-stream\r\n\r\n".encode() + octets + b"\r\n")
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


def fiche_word():
    """Fabrique un vrai fichier Word avec python-docx."""
    import docx
    d = docx.Document()
    d.add_heading("Fiche pratique : le mildiou de la tomate", 1)
    d.add_paragraph("Le mildiou de la tomate (Phytophthora infestans) provoque des taches brunes sur les "
                    "feuilles et un duvet blanc sous les feuilles par temps humide.")
    d.add_paragraph("Conseils : arroser au pied le matin, aérer les plants, retirer les feuilles touchées "
                    "et demander conseil à un technicien agricole avant tout traitement.")
    t = d.add_table(rows=2, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Saison à risque", "printemps humide"
    t.rows[1].cells[0].text, t.rows[1].cells[1].text = "Température", "entre 10 et 25 degrés"
    tampon = io.BytesIO()
    d.save(tampon)
    return tampon.getvalue()


def chercher(**kw):
    s, r = call("POST", "/documents/recherche", kw, A, timeout=120)
    return r if s == 200 else []


print(f"Serveur : {BASE}\n")
s, adm = call("POST", "/auth/login/json", {"identifiant": ADMIN[0], "password": ADMIN[1]})
if s != 200:
    print("Login admin impossible : lancez python creer_admin.py")
    sys.exit(2)
A = adm["access_token"]
n = int(time.time() * 1000)

print("--- Métadonnées du guide de l'olivier ---")
docs = call("GET", "/documents", token=A, timeout=120)[1]
guide = next(d for d in docs if d["fichier"] == "guide_pratique_olivier.pdf")
s, g = call("PATCH", f"/documents/{guide['id']}", {"culture": "olivier", "theme": "entretien", "langue": "fr"}, A, timeout=300)
check("PATCH /documents/{id} (culture olivier) + réindexation", (s, g.get("culture"), g.get("statut")), (200, "olivier", "indexe"))

print("\n--- Document Word ---")
nom = f"fiche_mildiou_tomate_{n}.docx"
s, w = call("POST", "/documents", token=A, timeout=300,
            multipart=[("fichier", (nom, fiche_word())), ("culture", "tomate"), ("theme", "maladies"),
                       ("saison", "printemps"), ("region", "Cap Bon"), ("langue", "fr")])
check("POST /documents (Word)", (s, (w or {}).get("type"), (w or {}).get("statut")), (201, "docx", "indexe"))
print(f"  {(w or {}).get('fichier')} : {(w or {}).get('nb_chunks')} extrait(s)")
check("Un faux .docx est refusé", call("POST", "/documents", token=A, multipart=[("fichier", ("faux.docx", b"%PDF-1.4"))])[0], 422)

print("\n--- Recherche hybride et filtres ---")
r = chercher(question="duvet blanc et taches brunes sur les feuilles de tomate", nb=3)
check("Hybride : la fiche Word arrive en 1er", r[0]["source"] if r else None, nom)
print(f"  1er résultat : {r[0]['source'] if r else '-'} (distance {r[0]['distance'] if r else '-'}, BM25 {r[0]['score_bm25'] if r else '-'})")
r = chercher(question="Phytophthora", mode="mots_cles")
check("Mots-clés (BM25) : un nom latin exact", bool(r) and r[0]["source"] == nom, True)
r = chercher(question="sol bien drainé et eau stagnante autour des racines", mode="semantique", nb=2)
check("Sémantique : le guide de l'olivier", bool(r) and r[0]["source"] == "guide_pratique_olivier.pdf", True)
r = chercher(question="duvet blanc et taches brunes sur les feuilles de tomate", culture="olivier", nb=5)
check("Filtre culture olivier : pas la fiche tomate", any(x["source"] == nom for x in r), False)
r = chercher(question="duvet blanc et taches brunes sur les feuilles de tomate", saison="hiver", nb=5)
check("Filtre saison hiver : pas la fiche du printemps", any(x["source"] == nom for x in r), False)
r = chercher(question="duvet blanc et taches brunes sur les feuilles de tomate", region="Cap Bon", nb=5)
check("Filtre région Cap Bon : la fiche est trouvée", any(x["source"] == nom for x in r), True)

print("\n--- Page web ---")
url = "https://fr.wikipedia.org/wiki/Olivier"
deja = next((d for d in call("GET", "/documents", token=A)[1] if d["fichier"] == url), None)
if deja:
    call("DELETE", f"/documents/{deja['id']}", token=A)
s, web = call("POST", "/documents/web", {"url": url, "culture": "olivier", "theme": "botanique"}, A, timeout=300)
check("POST /documents/web (Wikipédia : Olivier)", (s, (web or {}).get("statut")), (201, "indexe"))
if s == 201:
    print(f"  « {web['titre']} » : {web['nb_chunks']} extraits")
    r = chercher(question="Olea europaea", mode="mots_cles", nb=3)
    check("La page web est trouvée par mots-clés", any(x["source"] == url for x in r), True)
    check("Une 2e fois : refusée", call("POST", "/documents/web", {"url": url}, A)[0], 409)
    check("DELETE page web", call("DELETE", f"/documents/{web['id']}", token=A)[0], 204)
else:
    print("  ->", web, "(vérifiez internet)")
check("Adresse invalide refusée", call("POST", "/documents/web", {"url": "ftp://exemple"}, A)[0], 422)

print("\n--- Nettoyage ---")
if w and w.get("id"):
    check("DELETE fiche Word", call("DELETE", f"/documents/{w['id']}", token=A)[0], 204)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)

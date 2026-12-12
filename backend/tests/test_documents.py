"""Base de connaissances (F2, F8) : PDF, Word, pages web, recherche hybride et filtres."""
import http.server
import io
import shutil
import threading

import pytest

from .conftest import DOCS, GUIDE, RESEAU, conversation, poser

WORD = "fiche_mildiou_tomate.docx"


@pytest.fixture(scope="module", autouse=True)
def guide_et_fiche(client, admin):
    """Le guide de l'olivier (PDF de Nour) + une fiche Word sur la tomate, indexés une fois."""
    shutil.copy(GUIDE, DOCS / GUIDE.name)
    guide = next(d for d in client.get("/documents", headers=admin).json() if d["fichier"] == GUIDE.name)
    client.patch(f"/documents/{guide['id']}", json={"culture": "olivier"}, headers=admin)
    import docx
    d = docx.Document()
    d.add_heading("Fiche pratique : le mildiou de la tomate", 1)
    d.add_paragraph("Le mildiou de la tomate (Phytophthora infestans) provoque des taches brunes sur les feuilles "
                    "et un duvet blanc sous les feuilles par temps humide.")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Saison à risque", "printemps humide"
    tampon = io.BytesIO()
    d.save(tampon)
    r = client.post("/documents", files={"fichier": (WORD, tampon.getvalue(), "application/octet-stream")},
                    data={"culture": "tomate", "saison": "printemps", "region": "Cap Bon"}, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()


def chercher(client, en_tetes, **critères):
    return client.post("/documents/recherche", json=critères, headers=en_tetes).json()


def test_liste_et_indexation(client, admin, guide_et_fiche):
    docs = {d["fichier"]: d for d in client.get("/documents", headers=admin).json()}
    assert docs[GUIDE.name]["statut"] == "indexe" and docs[GUIDE.name]["culture"] == "olivier"
    assert guide_et_fiche["type"] == "docx" and guide_et_fiche["statut"] == "indexe"


def test_reserve_admin_et_expert(client, agriculteur):
    assert client.get("/documents", headers=agriculteur).status_code == 403


def test_fichiers_refuses(client, admin):
    envoyer = lambda nom, contenu: client.post("/documents", files={"fichier": (nom, contenu, "application/octet-stream")},
                                               headers=admin).status_code
    assert envoyer("notes.txt", b"bonjour") == 422
    assert envoyer("faux.pdf", b"bonjour") == 422
    assert envoyer("faux.docx", b"%PDF-1.4") == 422
    assert envoyer(GUIDE.name, GUIDE.read_bytes()) == 409


def test_recherche_hybride(client, agriculteur):
    r = chercher(client, agriculteur, question="duvet blanc et taches brunes sur les feuilles de tomate")
    assert r[0]["source"] == WORD and r[0]["distance"] is not None and r[0]["score_bm25"] is not None


def test_recherche_mots_cles_et_semantique(client, agriculteur):
    assert chercher(client, agriculteur, question="Phytophthora", mode="mots_cles")[0]["source"] == WORD
    assert chercher(client, agriculteur, question="cycloconium", mode="mots_cles") == []
    r = chercher(client, agriculteur, question="sol bien drainé eau stagnante racines", mode="semantique", nb=2)
    assert r[0]["source"] == GUIDE.name


def test_filtres(client, agriculteur):
    q = "duvet blanc et taches brunes sur les feuilles de tomate"
    assert all(x["source"] != WORD for x in chercher(client, agriculteur, question=q, culture="olivier"))
    assert all(x["source"] != WORD for x in chercher(client, agriculteur, question=q, saison="hiver"))
    assert any(x["source"] == WORD for x in chercher(client, agriculteur, question=q, region="Cap Bon"))


def test_rag_dans_la_reponse(client, agriculteur):
    cid = conversation(client, agriculteur, culture="tomate")
    rep = poser(client, agriculteur, cid, "Duvet blanc et taches brunes sur les feuilles de tomate ?").json()["reponse"]
    assert rep["sources"][0]["source"] == WORD
    assert "Documents consultés" in rep["contenu"]
    assert "Extraits de documents agricoles" in RESEAU.derniere_demande["messages"][-1]["content"]


def test_reindexer_sans_doublons(client, admin, guide_et_fiche):
    avant = guide_et_fiche["nb_chunks"]
    r = client.post(f"/documents/{guide_et_fiche['id']}/reindexer", headers=admin).json()
    assert r["statut"] == "indexe" and r["nb_chunks"] == avant


class _Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        corps = ("<html><head><title>Irrigation goutte à goutte</title><script>var pub=1</script></head><body>"
                 "<nav>Menu Accueil Contact</nav><h1>Irrigation</h1><p>L'irrigation goutte à goutte économise "
                 "l'eau des oliviers en été, surtout dans le Sahel tunisien.</p><footer>copyright</footer>"
                 "</body></html>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):
        pass


def test_page_web(client, admin, agriculteur):
    serveur = http.server.HTTPServer(("127.0.0.1", 0), _Page)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{serveur.server_port}/irrigation"
    r = client.post("/documents/web", json={"url": url, "culture": "olivier", "saison": "ete"}, headers=admin)
    assert r.status_code == 201 and r.json()["titre"] == "Irrigation goutte à goutte" and r.json()["statut"] == "indexe"
    assert client.post("/documents/web", json={"url": url}, headers=admin).status_code == 409
    trouve = chercher(client, agriculteur, question="goutte à goutte", mode="mots_cles", nb=1)[0]
    assert trouve["source"] == url and "Menu" not in trouve["extrait"]        # menus et pieds de page retirés
    assert client.delete(f"/documents/{r.json()['id']}", headers=admin).status_code == 204
    assert all(x["source"] != url for x in chercher(client, agriculteur, question="goutte à goutte", mode="mots_cles"))
    serveur.shutdown()
    assert client.post("/documents/web", json={"url": "ftp://exemple.tn/page"}, headers=admin).status_code == 422

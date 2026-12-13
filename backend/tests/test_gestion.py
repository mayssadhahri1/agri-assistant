"""Gestion par l'administrateur (F6, F8) : comptes, parcelles, conversations, journal, réglages ;
et ajout d'une correction d'expert à la base de connaissances (F7)."""
from app.config import settings

from .conftest import conversation, nouveau_compte, photo_jpeg, poser


def test_modifier_un_compte(client, admin):
    _, u = nouveau_compte(client, admin)
    r = client.patch(f"/admin/users/{u['id']}", json={"nom": "Ali Ben Salah", "role": "expert", "langue": "ar",
                                                      "telephone": "+216 20 123 456"}, headers=admin)
    assert r.status_code == 200
    assert r.json()["nom"] == "Ali Ben Salah" and r.json()["role"] == "expert" and r.json()["telephone"] == "+21620123456"
    # email déjà pris par un autre compte -> 409 ; plus aucun contact -> 422
    assert client.patch(f"/admin/users/{u['id']}", json={"email": "admin@test.tn"}, headers=admin).status_code == 409
    assert client.patch(f"/admin/users/{u['id']}", json={"email": None, "telephone": None},
                        headers=admin).status_code == 422
    # le rôle d'un administrateur ne peut pas être retiré
    moi = client.get("/auth/me", headers=admin).json()
    assert client.patch(f"/admin/users/{moi['id']}", json={"role": "expert"}, headers=admin).status_code == 400
    # réservé à l'admin
    autre, _ = nouveau_compte(client, admin)
    assert client.patch(f"/admin/users/{u['id']}", json={"nom": "X"}, headers=autre).status_code == 403


def test_nouveau_mot_de_passe_par_l_admin(client, admin):
    _, u = nouveau_compte(client, admin)
    url = f"/admin/users/{u['id']}/mot-de-passe"
    assert client.post(url, json={"nouveau_mot_de_passe": "court"}, headers=admin).status_code == 422
    assert client.post(url, json={"nouveau_mot_de_passe": "nouveau2026"}, headers=admin).status_code == 200
    connexion = client.post("/auth/login/json", json={"identifiant": u["email"], "password": "nouveau2026"})
    assert connexion.status_code == 200


def test_liste_des_comptes_avec_activite(client, admin):
    en_tetes, u = nouveau_compte(client, admin)
    cid = conversation(client, en_tetes, culture="tomate")
    poser(client, en_tetes, cid, "Feuilles jaunes ?")
    compte = next(c for c in client.get("/admin/users", headers=admin).json() if c["id"] == u["id"])
    assert compte["nb_parcelles"] == 1 and compte["nb_questions"] == 1 and compte["derniere_activite"]


def test_supprimer_un_compte_et_ses_donnees(client, admin):
    en_tetes, u = nouveau_compte(client, admin)
    cid = conversation(client, en_tetes, culture="olivier")
    poser(client, en_tetes, cid, "Taches ?", [photo_jpeg()])
    moi = client.get("/auth/me", headers=admin).json()
    assert client.delete(f"/admin/users/{moi['id']}", headers=admin).status_code == 400
    assert client.delete(f"/admin/users/{u['id']}", headers=admin).status_code == 204
    assert client.get(f"/admin/users/{u['id']}", headers=admin).status_code == 404
    assert all(c["id"] != cid for c in client.get("/admin/conversations", headers=admin).json())
    assert client.delete(f"/admin/users/{u['id']}", headers=admin).status_code == 404


def test_parcelles_et_conversations_vues_par_l_admin(client, admin):
    en_tetes, u = nouveau_compte(client, admin)
    cid = conversation(client, en_tetes, culture="agrumes", latitude=35.8, longitude=10.6)
    poser(client, en_tetes, cid, "Les citrons tombent avant de mûrir", [photo_jpeg()])
    parcelles = client.get("/admin/parcelles?culture=agrumes", headers=admin).json()
    p = next(x for x in parcelles if x["proprietaire"]["id"] == u["id"])
    assert p["gps"] is True and p["nb_questions"] == 1 and p["nb_conversations"] == 1
    assert all(x["culture"] == "agrumes" for x in parcelles)

    convs = client.get("/admin/conversations?q=citrons", headers=admin).json()
    c = next(x for x in convs if x["id"] == cid)
    assert c["agriculteur"]["nom"] == u["nom"] and c["culture"] == "agrumes" and c["avec_photos"] is True
    assert c["derniere_question"].startswith("Les citrons")
    assert client.get("/admin/conversations?q=introuvable-xyz", headers=admin).json() == []
    # l'admin lit et supprime la conversation complète
    assert len(client.get(f"/conversations/{cid}", headers=admin).json()["messages"]) == 2
    # supprimer la parcelle garde la conversation
    assert client.delete(f"/admin/parcelles/{p['id']}", headers=admin).status_code == 204
    assert client.get(f"/conversations/{cid}", headers=admin).status_code == 200
    assert client.get("/admin/parcelles", headers=en_tetes).status_code == 403


def test_journal_de_l_agent(client, admin, agriculteur):
    cid = conversation(client, agriculteur)
    poser(client, agriculteur, cid, "Quand tailler les oliviers ?")
    journal = client.get("/admin/journal", headers=admin).json()
    assert {"historique", "rag", "vlm"} <= {t["outil"] for t in journal}
    assert journal[0]["question"] and journal[0]["conversation_id"]
    assert all(t["outil"] == "vlm" for t in client.get("/admin/journal?outil=vlm", headers=admin).json())
    assert all(not t["succes"] for t in client.get("/admin/journal?echecs=true", headers=admin).json())


def test_reglages_de_l_assistant(client, admin):
    avant = client.get("/admin/parametres", headers=admin).json()
    assert avant["vlm_modele"] == settings.vlm_modele and avant["ollama"] is True
    r = client.patch("/admin/parametres", json={"seuil_confiance": 0.7, "rag_nb_passages": 5, "rag_actif": False},
                     headers=admin)
    assert r.status_code == 200 and r.json()["seuil_confiance"] == 0.7 and r.json()["rag_actif"] is False
    assert settings.seuil_confiance == 0.7 and settings.rag_nb_passages == 5     # appliqué tout de suite
    assert r.json()["modifie_par"] == "Admin test"
    assert client.patch("/admin/parametres", json={"vlm_modele": "modele-absent:1b"}, headers=admin).status_code == 422
    assert client.patch("/admin/parametres", json={"seuil_confiance": 2}, headers=admin).status_code == 422
    # remis comme avant pour les autres tests
    client.patch("/admin/parametres", json={k: avant[k] for k in ("seuil_confiance", "rag_nb_passages", "rag_actif")},
                 headers=admin)


def test_correction_d_expert_ajoutee_a_la_base(client, admin, agriculteur, expert):
    cid = conversation(client, agriculteur, culture="olivier")
    mid = poser(client, agriculteur, cid, "Des taches rondes grises sur les feuilles").json()["reponse"]["id"]
    client.post(f"/conversations/{cid}/messages/{mid}/avis", json={"utile": False}, headers=agriculteur)
    d = next(x for x in client.get("/expert/dossiers", headers=expert).json() if x["reponse"]["id"] == mid)
    url = f"/expert/dossiers/{d['id']}/base"
    assert client.post(url, headers=expert).status_code == 409            # pas encore traité
    client.patch(f"/expert/dossiers/{d['id']}", headers=expert,
                 json={"decision": "corrige", "correction": "C'est l'œil de paon : traiter au cuivre après la pluie."})
    r = client.post(url, headers=expert)
    assert r.status_code == 200 and r.json()["dans_base"] is True
    assert client.post(url, headers=expert).status_code == 409            # déjà dans la base
    doc = next(x for x in client.get("/documents", headers=admin).json() if x["theme"] == "correction d'expert")
    assert doc["culture"] == "olivier" and doc["statut"] == "indexe" and doc["nb_chunks"] >= 1
    trouves = client.post("/documents/recherche", json={"question": "œil de paon cuivre", "culture": "olivier"},
                          headers=agriculteur).json()
    assert any("paon" in t["extrait"] for t in trouves)


def test_export_pour_le_finetuning(client, admin, agriculteur, expert):
    import json
    cid = conversation(client, agriculteur, culture="tomate")
    mid = poser(client, agriculteur, cid, "Taches brunes sur les feuilles de tomate", [photo_jpeg()]).json()["reponse"]["id"]
    client.post(f"/conversations/{cid}/messages/{mid}/avis", json={"utile": False}, headers=agriculteur)
    d = next(x for x in client.get("/expert/dossiers", headers=expert).json() if x["reponse"]["id"] == mid)
    client.patch(f"/expert/dossiers/{d['id']}", json={"decision": "corrige", "correction": "Mildiou : traiter au cuivre."},
                 headers=expert)
    r = client.get("/expert/export-finetuning", headers=expert)
    assert r.status_code == 200 and "corrections_experts.jsonl" in r.headers["content-disposition"]
    lignes = [json.loads(x) for x in r.text.splitlines()]
    ligne = next(x for x in lignes if x["id"] == d["id"])
    assert ligne["reponse"] == "Mildiou : traiter au cuivre." and ligne["culture"] == "tomate"
    assert ligne["question"].startswith("Taches brunes") and ligne["photos"][0].startswith("/uploads/")
    assert client.get("/expert/export-finetuning", headers=agriculteur).status_code == 403


def test_position_arrondie_envoyee_a_open_meteo():
    """Confidentialité : Open-Meteo reçoit la position à 2 décimales, pas la position exacte."""
    from app.services import meteo
    from .conftest import RESEAU
    meteo._cache_meteo = None
    try:
        meteo.lire_meteo(35.825603, 10.636991)
    except meteo.MeteoIndisponible:
        pass
    url = RESEAU.urls_meteo[-1]
    assert "latitude=35.83" in url and "longitude=10.64" in url and "35.825603" not in url

"""Comptes (F6) : inscription validée par l'admin, connexion, profil, mot de passe."""
from app import models
from app.database import SessionLocal
from app.security import create_reset_token

from .conftest import nouveau_compte


def inscrire(client, email, role="agriculteur", password="motdepasse1"):
    return client.post("/auth/register", json={"nom": "Nouvel agriculteur", "email": email,
                                               "password": password, "role": role})


def connecter(client, email, password="motdepasse1"):
    return client.post("/auth/login/json", json={"identifiant": email, "password": password})


def test_inscription_en_attente_puis_validee(client, admin):
    r = inscrire(client, "attente@test.tn")
    assert r.status_code == 201 and r.json()["statut"] == "en_attente"
    assert connecter(client, "attente@test.tn").status_code == 403          # pas encore validé
    assert client.patch(f"/admin/users/{r.json()['id']}/valider", headers=admin).status_code == 200
    assert connecter(client, "attente@test.tn").status_code == 200


def test_inscription_refusee(client, admin):
    r = inscrire(client, "refus@test.tn")
    client.patch(f"/admin/users/{r.json()['id']}/refuser", headers=admin)
    assert connecter(client, "refus@test.tn").status_code == 403


def test_inscription_doublon_et_mot_de_passe_faible(client):
    inscrire(client, "double@test.tn")
    assert inscrire(client, "double@test.tn").status_code == 409
    assert inscrire(client, "faible@test.tn", password="abcdefgh").status_code == 422   # pas de chiffre


def test_admin_non_autorise_a_l_inscription(client):
    assert inscrire(client, "pirate@test.tn", role="admin").status_code == 422


def test_mauvais_mot_de_passe(client):
    assert connecter(client, "admin@test.tn", "mauvais123").status_code == 401


def test_profil(client, agriculteur):
    assert client.get("/auth/me", headers=agriculteur).json()["role"] == "agriculteur"
    r = client.patch("/auth/me", json={"langue": "ar", "nom": "Nouveau nom"}, headers=agriculteur)
    assert r.status_code == 200 and r.json()["langue"] == "ar"
    assert client.get("/auth/me").status_code == 401


def test_changer_mot_de_passe(client, admin):
    en_tetes, u = nouveau_compte(client, admin)
    r = client.post("/auth/me/mot-de-passe", json={"ancien_mot_de_passe": "motdepasse1",
                                                   "nouveau_mot_de_passe": "nouveau2024"}, headers=en_tetes)
    assert r.status_code == 200
    assert connecter(client, u["email"], "nouveau2024").status_code == 200
    assert connecter(client, u["email"]).status_code == 401


def test_mot_de_passe_oublie(client, admin):
    _, u = nouveau_compte(client, admin)
    # Toujours 202, même pour un email inconnu (on ne révèle pas qui a un compte)
    assert client.post("/auth/mot-de-passe-oublie", json={"email": "inconnu@test.tn"}).status_code == 202
    assert client.post("/auth/mot-de-passe-oublie", json={"email": u["email"]}).status_code == 202
    with SessionLocal() as db:
        token = create_reset_token(db.get(models.User, u["id"]))
    r = client.post("/auth/reinitialiser-mot-de-passe", json={"token": token, "nouveau_mot_de_passe": "oublie2024"})
    assert r.status_code == 200
    assert connecter(client, u["email"], "oublie2024").status_code == 200
    # Le lien ne sert qu'une fois
    r = client.post("/auth/reinitialiser-mot-de-passe", json={"token": token, "nouveau_mot_de_passe": "encore2024"})
    assert r.status_code == 400


def test_admin_cree_un_expert(client, admin):
    r = client.post("/admin/users", json={"nom": "Dr Expert", "email": "dr.expert@test.tn",
                                          "password": "motdepasse1"}, headers=admin)
    assert r.status_code == 201 and (r.json()["role"], r.json()["statut"]) == ("expert", "valide")
    assert client.post("/admin/users", json={"nom": "Dr Expert", "email": "dr.expert@test.tn",
                                             "password": "motdepasse1"}, headers=admin).status_code == 409
    expert = {"Authorization": "Bearer " + connecter(client, "dr.expert@test.tn").json()["access_token"]}
    assert client.post("/admin/users", json={"nom": "Autre", "email": "x@test.tn", "password": "motdepasse1"},
                       headers=expert).status_code == 403


def test_desactiver_et_reactiver(client, admin):
    en_tetes, u = nouveau_compte(client, admin)
    assert client.patch(f"/admin/users/{u['id']}/desactiver", headers=admin).json()["actif"] is False
    assert client.get("/parcelles", headers=en_tetes).status_code == 401
    client.patch(f"/admin/users/{u['id']}/reactiver", headers=admin)
    assert client.get("/parcelles", headers=en_tetes).status_code == 200
    assert client.patch("/admin/users/1/desactiver", headers=admin).status_code == 400   # pas un admin

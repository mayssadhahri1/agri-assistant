"""Parcelles (F5), journal des traitements et météo (F3)."""
from datetime import date, timedelta

from .conftest import RESEAU, nouveau_compte


def creer(client, en_tetes, **champs):
    return client.post("/parcelles", json={"nom": "Oliveraie", "culture": "olivier", **champs}, headers=en_tetes)


def test_crud_parcelle(client, agriculteur):
    r = creer(client, agriculteur, surface_ha=2.5)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.patch(f"/parcelles/{pid}", json={"nom": "Oliveraie nord"}, headers=agriculteur).json()["nom"] == "Oliveraie nord"
    assert any(p["id"] == pid for p in client.get("/parcelles", headers=agriculteur).json())
    assert client.delete(f"/parcelles/{pid}", headers=agriculteur).status_code == 204
    assert client.get(f"/parcelles/{pid}", headers=agriculteur).status_code == 404


def test_parcelle_d_un_autre_compte(client, admin, agriculteur):
    pid = creer(client, agriculteur).json()["id"]
    autre, _ = nouveau_compte(client, admin)
    assert client.get(f"/parcelles/{pid}", headers=autre).status_code == 404


def test_culture_inconnue(client, agriculteur):
    assert creer(client, agriculteur, culture="cactus").status_code == 422


def test_meteo_et_risques(client, agriculteur):
    pid = creer(client, agriculteur, latitude=35.83, longitude=10.64).json()["id"]
    r = client.get(f"/parcelles/{pid}/meteo", headers=agriculteur)
    assert r.status_code == 200
    m = r.json()
    assert len(m["jours"]) == 3 and m["humidite"] == 88
    assert any("pulvériser" in c for c in m["conseils"])                   # pluie prévue
    assert m["risques"][0]["maladie"].startswith("Œil de paon")             # olivier + humidité + pluie


def test_meteo_gardee_en_cache(client, agriculteur):
    pid = creer(client, agriculteur, latitude=36.0, longitude=10.0).json()["id"]
    client.get(f"/parcelles/{pid}/meteo", headers=agriculteur)
    client.get(f"/parcelles/{pid}/meteo", headers=agriculteur)
    assert RESEAU.appels_meteo == 1


def test_meteo_sans_gps_ou_en_panne(client, agriculteur):
    sans = creer(client, agriculteur).json()["id"]
    assert client.get(f"/parcelles/{sans}/meteo", headers=agriculteur).status_code == 400
    pid = creer(client, agriculteur, latitude=34.0, longitude=9.0).json()["id"]
    RESEAU.meteo_en_panne = True
    assert client.get(f"/parcelles/{pid}/meteo", headers=agriculteur).status_code == 503


def test_journal_des_traitements(client, agriculteur):
    pid = creer(client, agriculteur).json()["id"]
    il_y_a_14 = (date.today() - timedelta(days=14)).isoformat()
    t1 = client.post(f"/parcelles/{pid}/traitements", json={"date": il_y_a_14, "type": "fongicide",
                                                            "produit": "bouillie bordelaise"}, headers=agriculteur)
    assert t1.status_code == 201
    client.post(f"/parcelles/{pid}/traitements", json={"date": date.today().isoformat(), "type": "irrigation"},
                headers=agriculteur)
    futur = (date.today() + timedelta(days=2)).isoformat()
    assert client.post(f"/parcelles/{pid}/traitements", json={"date": futur, "type": "taille"},
                       headers=agriculteur).status_code == 422
    liste = client.get(f"/parcelles/{pid}/traitements", headers=agriculteur).json()
    assert [t["type"] for t in liste] == ["irrigation", "fongicide"]
    assert client.delete(f"/parcelles/{pid}/traitements/{t1.json()['id']}", headers=agriculteur).status_code == 204
    assert len(client.get(f"/parcelles/{pid}/traitements", headers=agriculteur).json()) == 1

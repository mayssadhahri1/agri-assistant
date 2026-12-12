"""Tableau de bord admin (F8) : comptes et statistiques."""
from .conftest import conversation, nouveau_compte, poser


def test_liste_des_comptes_en_attente(client, admin):
    r = client.post("/auth/register", json={"nom": "En attente", "email": "liste@test.tn", "password": "motdepasse1"})
    attente = client.get("/admin/users?statut=en_attente", headers=admin).json()
    assert any(u["id"] == r.json()["id"] for u in attente)


def test_statistiques(client, admin, agriculteur):
    cid = conversation(client, agriculteur, culture="tomate", latitude=36.0, longitude=10.0)
    poser(client, agriculteur, cid, "Taches ?")
    st = client.get("/admin/stats", headers=admin).json()
    for cle in ("comptes", "parcelles", "conversations", "questions", "photos", "satisfaction", "expert",
                "assistant", "documents"):
        assert cle in st
    assert st["assistant"]["maladies_frequentes"][0]["diagnostic"] == "Carence en azote"
    noms = [o["outil"] for o in st["assistant"]["outils"]]
    assert noms[:2] == ["historique", "meteo"] and "vlm" in noms


def test_stats_reservees_a_l_admin(client, admin):
    expert, _ = nouveau_compte(client, admin, "expert")
    assert client.get("/admin/stats", headers=expert).status_code == 403

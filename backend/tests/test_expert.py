"""Avis de l'agriculteur et file de l'expert (F7)."""
from .conftest import conversation, poser


def test_avis_et_correction_par_l_expert(client, agriculteur, expert, admin):
    cid = conversation(client, agriculteur, culture="olivier")
    r = poser(client, agriculteur, cid, "Pourquoi les feuilles jaunissent ?").json()
    mid, qid = r["reponse"]["id"], r["message"]["id"]
    avis = f"/conversations/{cid}/messages/{mid}/avis"

    assert client.post(avis, json={"utile": True}).status_code == 401
    assert client.post(f"/conversations/{cid}/messages/{qid}/avis", json={"utile": True},
                       headers=agriculteur).status_code == 400                  # pas une réponse
    assert client.post(avis, json={"utile": True}, headers=expert).status_code == 404
    r = client.post(avis, json={"utile": False, "commentaire": "Pas clair"}, headers=agriculteur)
    assert r.status_code == 200 and r.json()["envoye_a_expert"] is True

    assert client.get("/expert/dossiers", headers=agriculteur).status_code == 403
    dossiers = client.get("/expert/dossiers", headers=expert).json()
    d = next(x for x in dossiers if x["reponse"]["id"] == mid)
    assert d["motif"] == "avis_negatif" and d["culture"] == "olivier" and d["avis"][0]["commentaire"] == "Pas clair"

    assert client.patch(f"/expert/dossiers/{d['id']}", json={"decision": "corrige"}, headers=expert).status_code == 422
    r = client.patch(f"/expert/dossiers/{d['id']}", json={"decision": "corrige", "correction": "Apporter de l'azote"},
                     headers=expert)
    assert r.status_code == 200 and r.json()["statut"] == "corrige"
    assert client.patch(f"/expert/dossiers/{d['id']}", json={"decision": "valide"}, headers=expert).status_code == 409

    message = next(m for m in client.get(f"/conversations/{cid}", headers=agriculteur).json()["messages"]
                   if m["id"] == mid)
    assert message["avis_utile"] is False
    assert message["verification"]["correction"] == "Apporter de l'azote"
    assert len(client.get("/expert/dossiers?statut=tous", headers=expert).json()) >= 1
    assert client.get("/admin/stats", headers=admin).json()["expert"]["corrige"] >= 1


def test_avis_modifiable_un_seul_dossier(client, agriculteur, expert):
    cid = conversation(client, agriculteur)
    mid = poser(client, agriculteur, cid, "Question").json()["reponse"]["id"]
    for _ in range(2):
        client.post(f"/conversations/{cid}/messages/{mid}/avis", json={"utile": False}, headers=agriculteur)
    dossiers = client.get("/expert/dossiers", headers=expert).json()
    assert sum(1 for d in dossiers if d["reponse"]["id"] == mid) == 1

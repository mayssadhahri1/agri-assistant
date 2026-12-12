"""Sécurité (étape 15) : en-têtes, anti force brute, jetons, clé JWT en production."""
import os
import subprocess
import sys
from pathlib import Path


def test_entetes_de_securite(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_anti_force_brute(client, admin):
    client.post("/admin/users", json={"nom": "Cible", "email": "cible@test.tn", "password": "motdepasse1",
                                      "role": "agriculteur"}, headers=admin)
    codes = [client.post("/auth/login/json", json={"identifiant": "cible@test.tn", "password": "mauvais123"}).status_code
             for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert client.post("/auth/login/json", json={"identifiant": "cible@test.tn",
                                                 "password": "motdepasse1"}).status_code == 429
    assert client.post("/auth/login/json", json={"identifiant": "admin@test.tn",
                                                 "password": "Admin1234"}).status_code == 200


def test_jeton_invalide(client):
    assert client.get("/auth/me", headers={"Authorization": "Bearer faux.jeton.ici"}).status_code == 401


def test_cle_jwt_faible_refusee_en_production():
    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "ENVIRONNEMENT": "prod", "JWT_SECRET": "dev-secret-a-changer",
           "PYTHONPATH": os.pathsep.join([str(backend / "tests" / "fakes"), str(backend)])}
    r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=backend, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "JWT_SECRET trop faible" in r.stderr

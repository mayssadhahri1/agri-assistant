"""Prépare la base de données et crée (ou met à jour) un administrateur.

    python creer_admin.py                               # ADMIN_EMAIL / ADMIN_PASSWORD, sinon admin@agri.tn / Admin1234
    python creer_admin.py mon@email.com MonMotDePasse1

1. Crée toutes les tables manquantes (MySQL, PostgreSQL ou SQLite).
2. MySQL seulement : met à jour les anciennes bases (créées avec schema.sql ou une étape précédente) :
   nouvelles colonnes, colonnes rendues facultatives, index unique. Les anciens comptes restent utilisables.
3. Crée le compte administrateur (ou le remet admin + validé s'il existe déjà).
On peut le relancer sans risque : il ne refait que ce qui manque.
"""
import os
import sys

from sqlalchemy import inspect, select, text

from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password

email = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ADMIN_EMAIL", "admin@agri.tn")).strip().lower()
password = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("ADMIN_PASSWORD", "Admin1234")

# --- 1. Toutes les tables (users, parcelles, conversations, feedbacks, expert_validations, documents...) ---
Base.metadata.create_all(engine)
print(f"Base {engine.dialect.name} : tables prêtes.")


def colonnes(table: str) -> dict:
    return {c["name"]: c for c in inspect(engine).get_columns(table)}


# --- 2. Anciennes bases MySQL (les nouvelles bases ont déjà tout grâce à create_all) ---
if engine.dialect.name == "mysql":
    with engine.begin() as conn:
        # Étape 4 : validation des comptes
        users = colonnes("users")
        if "statut" not in users:
            conn.execute(text("ALTER TABLE users ADD COLUMN statut ENUM('en_attente','valide','refuse') "
                              "NOT NULL DEFAULT 'en_attente' AFTER actif"))
            conn.execute(text("UPDATE users SET statut = 'valide'"))   # les anciens comptes restent utilisables
            print("Colonne statut ajoutée (comptes existants marqués 'valide').")
        if "valide_par" not in users:
            conn.execute(text("ALTER TABLE users ADD COLUMN valide_par INT NULL AFTER statut"))
        if "valide_le" not in users:
            conn.execute(text("ALTER TABLE users ADD COLUMN valide_le DATETIME NULL AFTER valide_par"))

        # Étape 7 : file de l'expert
        ev = colonnes("expert_validations")
        if "motif" not in ev:
            conn.execute(text("ALTER TABLE expert_validations ADD COLUMN motif "
                              "ENUM('confiance_basse','avis_negatif') NULL AFTER statut"))
        if "traite_le" not in ev:
            conn.execute(text("ALTER TABLE expert_validations ADD COLUMN traite_le DATETIME NULL AFTER correction"))
        if not any(i.get("unique") and i["column_names"] == ["message_id"]
                   for i in inspect(engine).get_indexes("expert_validations")):
            conn.execute(text("ALTER TABLE expert_validations ADD UNIQUE KEY uq_validation_message (message_id)"))

        # Étape 8 : sources des réponses
        ms = colonnes("message_sources")
        if not ms["document_id"]["nullable"]:
            conn.execute(text("ALTER TABLE message_sources MODIFY document_id INT NULL"))
        if "source" not in ms:
            conn.execute(text("ALTER TABLE message_sources ADD COLUMN source VARCHAR(255) NULL AFTER document_id"))

        # Étape 13 : saison des documents
        if "saison" not in colonnes("documents"):
            conn.execute(text("ALTER TABLE documents ADD COLUMN saison VARCHAR(20) NULL AFTER region"))
    print("Anciennes tables MySQL mises à jour.")

for etape, tables in ((7, "feedbacks, expert_validations"), (8, "message_sources"), (9, "agent_traces"),
                      (11, "documents"), (12, "traitements"), (13, "documents.saison")):
    print(f"Table de l'étape {etape} prête ({tables}).")

# --- 3. Compte administrateur ---
with SessionLocal() as db:
    admin = db.scalar(select(User).where(User.email == email))
    if admin is None:
        admin = User(nom="Administrateur", email=email, password_hash=hash_password(password))
        db.add(admin)
        print(f"Administrateur créé : {email}")
    else:
        admin.password_hash = hash_password(password)
        print(f"Compte {email} mis à jour en administrateur")
    admin.role = "admin"
    admin.statut = "valide"
    admin.actif = True
    db.commit()

print(f"Connexion Swagger : username = {email} / password = {password}")

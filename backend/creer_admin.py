"""Prépare la base pour la validation des comptes et crée un administrateur.

    python creer_admin.py                               # admin@agri.tn / Admin1234
    python creer_admin.py mon@email.com MonMotDePasse1

1. Ajoute les colonnes statut / valide_par / valide_le à la table users (si absentes).
   Les comptes qui existaient déjà sont marqués "valide" pour ne pas les bloquer.
   Crée les tables manquantes (feedbacks, expert_validations, message_sources, agent_traces…) et leurs nouvelles colonnes.
2. Crée le compte administrateur (ou le remet admin + validé s'il existe déjà).
"""
import sys

from sqlalchemy import inspect, select, text

from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password

email = (sys.argv[1] if len(sys.argv) > 1 else "admin@agri.tn").strip().lower()
password = sys.argv[2] if len(sys.argv) > 2 else "Admin1234"

# --- 1. Migration : nouvelles colonnes dans users ---
colonnes = {c["name"] for c in inspect(engine).get_columns("users")}
with engine.begin() as conn:
    if "statut" not in colonnes:
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN statut ENUM('en_attente','valide','refuse') "
            "NOT NULL DEFAULT 'en_attente' AFTER actif"
        ))
        # Les anciens comptes restent utilisables
        conn.execute(text("UPDATE users SET statut = 'valide'"))
        print("Colonne statut ajoutée (comptes existants marqués 'valide').")
    if "valide_par" not in colonnes:
        conn.execute(text("ALTER TABLE users ADD COLUMN valide_par INT NULL AFTER statut"))
    if "valide_le" not in colonnes:
        conn.execute(text("ALTER TABLE users ADD COLUMN valide_le DATETIME NULL AFTER valide_par"))

# Tables manquantes (ex. feedbacks, expert_validations pour l'étape 7)
Base.metadata.create_all(engine)

# Colonnes ajoutées à expert_validations à l'étape 7 (si la table venait de schema.sql)
colonnes = {c["name"] for c in inspect(engine).get_columns("expert_validations")}
with engine.begin() as conn:
    if "motif" not in colonnes:
        conn.execute(text("ALTER TABLE expert_validations ADD COLUMN motif "
                          "ENUM('confiance_basse','avis_negatif') NULL AFTER statut"))
    if "traite_le" not in colonnes:
        conn.execute(text("ALTER TABLE expert_validations ADD COLUMN traite_le DATETIME NULL AFTER correction"))
    # Une seule vérification par réponse : index unique sur message_id
    deja_unique = any(i.get("unique") and i["column_names"] == ["message_id"]
                      for i in inspect(engine).get_indexes("expert_validations"))
    if not deja_unique:
        conn.execute(text("ALTER TABLE expert_validations ADD UNIQUE KEY uq_validation_message (message_id)"))
print("Tables de l'étape 7 prêtes (feedbacks, expert_validations).")

# Étape 8 (F2) : message_sources garde les extraits de documents utilisés pour chaque réponse.
# Si la table venait de schema.sql, document_id était obligatoire et la colonne source manquait.
colonnes = {c["name"]: c for c in inspect(engine).get_columns("message_sources")}
with engine.begin() as conn:
    if not colonnes["document_id"]["nullable"]:
        conn.execute(text("ALTER TABLE message_sources MODIFY document_id INT NULL"))
    if "source" not in colonnes:
        conn.execute(text("ALTER TABLE message_sources ADD COLUMN source VARCHAR(255) NULL AFTER document_id"))
print("Table de l'étape 8 prête (message_sources).")
print("Table de l'étape 9 prête (agent_traces).")  # créée par create_all si absente
print("Table de l'étape 11 prête (documents).")
print("Table de l'étape 12 prête (traitements).")

# Étape 13 : saison des documents (filtres de la recherche)
colonnes = {c["name"] for c in inspect(engine).get_columns("documents")}
with engine.begin() as conn:
    if "saison" not in colonnes:
        conn.execute(text("ALTER TABLE documents ADD COLUMN saison VARCHAR(20) NULL AFTER region"))
print("Table de l'étape 13 prête (documents.saison).")

# --- 2. Compte administrateur ---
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

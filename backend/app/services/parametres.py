"""F8 : réglages de l'assistant modifiables depuis le dashboard (« gérer les modèles »).

Les valeurs sont gardées dans la table `parametres` et appliquées à `settings` :
- au démarrage du serveur (elles remplacent celles du fichier .env) ;
- tout de suite après une modification (pas besoin de redémarrer).
"""
from datetime import datetime

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Parametre

# Réglages modifiables et leur type
MODIFIABLES: dict[str, type] = {
    "vlm_modele": str,
    "seuil_confiance": float,
    "rag_actif": bool,
    "rag_nb_passages": int,
    "vlm_max_mots": int,
}


def _convertir(cle: str, texte: str):
    genre = MODIFIABLES[cle]
    if genre is bool:
        return texte.lower() in ("1", "true", "oui")
    return genre(texte)


def appliquer(db: Session) -> None:
    """Charge les réglages enregistrés dans settings (valeur illisible = ignorée)."""
    for p in db.query(Parametre).all():
        if p.cle in MODIFIABLES:
            try:
                setattr(settings, p.cle, _convertir(p.cle, p.valeur))
            except ValueError:
                pass


def enregistrer(db: Session, valeurs: dict, admin_id: int) -> None:
    """Enregistre les réglages envoyés et les applique tout de suite."""
    for cle, valeur in valeurs.items():
        if cle not in MODIFIABLES or valeur is None:
            continue
        ligne = db.get(Parametre, cle) or Parametre(cle=cle)
        ligne.valeur = str(valeur).lower() if isinstance(valeur, bool) else str(valeur)
        ligne.modifie_par = admin_id
        ligne.modifie_le = datetime.now()
        db.add(ligne)
        setattr(settings, cle, valeur)
    db.commit()


def derniere_modification(db: Session) -> Parametre | None:
    return db.query(Parametre).order_by(Parametre.modifie_le.desc()).first()

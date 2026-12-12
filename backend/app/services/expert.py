"""F7 : envoyer une réponse de l'assistant à un expert."""
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ExpertValidation, Message


def confiance_trop_basse(confiance: float | None) -> bool:
    """Sans confiance ou sous le seuil (SEUIL_CONFIANCE, 0,5 par défaut) : l'expert doit vérifier."""
    return confiance is None or confiance < settings.seuil_confiance


def envoyer_a_expert(db: Session, reponse: Message, motif: str) -> ExpertValidation:
    """Ajoute la réponse dans la file de l'expert (une seule fois par réponse).

    Si l'expert a déjà validé la réponse et que l'agriculteur dit ensuite qu'elle ne l'aide pas,
    le dossier repart « en_attente » pour un nouvel examen.
    """
    dossier = reponse.validation
    if dossier is None:
        dossier = ExpertValidation(message_id=reponse.id, motif=motif)
        db.add(dossier)
        reponse.validation = dossier
    elif motif == "avis_negatif" and dossier.statut == "valide":
        dossier.statut = "en_attente"
        dossier.motif = motif
        dossier.traite_le = None
    return dossier

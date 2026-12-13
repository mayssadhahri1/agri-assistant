"""Base de connaissances fournie avec le projet : une fiche par culture, en français et en arabe (cahier § 7.2)."""
from pathlib import Path

from app.database import SessionLocal
from app.models import CULTURES, Document
from app.services import base_documents
from app.services.extraction import extraire_docx

VRAI_DOSSIER = Path(__file__).resolve().parents[1] / "documents" / "agriculture"


def test_catalogue_couvre_les_cultures_et_les_deux_langues():
    base_documents.DOSSIER_DOCUMENTS, ancien = VRAI_DOSSIER, base_documents.DOSSIER_DOCUMENTS
    try:
        infos = base_documents.catalogue()
    finally:
        base_documents.DOSSIER_DOCUMENTS = ancien
    assert all((VRAI_DOSSIER / f).exists() for f in infos)
    assert {i["culture"] for i in infos.values()} == set(CULTURES) - {"autre"}
    assert {i["langue"] for i in infos.values()} == {"fr", "ar"}


def test_fiche_arabe_lisible():
    pages = extraire_docx(VRAI_DOSSIER / "guide_olivier_ar.docx", "guide_olivier_ar.docx")
    texte = " ".join(p["text"] for p in pages)
    assert "عين الطاووس" in texte and "ذبابة الزيتون" in texte


def test_synchroniser_remplit_culture_et_langue(tmp_path):
    import shutil
    for f in ("catalogue.json", "guide_ble.docx", "guide_olivier_ar.docx"):
        shutil.copy(VRAI_DOSSIER / f, tmp_path / f)
    base_documents.DOSSIER_DOCUMENTS, ancien = tmp_path, base_documents.DOSSIER_DOCUMENTS
    try:
        with SessionLocal() as db:
            base_documents.synchroniser(db)
            docs = {d.fichier: d for d in db.query(Document).filter(Document.fichier.in_(
                ["guide_ble.docx", "guide_olivier_ar.docx"])).all()}
            assert docs["guide_ble.docx"].culture == "ble" and docs["guide_ble.docx"].type == "docx"
            assert docs["guide_olivier_ar.docx"].langue == "ar"
            for d in docs.values():
                db.delete(d)
            db.commit()
    finally:
        base_documents.DOSSIER_DOCUMENTS = ancien

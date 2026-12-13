"""Évaluation du modèle de maladies (cahier des charges § 8) : accuracy, F1-score, matrice de confusion.
Objectif du cahier : F1 ≥ 85 % sur le jeu de test.

    python evaluation/evaluer_maladies.py --images chemin/vers/test
    python evaluation/evaluer_maladies.py --images chemin/vers/test --modele chemin/vers/modele_maladies

--images : un dossier par classe (ex. test/Tomato___Late_blight/*.jpg, test/Olive___peacock_spot/*.jpg),
           le même découpage que dans le notebook d'entraînement (jeu de test jamais vu à l'entraînement).
--modele : modèle Hugging Face ou dossier local (par défaut : celui du .env, MALADIE_MODELE).
Le nom de la classe prédite est rapproché du nom du dossier (mots en commun) quand ils diffèrent un peu.
"""
import argparse
import json
import re
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER))
from metriques import classification  # noqa: E402

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDES = {"with", "leaf", "leaves", "and", "the", "plant", "disease", "spot"}


def jetons(nom: str) -> set[str]:
    return {m for m in re.split(r"[^a-z0-9]+", nom.lower()) if m and m not in VIDES} or {nom.lower()}


def rapprocher(etiquette: str, classes: list[str]) -> str:
    """Classe du dossier la plus proche de l'étiquette du modèle (indice de Jaccard sur les mots)."""
    if etiquette in classes:
        return etiquette
    j = jetons(etiquette)
    meilleure = max(classes, key=lambda c: len(j & jetons(c)) / len(j | jetons(c)))
    return meilleure if j & jetons(meilleure) else f"autre ({etiquette})"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--images", required=True)
    p.add_argument("--modele", default="")
    p.add_argument("--limite", type=int, default=0, help="images max par classe (0 = toutes)")
    a = p.parse_args()
    if not a.modele:
        sys.path.insert(0, str(DOSSIER.parent / "backend"))
        from app.config import settings
        a.modele = settings.maladie_modele
    from PIL import Image
    from transformers import pipeline

    racine = Path(a.images)
    classes = sorted(d.name for d in racine.iterdir() if d.is_dir())
    if not classes:
        raise SystemExit(f"Aucun dossier de classe dans {racine}")
    pipe = pipeline("image-classification", model=a.modele, device=-1)
    vrais, predits = [], []
    for c in classes:
        images = sorted(f for f in (racine / c).iterdir() if f.suffix.lower() in EXTENSIONS)
        if a.limite:
            images = images[:a.limite]
        for f in images:
            etiquette = pipe(Image.open(f).convert("RGB"), top_k=1)[0]["label"]
            vrais.append(c)
            predits.append(rapprocher(etiquette, classes))
        print(f"{c:45} {len(images)} images")

    r = classification(vrais, predits)
    lignes = [f"# Évaluation du modèle de maladies — {a.modele}", "", f"{len(vrais)} images, {len(classes)} classes.", "",
              f"- Accuracy : **{r['accuracy'] * 100:.1f} %**",
              f"- F1 macro : **{r['f1_macro'] * 100:.1f} %** (objectif ≥ 85 % : "
              f"{'atteint' if r['f1_macro'] >= 0.85 else 'non atteint'})", "", "## F1 par classe", "",
              "| Classe | F1 |", "|---|---|"]
    lignes += [f"| {c} | {f * 100:.1f} % |" for c, f in r["f1_par_classe"].items()]
    lignes += ["", "## Matrice de confusion (lignes : vraie classe, colonnes : classe prédite)", "",
               "| | " + " | ".join(str(i) for i in range(len(r["classes"]))) + " |",
               "|---" * (len(r["classes"]) + 1) + "|"]
    for i, c in enumerate(r["classes"]):
        lignes.append(f"| {i}. {c} | " + " | ".join(str(v) for v in r["matrice"][i]) + " |")
    sortie = DOSSIER / "resultats"
    sortie.mkdir(exist_ok=True)
    (sortie / "maladies.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (sortie / "maladies.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    try:   # image de la matrice de confusion, si matplotlib est installé
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(1 + 0.6 * len(r["classes"]),) * 2)
        ax.imshow(r["matrice"], cmap="Greens")
        ax.set_xticks(range(len(r["classes"])), r["classes"], rotation=90, fontsize=7)
        ax.set_yticks(range(len(r["classes"])), r["classes"], fontsize=7)
        ax.set_xlabel("Classe prédite")
        ax.set_ylabel("Vraie classe")
        fig.tight_layout()
        fig.savefig(sortie / "maladies_confusion.png", dpi=150)
    except ImportError:
        pass
    print("\n".join(lignes[:8]))
    print("Détail : evaluation/resultats/maladies.md")


if __name__ == "__main__":
    main()

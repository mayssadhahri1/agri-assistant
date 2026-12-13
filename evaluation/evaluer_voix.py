"""Évaluation de la voix (cahier des charges § 8) : Word Error Rate (WER) de Whisper, par langue.

Lancé depuis le dossier backend, avec son environnement Python :
    cd backend
    python ../evaluation/evaluer_voix.py                 # enregistrements de evaluation/voix/
    python ../evaluation/evaluer_voix.py --generer       # crée d'abord des enregistrements de synthèse (edge-tts)

evaluation/voix/references.csv (séparateur « ; ») : fichier;langue;texte
Mettez-y de VRAIS enregistrements d'agriculteurs (téléphone, bruit du champ) pour une mesure réaliste.
Les fichiers créés par --generer sont des voix de synthèse : ils vérifient la chaîne complète, mais
donnent un WER plus bas que la réalité (à préciser dans le rapport).
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
BACKEND = DOSSIER.parent / "backend"
VOIX = DOSSIER / "voix"

PHRASES = [
    ("fr", "Pourquoi les feuilles de mon olivier jaunissent"),
    ("fr", "Est-ce que je peux traiter mes tomates demain"),
    ("fr", "Quand faut-il semer le blé"),
    ("fr", "Mes oranges tombent avant la récolte"),
    ("fr", "Il y a des taches brunes sur les feuilles"),
    ("ar", "لماذا تصفر أوراق الزيتون"),
    ("ar", "هل أرش الطماطم غدا"),
    ("ar", "متى نسقي أشجار الزيتون"),
    ("ar", "ظهرت بقع بنية على أوراق القمح"),
    ("ar", "جريدة النخلة تيبس من جهة واحدة"),
]


def generer():
    from app.services.voix import synthetiser
    VOIX.mkdir(exist_ok=True)
    with open(VOIX / "references.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["fichier", "langue", "texte"])
        for i, (langue, texte) in enumerate(PHRASES, 1):
            nom = f"synthese_{langue}_{i:02d}.mp3"
            (VOIX / nom).write_bytes(synthetiser(texte, langue))
            w.writerow([nom, langue, texte])
            print("créé", nom)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--generer", action="store_true", help="créer des enregistrements de synthèse (edge-tts, internet)")
    a = p.parse_args()
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    sys.path.insert(0, str(DOSSIER))
    from metriques import moyenne, wer
    if a.generer:
        generer()
    if not (VOIX / "references.csv").exists():
        raise SystemExit("Pas de evaluation/voix/references.csv : lancez avec --generer ou ajoutez vos enregistrements.")
    from app.services.voix import transcrire

    lignes = []
    with open(VOIX / "references.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            t = transcrire((VOIX / r["fichier"]).read_bytes())
            erreur = wer(t.texte, r["texte"])
            lignes.append({"fichier": r["fichier"], "langue": r["langue"], "reference": r["texte"],
                           "transcription": t.texte, "langue_detectee": t.langue, "wer": erreur, "temps_ms": t.temps_ms})
            print(f"{r['fichier']:28} WER {erreur * 100:5.1f} %  « {t.texte} »")

    texte = ["# Évaluation de la voix (Whisper)", "", "| Langue | Enregistrements | WER moyen | Langue bien reconnue | Temps moyen |",
             "|---|---|---|---|---|"]
    resume = {}
    for langue in sorted({l["langue"] for l in lignes}):
        sous = [l for l in lignes if l["langue"] == langue]
        resume[langue] = {"wer": moyenne(l["wer"] for l in sous),
                          "langue_ok": moyenne(float(l["langue_detectee"] == langue) for l in sous),
                          "temps_ms": moyenne(l["temps_ms"] for l in sous), "n": len(sous)}
        v = resume[langue]
        texte.append(f"| {langue} | {v['n']} | {v['wer'] * 100:.1f} % | {v['langue_ok'] * 100:.0f} % | {v['temps_ms'] / 1000:.1f} s |")
    if any(l["fichier"].startswith("synthese_") for l in lignes):
        texte += ["", "Attention : une partie des enregistrements est une voix de synthèse (edge-tts) ; "
                  "le WER réel avec des agriculteurs sera plus élevé."]
    (DOSSIER / "resultats").mkdir(exist_ok=True)
    (DOSSIER / "resultats" / "voix.md").write_text("\n".join(texte) + "\n", encoding="utf-8")
    (DOSSIER / "resultats" / "voix.json").write_text(json.dumps({"resume": resume, "details": lignes},
                                                               ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "\n".join(texte))


if __name__ == "__main__":
    main()

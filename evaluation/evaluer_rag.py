"""Évaluation de la recherche dans les documents (RAG, cahier des charges § 8) : Recall@k, MRR, précision du contexte.

Lancé depuis le dossier backend, avec son environnement Python (pas besoin d'Ollama ni du serveur) :
    cd backend
    python ../evaluation/evaluer_rag.py
    python ../evaluation/evaluer_rag.py --embeddings intfloat/multilingual-e5-small   # comparer un autre modèle

Pour chaque question du jeu de test qui a une source attendue, on cherche les extraits comme le fait l'agent
(filtre sur la culture), en trois modes : hybride (sens + mots-clés), sémantique seul, mots-clés seuls.
Chaque modèle d'embeddings a sa propre collection ChromaDB : elle est remplie au premier lancement.
"""
import argparse
import json
import os
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
BACKEND = DOSSIER.parent / "backend"


def indexer_si_vide():
    """Remplit la collection du modèle choisi avec les documents de backend/documents/agriculture."""
    from app.services import base_documents
    from app.services.extraction import extraire_docx, extraire_pdf
    from app.services.rag.indexer import prepare_chunks
    from app.services.rag.text_chunker import create_chunks
    from app.services.rag.vector_store import add_documents, collection
    if collection.count():
        return collection.count()
    print("Collection vide : indexation des documents (une seule fois par modèle)...")
    for fichier, infos in base_documents.catalogue().items():
        chemin = base_documents.DOSSIER_DOCUMENTS / fichier
        pages = extraire_docx(chemin, fichier) if chemin.suffix == ".docx" else extraire_pdf(chemin, fichier)
        morceaux = prepare_chunks(create_chunks(pages), Path(fichier))
        for m in morceaux:
            m.update({"culture": infos.get("culture") or "toutes", "region": "toutes", "saison": "toute_annee",
                      "langue": infos.get("langue") or "fr", "theme": infos.get("theme") or "", "titre": infos["titre"],
                      "type": chemin.suffix.lstrip(".")})
        add_documents(morceaux)
    return collection.count()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--jeu", default=str(DOSSIER / "jeu_de_test.jsonl"))
    p.add_argument("--embeddings", default="", help="modèle d'embeddings à tester (sinon celui du .env)")
    p.add_argument("--k", type=int, nargs="+", default=[1, 3, 5])
    a = p.parse_args()
    if a.embeddings:
        os.environ["RAG_EMBEDDINGS"] = a.embeddings   # lu par app.config avant le chargement du modèle
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    sys.path.insert(0, str(DOSSIER))
    from app.config import settings
    from app.services.recherche import invalider_cache, rechercher
    from metriques import moyenne, precision_contexte, rang_premier_pertinent

    extraits = indexer_si_vide()
    invalider_cache()
    questions = [json.loads(x) for x in Path(a.jeu).read_text(encoding="utf-8").splitlines() if x.strip()]
    questions = [q for q in questions if q.get("sources_attendues")]
    kmax = max(a.k)
    print(f"Modèle d'embeddings : {settings.rag_embeddings} — {extraits} extraits — {len(questions)} questions\n")

    resultats = {}
    for mode in ("hybride", "semantique", "mots_cles"):
        rangs, precisions, par_langue = [], [], {}
        for q in questions:
            trouves = rechercher(q["question"], culture=q["culture"], nb=kmax, mode=mode)
            sources = [r.source for r in trouves]
            rang = rang_premier_pertinent(sources, q["sources_attendues"])
            rangs.append(rang)
            precisions.append(precision_contexte(sources[:settings.rag_nb_passages], q["sources_attendues"]))
            par_langue.setdefault(q["langue"], []).append(rang)
        res = {f"recall@{k}": moyenne(float(bool(r and r <= k)) for r in rangs) for k in a.k}
        res["mrr"] = moyenne((1 / r if r else 0.0) for r in rangs)
        res["precision_contexte"] = moyenne(precisions)
        res["par_langue"] = {lg: moyenne(float(bool(r and r <= 3)) for r in rs) for lg, rs in par_langue.items()}
        resultats[mode] = res

    entete = " | ".join(f"Recall@{k}" for k in a.k)
    lignes = [f"# Évaluation du RAG — {settings.rag_embeddings}", "",
              f"{len(questions)} questions, {extraits} extraits indexés.", "",
              f"| Mode | {entete} | MRR | Précision du contexte | Recall@3 fr | Recall@3 ar |",
              "|---" * (len(a.k) + 5) + "|"]
    for mode, r in resultats.items():
        valeurs = " | ".join(f"{r[f'recall@{k}'] * 100:.0f} %" for k in a.k)
        pl = r["par_langue"]
        lignes.append(f"| {mode} | {valeurs} | {r['mrr']:.2f} | {r['precision_contexte'] * 100:.0f} % | "
                      f"{(pl.get('fr') or 0) * 100:.0f} % | {(pl.get('ar') or 0) * 100:.0f} % |")
    texte = "\n".join(lignes) + "\n"
    print(texte)
    sortie = DOSSIER / "resultats"
    sortie.mkdir(exist_ok=True)
    nom = "rag_" + settings.rag_embeddings.split("/")[-1]
    (sortie / f"{nom}.md").write_text(texte, encoding="utf-8")
    (sortie / f"{nom}.json").write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Enregistré dans evaluation/resultats/{nom}.md")


if __name__ == "__main__":
    main()

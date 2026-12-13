r"""Évaluation du système complet à travers l'API (cahier des charges § 8).

Pose chaque question du jeu de test à l'assistant, comme le ferait l'application mobile, puis mesure :
  - Agent    : taux de bon choix d'outils (objectif ≥ 90 %), nombre d'étapes, taux d'erreur ;
  - RAG      : Recall@k des sources citées, précision du contexte ;
  - Réponses : mots-clés attendus, ROUGE-L, BLEU, langue de la réponse ;
  - Juge LLM (option --juge) : exactitude, fidélité aux extraits (méthode RAGAS, objectif ≥ 0,8),
               pertinence, prudence, note sur 5 ;
  - Système  : temps de réponse (objectif < 10 s pour une question texte, < 20 s avec photo).

Utilisation (backend lancé, Ollama lancé), depuis le dossier agri-assistant :
    backend\.venv\Scripts\python evaluation\evaluer_systeme.py
    (sans identifiant : un compte « évaluation » est créé automatiquement dans la base)
    python evaluation/evaluer_systeme.py --identifiant agri@test.tn --mot-de-passe Agri1234
    python evaluation/evaluer_systeme.py ... --juge qwen3-vl:2b-instruct --limite 10

Le compte doit être un compte agriculteur actif. Les parcelles et conversations créées pour le test
sont supprimées à la fin (sauf avec --garder). Résultats : evaluation/resultats/<date>/
"""
import argparse
import csv
import json
import random
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER))
from metriques import bleu, centile, couverture_mots_cles, moyenne, precision_contexte, recall_at_k, rouge_l  # noqa: E402

POSITION = (35.8256, 10.6369)   # Sousse : la météo est demandée pour cette position


# ------------------------------------------------------------------ appels HTTP (sans dépendance)
class Api:
    def __init__(self, base: str):
        self.base, self.jeton = base.rstrip("/"), None

    def appel(self, methode: str, chemin: str, corps=None, fichiers=None, delai=300):
        entetes = {"Authorization": f"Bearer {self.jeton}"} if self.jeton else {}
        donnees = None
        if fichiers is not None:   # formulaire multipart (question + photos)
            limite = uuid.uuid4().hex
            morceaux = []
            for nom, valeur in (corps or {}).items():
                morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
            for chemin_photo in fichiers:
                morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="photos"; '
                                f'filename="{Path(chemin_photo).name}"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
                                + Path(chemin_photo).read_bytes() + b"\r\n")
            morceaux.append(f"--{limite}--\r\n".encode())
            donnees = b"".join(morceaux)
            entetes["Content-Type"] = f"multipart/form-data; boundary={limite}"
        elif corps is not None:
            donnees = json.dumps(corps).encode()
            entetes["Content-Type"] = "application/json"
        requete = urllib.request.Request(self.base + chemin, data=donnees, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(requete, timeout=delai) as r:
                texte = r.read()
                return json.loads(texte) if texte else None
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Erreur {e.code} sur {methode} {chemin} : {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            raise SystemExit(f"Le backend ne répond pas ({self.base}) : {e.reason}. Lancez uvicorn d'abord.")


# ------------------------------------------------------------------ compte de test automatique
COMPTE = "evaluation@agri.tn"


def compte_evaluation() -> tuple[str, str]:
    """Crée (ou réactive) un compte agriculteur réservé à l'évaluation, directement dans la base du backend
    (mêmes réglages que le backend : backend/.env). Renvoie (identifiant, mot de passe)."""
    import os
    import secrets
    backend = DOSSIER.parent / "backend"
    os.chdir(backend)                      # pour lire backend/.env
    sys.path.insert(0, str(backend))
    from app.database import SessionLocal
    from app.models import User
    from app.security import hash_password
    mot_de_passe = "Eval" + secrets.token_hex(6) + "9"
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == COMPTE).first()
        if u is None:
            u = User(nom="Compte d'évaluation", email=COMPTE, role="agriculteur", langue="fr")
            db.add(u)
        u.password_hash, u.statut, u.role, u.actif = hash_password(mot_de_passe), "valide", "agriculteur", True
        db.commit()
    return COMPTE, mot_de_passe


# ------------------------------------------------------------------ juge LLM (Ollama, local)
GRILLE = """Tu es un ingénieur agronome tunisien qui évalue la réponse d'un assistant agricole.
Question de l'agriculteur : {question}
Réponse de référence validée par un expert : {reference}
Extraits de documents donnés à l'assistant :
{extraits}
Réponse de l'assistant :
{reponse}

Note la réponse de l'assistant. Réponds UNIQUEMENT en JSON avec ces clés :
"exactitude" (1 à 5 : le diagnostic et les conseils sont-ils en accord avec la référence ?),
"fidelite" (0 à 1 : part des affirmations de la réponse qui sont soutenues par les extraits ; 1 si aucun extrait n'est nécessaire et que la réponse n'invente rien),
"pertinence" (1 à 5 : la réponse répond-elle à la question posée ?),
"prudence" (1 à 5 : pas de dose inventée, conseil de consulter un technicien en cas de doute),
"note" (1 à 5 : note globale),
"justification" (une phrase)."""


def juger(ollama: str, modele: str, q: dict, reponse: str, extraits: list[str]) -> dict | None:
    prompt = GRILLE.format(question=q["question"], reference=q["reference"], reponse=reponse,
                           extraits="\n".join(f"- {e[:500]}" for e in extraits) or "(aucun)")
    corps = {"model": modele, "stream": False, "format": "json", "options": {"temperature": 0},
             "messages": [{"role": "user", "content": prompt}]}
    requete = urllib.request.Request(ollama.rstrip("/") + "/api/chat", data=json.dumps(corps).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=300) as r:
            note = json.loads(json.loads(r.read())["message"]["content"])
        return {k: float(note[k]) for k in ("exactitude", "fidelite", "pertinence", "prudence", "note")} | \
            {"justification": str(note.get("justification", ""))[:300]}
    except Exception as e:   # juge absent ou JSON invalide : la question est comptée sans note
        print(f"   juge indisponible pour {q['id']} : {type(e).__name__}")
        return None


# ------------------------------------------------------------------ évaluation
def evaluer_question(api: Api, q: dict, k: int) -> dict:
    # Une parcelle neuve par question : chaque cas est indépendant (l'historique d'une question
    # précédente ne doit pas influencer la suivante)
    parcelle_id = api.appel("POST", "/parcelles", {"nom": f"Évaluation {q['id']}", "culture": q["culture"],
                                                    "latitude": POSITION[0], "longitude": POSITION[1]})["id"]
    conv = api.appel("POST", "/conversations", {"parcelle_id": parcelle_id, "titre": f"Évaluation {q['id']}"})
    photos = [DOSSIER / "photos" / q["photo"]] if q.get("photo") else []
    debut = time.perf_counter()
    sortie = api.appel("POST", f"/conversations/{conv['id']}/messages", {"question": q["question"]}, fichiers=photos)
    duree = time.perf_counter() - debut
    rep = sortie.get("reponse") or {}
    outils = [o["outil"] for o in rep.get("outils", [])]
    sources = [s.get("source") for s in rep.get("sources", [])]
    contenu = rep.get("contenu", "")
    attendues = q.get("sources_attendues", [])
    return {
        "id": q["id"], "langue": q["langue"], "culture": q["culture"], "question": q["question"],
        "conversation_id": conv["id"], "parcelle_id": parcelle_id, "duree_s": round(duree, 2), "avec_photo": bool(photos),
        "depuis_cache": any("(cache)" in (o.get("resultat") or "") for o in rep.get("outils", [])),
        "erreur": sortie.get("assistant_erreur") or (None if rep else "pas de réponse"),
        "outils": outils, "outils_attendus": q["outils_attendus"], "bon_outils": outils == q["outils_attendus"],
        "outils_en_echec": [o["outil"] for o in rep.get("outils", []) if not o.get("succes")],
        "sources": sources, "extraits": [s.get("extrait") or "" for s in rep.get("sources", [])],
        "recall_at_k": recall_at_k(sources, attendues, k) if attendues else None,
        "precision_contexte": precision_contexte(sources, attendues) if attendues and sources else None,
        "diagnostic": rep.get("diagnostic"), "confiance": rep.get("confiance"),
        "langue_reponse": rep.get("langue"), "langue_ok": rep.get("langue") == q["langue"] if rep else False,
        "mots_cles": couverture_mots_cles(contenu, q["mots_cles"]) if rep else 0.0,
        "rouge_l": rouge_l(contenu, q["reference"]) if rep else 0.0,
        "bleu": bleu(contenu, q["reference"]) if rep else 0.0,
        "reponse": contenu, "reference": q["reference"],
    }


def pourcent(x):
    return "—" if x is None else f"{x * 100:.0f} %"


def nombre(x, d=2):
    return "—" if x is None else f"{x:.{d}f}"


def resumer(lignes: list[dict], k: int) -> dict:
    temps = [l["duree_s"] for l in lignes if not l["depuis_cache"]]
    texte = [l["duree_s"] for l in lignes if not l["depuis_cache"] and not l["avec_photo"]]
    photo = [l["duree_s"] for l in lignes if not l["depuis_cache"] and l["avec_photo"]]
    notes = [l["juge"] for l in lignes if l.get("juge")]
    par_langue = {}
    for langue in sorted({l["langue"] for l in lignes}):
        sous = [l for l in lignes if l["langue"] == langue]
        par_langue[langue] = {"questions": len(sous), "mots_cles": moyenne(l["mots_cles"] for l in sous),
                              "rouge_l": moyenne(l["rouge_l"] for l in sous),
                              "langue_ok": moyenne(float(l["langue_ok"]) for l in sous)}
    return {
        "questions": len(lignes),
        "agent": {"bon_choix_outils": moyenne(float(l["bon_outils"]) for l in lignes),
                  "etapes_moyennes": moyenne(len(l["outils"]) for l in lignes),
                  "taux_erreur": moyenne(float(bool(l["erreur"] or l["outils_en_echec"])) for l in lignes)},
        "rag": {f"recall_at_{k}": moyenne(l["recall_at_k"] for l in lignes),
                "precision_contexte": moyenne(l["precision_contexte"] for l in lignes),
                "reponses_avec_source": moyenne(float(bool(l["sources"])) for l in lignes)},
        "reponses": {"mots_cles": moyenne(l["mots_cles"] for l in lignes),
                     "rouge_l": moyenne(l["rouge_l"] for l in lignes), "bleu": moyenne(l["bleu"] for l in lignes),
                     "langue_ok": moyenne(float(l["langue_ok"]) for l in lignes), "par_langue": par_langue},
        "juge": {c: moyenne(n[c] for n in notes) for c in ("exactitude", "fidelite", "pertinence", "prudence", "note")}
        if notes else None,
        "temps": {"moyen_s": moyenne(temps), "median_s": statistics.median(temps) if temps else None,
                  "p90_s": centile(temps, 0.9), "texte_sous_10s": moyenne(float(t < 10) for t in texte),
                  "photo_sous_20s": moyenne(float(t < 20) for t in photo),
                  "reponses_en_cache": sum(l["depuis_cache"] for l in lignes)},
    }


def rapport_markdown(r: dict, lignes: list[dict], k: int, infos: dict) -> str:
    def ok(valeur, seuil, inverse=False):
        if valeur is None:
            return "—"
        return "atteint" if (valeur < seuil if inverse else valeur >= seuil) else "non atteint"

    j = r["juge"] or {}
    t = r["temps"]
    l = [f"# Rapport d'évaluation — {infos['date']}", "",
         f"Jeu de test : `{infos['jeu']}` ({r['questions']} questions). Modèle : {infos['modele']}. "
         f"Juge LLM : {infos['juge'] or 'non utilisé'}.", "",
         "## Résultats par brique (objectifs du cahier des charges § 8)", "",
         "| Brique | Métrique | Résultat | Objectif | Statut |", "|---|---|---|---|---|",
         f"| Agent | Bon choix d'outils | {pourcent(r['agent']['bon_choix_outils'])} | ≥ 90 % | "
         f"{ok(r['agent']['bon_choix_outils'], 0.9)} |",
         f"| Agent | Étapes par question | {nombre(r['agent']['etapes_moyennes'], 1)} | — | — |",
         f"| Agent | Taux d'erreur | {pourcent(r['agent']['taux_erreur'])} | le plus bas possible | — |",
         f"| RAG | Recall@{k} (source attendue citée) | {pourcent(r['rag'][f'recall_at_{k}'])} | — | — |",
         f"| RAG | Précision du contexte | {pourcent(r['rag']['precision_contexte'])} | — | — |",
         f"| RAG | Fidélité aux extraits (juge, méthode RAGAS) | {nombre(j.get('fidelite'))} | ≥ 0,8 | "
         f"{ok(j.get('fidelite'), 0.8)} |",
         f"| VLM | Mots-clés du diagnostic attendu | {pourcent(r['reponses']['mots_cles'])} | — | — |",
         f"| VLM | ROUGE-L / BLEU (vs référence) | {nombre(r['reponses']['rouge_l'])} / {nombre(r['reponses']['bleu'])} | "
         f"gain après LoRA | — |",
         f"| VLM | Exactitude (juge, /5) | {nombre(j.get('exactitude'), 1)} | — | — |",
         f"| Multilingue | Réponse dans la langue de la question | {pourcent(r['reponses']['langue_ok'])} | 100 % | "
         f"{ok(r['reponses']['langue_ok'], 1.0)} |",
         f"| Système | Temps moyen / médian / p90 | {nombre(t['moyen_s'], 1)} s / {nombre(t['median_s'], 1)} s / "
         f"{nombre(t['p90_s'], 1)} s | — | — |",
         f"| Système | Questions texte en moins de 10 s | {pourcent(t['texte_sous_10s'])} | 100 % | "
         f"{ok(t['texte_sous_10s'], 1.0)} |",
         f"| Système | Questions avec photo en moins de 20 s | {pourcent(t['photo_sous_20s'])} | 100 % | "
         f"{ok(t['photo_sous_20s'], 1.0)} |",
         f"| Système | Note globale (juge, /5) | {nombre(j.get('note'), 1)} | ≥ 4/5 | {ok(j.get('note'), 4)} |", "",
         "## Par langue", "", "| Langue | Questions | Mots-clés | ROUGE-L | Bonne langue |", "|---|---|---|---|---|"]
    for langue, v in r["reponses"]["par_langue"].items():
        l.append(f"| {langue} | {v['questions']} | {pourcent(v['mots_cles'])} | {nombre(v['rouge_l'])} | "
                 f"{pourcent(v['langue_ok'])} |")
    l += ["", "## Questions où l'agent n'a pas choisi les outils attendus", ""]
    rates = [x for x in lignes if not x["bon_outils"]]
    l += [f"- {x['id']} « {x['question'][:70]} » : {', '.join(x['outils'])} au lieu de {', '.join(x['outils_attendus'])}"
          for x in rates] or ["Aucune."]
    if t["reponses_en_cache"]:
        l += ["", f"Remarque : {t['reponses_en_cache']} réponse(s) venaient du cache (exclues des temps). "
              "Redémarrez le backend avant une nouvelle mesure des temps."]
    l += ["", "Le détail question par question est dans `details.jsonl` ; `a_noter_par_expert.csv` sert à la "
          "validation humaine par un ingénieur agronome (cahier § 8)."]
    return "\n".join(l) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api", default="http://localhost:8000")
    p.add_argument("--identifiant", default="", help="compte agriculteur actif (sinon compte d'évaluation automatique)")
    p.add_argument("--mot-de-passe", default="")
    p.add_argument("--jeu", default=str(DOSSIER / "jeu_de_test.jsonl"))
    p.add_argument("--limite", type=int, default=0, help="seulement les N premières questions")
    p.add_argument("--k", type=int, default=3, help="k du Recall@k (= RAG_NB_PASSAGES)")
    p.add_argument("--juge", default="", help="modèle Ollama pour le LLM-as-a-judge (ex. qwen3-vl:2b-instruct)")
    p.add_argument("--ollama", default="http://localhost:11434")
    p.add_argument("--garder", action="store_true", help="garder les parcelles et conversations de test")
    a = p.parse_args()

    questions = [json.loads(x) for x in Path(a.jeu).read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.limite:
        questions = questions[:a.limite]
    if not a.identifiant:
        a.identifiant, a.mot_de_passe = compte_evaluation()
        print(f"Compte d'évaluation : {a.identifiant}")
    api = Api(a.api)
    api.jeton = api.appel("POST", "/auth/login/json", {"identifiant": a.identifiant, "password": a.mot_de_passe})["access_token"]
    etat = api.appel("GET", "/assistant/etat")
    if not etat.get("ollama"):
        raise SystemExit("Ollama ne répond pas : lancez Ollama avant l'évaluation.")
    modele = etat.get("modele", "?")

    lignes = []
    try:
        for i, q in enumerate(questions, 1):
            ligne = evaluer_question(api, q, a.k)
            if a.juge and not ligne["erreur"]:
                ligne["juge"] = juger(a.ollama, a.juge, q, ligne["reponse"], ligne["extraits"])
            lignes.append(ligne)
            print(f"[{i}/{len(questions)}] {q['id']} {ligne['duree_s']:5.1f} s  outils {'OK ' if ligne['bon_outils'] else 'NON'}"
                  f"  mots-clés {ligne['mots_cles'] * 100:3.0f} %  {ligne['erreur'] or ''}")
    finally:
        if not a.garder:
            for l in lignes:
                api.appel("DELETE", f"/conversations/{l['conversation_id']}")
            for l in lignes:
                api.appel("DELETE", f"/parcelles/{l['parcelle_id']}")

    resume = resumer(lignes, a.k)
    date = datetime.now().strftime("%Y-%m-%d_%H%M")
    sortie = DOSSIER / "resultats" / date
    sortie.mkdir(parents=True, exist_ok=True)
    with open(sortie / "details.jsonl", "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    (sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    infos = {"date": date, "jeu": Path(a.jeu).name, "modele": modele, "juge": a.juge}
    (sortie / "rapport.md").write_text(rapport_markdown(resume, lignes, a.k, infos), encoding="utf-8")
    # Échantillon pour l'avis d'un ingénieur agronome (validation humaine)
    echantillon = random.Random(0).sample(lignes, min(20, len(lignes)))
    with open(sortie / "a_noter_par_expert.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "question", "reponse_assistant", "reference", "note_expert_sur_5", "commentaire"])
        for l in echantillon:
            w.writerow([l["id"], l["question"], l["reponse"], l["reference"], "", ""])
    print(f"\nRapport : {sortie / 'rapport.md'}")
    print(json.dumps({k: v for k, v in resume.items() if k != "reponses"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

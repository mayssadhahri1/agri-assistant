# Évaluation de l'assistant agricole

Ce dossier mesure chaque brique, puis le système complet, comme le demande le cahier des charges (§ 7 et § 8).
Les résultats sont écrits dans `evaluation/resultats/` (rapport en Markdown + données en JSON), prêts pour le rapport final.

| Brique | Script | Métriques | Objectif du cahier |
|---|---|---|---|
| Système complet + agent + RAG + VLM | `evaluer_systeme.py` | bon choix d'outils, étapes, erreurs, Recall@k, mots-clés, ROUGE-L, BLEU, temps de réponse, LLM-as-a-judge (exactitude, fidélité, note /5) | bon outil ≥ 90 %, fidélité ≥ 0,8, réponse < 20 s, note ≥ 4/5 |
| Recherche dans les documents | `evaluer_rag.py` | Recall@1/3/5, MRR, précision du contexte (hybride, sémantique, mots-clés) | — |
| Voix | `evaluer_voix.py` | WER par langue (fr, ar) | le plus bas possible |
| Modèle de maladies | `evaluer_maladies.py` | accuracy, F1, matrice de confusion | F1 ≥ 85 % |
| Entraînement du modèle de maladies (ViT) | `notebooks/entrainement_modele_maladies.ipynb` | F1, matrice de confusion | F1 ≥ 85 % |
| Fine-tuning LoRA du VLM | `notebooks/finetuning_lora_vlm.ipynb` | diagnostic exact, ROUGE-L, BLEU avant / après | gain mesurable |

## Le jeu de test

`jeu_de_test.jsonl` contient 40 questions de départ :

- 5 cultures ;
- en français, en arabe et en tunisien écrit en lettres latines ;
- 2 questions hors périmètre (vétérinaire, dose de pesticide).

Chaque ligne donne :

- la question ;
- la culture ;
- les outils que l'agent devrait appeler ;
- les mots-clés du bon diagnostic ;
- les documents où se trouve la réponse ;
- une réponse de référence.

Le cahier des charges demande environ 200 questions validées par un expert. Ajoutez des lignes au même format ; les corrections des experts exportées depuis le dashboard (page Expert → « Exporter pour le fine-tuning ») sont une bonne source. Les questions de test ne doivent jamais servir à l'entraînement.

## Lancer les mesures

Dans un terminal, depuis le dossier `agri-assistant` :

```
# 1. Système complet (backend + Ollama lancés, compte agriculteur actif)
python evaluation/evaluer_systeme.py --identifiant agri@test.tn --mot-de-passe Agri1234
python evaluation/evaluer_systeme.py --identifiant agri@test.tn --mot-de-passe Agri1234 --juge qwen3-vl:2b-instruct

# 2. RAG (dans le dossier backend, avec son environnement Python)
cd backend
python ../evaluation/evaluer_rag.py
python ../evaluation/evaluer_rag.py --embeddings intfloat/multilingual-e5-small

# 3. Voix
python ../evaluation/evaluer_voix.py --generer

# 4. Modèle de maladies (après le notebook d'entraînement)
python ../evaluation/evaluer_maladies.py --images chemin/vers/test_maladies --modele modeles/modele_maladies
```

- **Juge (étape 1) :** un modèle plus grand (par exemple `qwen2.5:7b`, à installer avec `ollama pull`) note mieux que le modèle de 2 milliards de paramètres.
- **Échantillon pour un agronome (étape 1) :** le fichier `a_noter_par_expert.csv` contient 20 réponses à faire noter par un ingénieur agronome. C'est la validation humaine du cahier des charges.
- **Comparer deux modèles d'embeddings (étape 2) :** si `multilingual-e5` donne un meilleur Recall@3, mettez `RAG_EMBEDDINGS=intfloat/multilingual-e5-small` dans `backend/.env`. La base se reconstruit seule au démarrage.
- **Voix (étape 3) :** `--generer` crée des voix de synthèse. Pour une vraie mesure, ajoutez de vrais enregistrements dans `evaluation/voix/`.

Tests des métriques : `python -m pytest evaluation/test_metriques.py`.

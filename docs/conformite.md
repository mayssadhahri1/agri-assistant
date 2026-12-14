# Conformité au cahier des charges

Pour chaque exigence du cahier des charges : où elle est réalisée dans le code et comment elle est vérifiée.

Les abréviations de la colonne « Vérification » :

| Abréviation | Signification |
|---|---|
| **pytest** | tests du backend, dans `backend/tests/` |
| **Vitest** | tests du dashboard, dans `dashboard/src/__tests__/` |
| **E2E** | essai complet dans le navigateur : vraie API et dashboard compilé |
| **éval.** | scripts de mesure du dossier `evaluation/` |
| **téléphone** | essai manuel sur l'application Android |

## 1. Besoins fonctionnels

### F1. Questions-réponses sur une image (VLM)

| Exigence | Réalisation | Vérification |
|---|---|---|
| Photo depuis la caméra ou la galerie, jusqu'à 3 par question | mobile `ecrans/assistant/fil.dart` (image_picker) ; API `POST /conversations/{id}/messages` | pytest `test_photos_controlees` (4 photos refusées) ; téléphone |
| Contrôle de qualité (floue, sombre) et demande de reprendre la photo | `services/photos.py` → `photos_a_reprendre` | pytest `test_photos_controlees` |
| Analyse par le VLM | `services/vlm.py` (Ollama, `qwen3-vl:2b-instruct`) | pytest `test_question_simple` ; éval. |
| Réponse structurée : diagnostic, confiance, causes, actions, quand contacter un expert | `services/vlm.py` (`mettre_en_forme`) | pytest `test_agent_tous_les_outils` |
| S'il n'est pas sûr, il le dit et pose des questions complémentaires | seuil de confiance (réglable dans le dashboard) et `questions_complementaires` | pytest `test_confiance_basse_envoyee_a_l_expert` |

### F2. Base de connaissances (RAG)

| Exigence | Réalisation | Vérification |
|---|---|---|
| Import de PDF, Word et pages web | dashboard, page Documents ; `services/base_documents.py`, `services/extraction.py` | pytest `test_liste_et_indexation`, `test_page_web` ; E2E |
| Découpage, embeddings, base vectorielle | `services/rag/` (ChromaDB) ; modèle choisi par `RAG_EMBEDDINGS` | pytest `test_recherche_*` |
| Recherche sémantique + mots-clés | `services/recherche.py` (hybride avec BM25) | pytest `test_recherche_hybride` ; éval. `evaluer_rag.py` (Recall@k, MRR) |
| Filtres culture, région, saison, langue | `recherche._passe_filtres` ; métadonnées dans `documents/agriculture/catalogue.json` | pytest `test_filtres`, `test_synchroniser_remplit_culture_et_langue` |
| Sources affichées (document, page) | `sources` de chaque réponse ; mobile `bulle.dart` ; dashboard `Echange` | pytest `test_rag_dans_la_reponse` |
| Documents fournis | 1 guide PDF + 6 fiches Word : tomate, blé, agrumes, palmier dattier, maladies de l'olivier, et une fiche olivier en arabe | pytest `test_catalogue_couvre_les_cultures_et_les_deux_langues` |

### F3. Agent qui choisit l'outil

| Exigence | Réalisation | Vérification |
|---|---|---|
| Graphe d'agent (LangGraph) avec les outils historique, météo, maladie, RAG, VLM | `services/agent.py` | pytest `test_agent_tous_les_outils` |
| L'agent lit la question et n'appelle que les outils utiles | `services/intentions.py` : la météo seulement si la question parle de traitement, d'eau, de moment ou de symptômes (fr, ar, tunisien) | pytest `test_agent_sans_meteo_pour_une_question_de_connaissance`, `test_choix_de_la_meteo_*` ; éval. : taux de bon choix d'outils |
| Outil maladie : modèle d'images et score | `services/maladies_image.py` (modèle pré-entraîné PlantVillage) ; modèle ViT affiné : `evaluation/notebooks/entrainement_modele_maladies.ipynb` | pytest `test_agent_tous_les_outils` ; éval. `evaluer_maladies.py` (F1, matrice de confusion) |
| Outil météo de la parcelle | `services/meteo.py` (Open-Meteo, cache) | pytest `test_meteo_*`, `test_agent_meteo_en_panne` |
| Outil historique : anciennes questions et traitements | `outil_historique`, `outil_traitements` | pytest `test_agent_utilise_historique_et_traitements` |
| Étapes enregistrées (traçabilité) | table `agent_traces` ; dashboard, page Journal de l'agent | pytest `test_journal_de_l_agent` ; E2E |

### F4. Multilingue et voix

| Exigence | Réalisation | Vérification |
|---|---|---|
| Français, arabe et tunisien écrit en lettres latines | `services/langue.py` | pytest `test_question_en_arabe`, `test_tunisien_en_lettres_latines` |
| Réponse dans la langue de la question | `services/vlm.py` | éval. (bonne langue) |
| Entrée vocale (speech-to-text) | `services/voix.py` (faster-whisper) ; mobile, bouton micro | pytest `test_question_vocale_*` ; éval. `evaluer_voix.py` (WER par langue) |
| Lecture de la réponse (text-to-speech) | edge-tts ; mobile, bouton écouter | pytest `test_lecture_vocale`, `test_lecture_en_voix_tunisienne` |

### F5. Parcelles et suivi

| Exigence | Réalisation | Vérification |
|---|---|---|
| Parcelle : nom, culture, surface, GPS, date de plantation | `routers/parcelles.py` ; mobile `parcelles/formulaire.dart` (« Utiliser ma position ») | pytest `test_crud_parcelle` ; téléphone |
| Conversation liée à une parcelle | `conversations.parcelle_id` | pytest |
| Historique : photos, questions, diagnostics, traitements | mobile `parcelles/detail.dart`, `historique.dart` ; journal des traitements | pytest `test_journal_des_traitements` |
| L'agent utilise l'historique | voir F3 | pytest |

### F6. Comptes

| Exigence | Réalisation | Vérification |
|---|---|---|
| Inscription et connexion par téléphone ou e-mail | `routers/auth.py` ; mobile, écrans connexion et inscription | pytest `test_inscription_*` |
| Trois rôles | `require_roles` ; l'application mobile est réservée aux agriculteurs ; le dashboard sert aux admins et aux experts | pytest `test_reserve_admin_et_expert` ; Vitest (rôles) |
| Modifier son profil, changer son mot de passe, choisir sa langue | `PATCH /auth/me`, `POST /auth/me/mot-de-passe` ; mobile, écran Profil (formulaires « Modifier mes informations » et « Changer le mot de passe ») | pytest `test_profil`, `test_changer_mot_de_passe` ; téléphone |

### F7. Avis et validation par un expert

| Exigence | Réalisation | Vérification |
|---|---|---|
| Avis utile / pas utile et commentaire | mobile `fil.dart` ; `POST .../avis` | pytest `test_avis_*` |
| Réponses peu sûres ou mal notées envoyées à l'expert | `services/expert.py` ; dashboard, page File de l'expert | pytest `test_confiance_basse_envoyee_a_l_expert` ; Vitest |
| Les corrections améliorent la base de connaissances | « Ajouter à la base de connaissances » → document Word indexé | pytest `test_correction_d_expert_ajoutee_a_la_base` ; E2E |
| Les corrections servent au fine-tuning | « Exporter pour le fine-tuning » → `corrections_experts.jsonl`, lu par le notebook LoRA | pytest `test_export_pour_le_finetuning` ; Vitest ; E2E |

### F8. Tableau de bord administrateur

| Exigence | Réalisation | Vérification |
|---|---|---|
| Documents : ajout, suppression, réindexation | page Documents | Vitest `documents.test.tsx` ; E2E |
| Statistiques : questions, maladies fréquentes, cultures, satisfaction | page Tableau de bord | Vitest `tableau.test.tsx` |
| Suivi des performances : temps de réponse, erreurs, utilisation des outils | Tableau de bord et Journal de l'agent | Vitest ; E2E |
| Gestion des comptes, des parcelles, des conversations, des réglages de l'IA | pages Comptes, Parcelles, Conversations, Assistant IA | pytest `test_gestion.py` ; Vitest ; E2E |

## 2. Besoins non fonctionnels

| Critère | Réalisation | Vérification |
|---|---|---|
| Performance (< 10 s pour du texte, < 20 s avec une photo) | réponse en direct (SSE), cache des réponses et de la météo, modèle 2B | éval. `evaluer_systeme.py` (temps moyen, médian, p90, et part des questions sous 10 s et 20 s), à mesurer sur la machine de démonstration |
| Fiabilité : sources citées, « je ne sais pas » plutôt qu'inventer | RAG avec seuil de distance, confiance, renvoi à l'expert | éval. : fidélité (juge LLM), Recall@k |
| Sécurité : JWT, mots de passe hachés, HTTPS, droits par rôle | `security.py` (bcrypt), en-têtes de sécurité, anti-force brute ; HTTPS avec Caddy (`docker compose --profile https`) | pytest `test_securite.py` |
| Confidentialité : modèles en local, position GPS non partagée | Ollama, Whisper et embeddings en local ; Open-Meteo reçoit seulement une position arrondie à environ 1 km (`METEO_DECIMALES`) | pytest `test_position_arrondie_envoyee_a_open_meteo` |
| Ergonomie | grands boutons, icônes, réponse en direct | téléphone |
| Accessibilité : arabe de droite à gauche, voix en entrée et en sortie | Flutter avec la locale `ar` ; dashboard fr / ar | téléphone ; Vitest |
| Hors ligne partiel : historique lisible et file d'attente des questions | mobile `core/hors_ligne.dart` (cache + envoi automatique au retour du réseau) | téléphone (mode avion) |
| Maintenabilité : API documentée, tests, Docker | Swagger sur `/docs` ; GitHub Actions (pytest SQLite + PostgreSQL, Vitest, métriques) ; `docker-compose.yml` | CI |
| Évolutivité | culture, document ou outil ajouté par configuration (`catalogue.json`, `MALADIE_CULTURES`, nœud LangGraph) | — |

## 3. Données et évaluation (§ 7 et § 8)

| Exigence | Réalisation |
|---|---|
| Images PlantVillage + olivier, augmentation (rotation, luminosité, flou) | notebook `entrainement_modele_maladies.ipynb` |
| Documents avec métadonnées (culture, thème, langue) | `backend/documents/agriculture/` + `catalogue.json` |
| Jeu d'instructions image + question + réponse en fr et ar ; QLoRA 4 bits ; comparaison avant / après | notebook `finetuning_lora_vlm.ipynb` |
| Jeu de test séparé | `evaluation/jeu_de_test.jsonl` : 40 questions de départ, à compléter jusqu'à environ 200 avec l'expert |
| Métriques de chaque brique et du système complet ; LLM-as-a-judge ; validation humaine | `evaluation/*.py` ; `a_noter_par_expert.csv` |
| Suivi des expériences (MLflow) | notebook du modèle de maladies (`report_to=['mlflow']`) |

## 4. Écarts assumés

Ces points sont à présenter tels quels à la soutenance.

- **Modèle du VLM.** Le projet utilise `qwen3-vl:2b-instruct` au lieu de Qwen2-VL 7B. Le risque « manque de GPU » du cahier prévoit déjà des modèles plus petits. Le modèle se change dans le dashboard, page Assistant IA.
- **Modèle de maladies.**
  - Le ViT a été affiné sur Colab (notebook `entrainement_modele_maladies.ipynb`) : **accuracy 99,2 %, F1 macro 99,2 %** sur 1 958 images de test jamais vues (objectif F1 ≥ 85 % atteint).
  - Il couvre 11 classes (10 de la tomate + le Huanglongbing de l'oranger). L'olivier n'est pas encore inclus : il faut ajouter un jeu de photos d'olivier et relancer le notebook.
  - L'oranger n'a qu'une seule classe dans PlantVillage : l'application ne donne donc pas de score photo pour les agrumes (`MALADIE_CULTURES=tomate`), au lieu d'afficher un faux « 100 % ».
- **Fine-tuning LoRA.** Le notebook est prêt, mais il faut un GPU (Colab T4) pour l'exécuter. Les résultats « avant / après » vont dans le rapport.
- **Jeu de test.** 40 questions sont fournies ; le cahier en demande environ 200, validées par un expert.
- **Fiches de la base de connaissances.**
  - Les fiches ont été rédigées pour le projet ; il faut les faire relire par un agronome.
  - Les documents officiels (ministère, instituts) s'ajoutent depuis le dashboard : PDF, Word ou page web.
- **Embeddings.** Le modèle par défaut est le MiniLM multilingue. Le modèle e5 du cahier est prêt (`RAG_EMBEDDINGS`). Le choix final se fait avec `evaluer_rag.py`.
- **Base vectorielle.** ChromaDB, que le cahier accepte pour un prototype.
- **Application mobile.** Elle est livrée pour Android (APK signé). iOS n'est pas construit.

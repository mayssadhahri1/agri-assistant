#  Assistant agricole intelligent (VLM + RAG)

3
Un, « ChatGPT de l'agriculteur » : l'agriculteur envoie une photo et pose une question en français ou en arabe. L'application analyse les images et fournit des conseils agricoles fiables, basés sur des documents et des sources.

##  Structure du projet

```text
agri-assistant/
│
├── database/
│   └── schema.sql
│
└── backend/
    ├── app/
    │   ├── main.py
    │   ├── services/
    │   │   └── rag/
    │   │       ├── embeddings.py
    │   │       ├── indexer.py
    │   │       ├── pdf_loader.py
    │   │       ├── rag_routes.py
    │   │       ├── retriever.py
    │   │       ├── text_chunker.py
    │   │       ├── vector_store.py
    │   │       └── __init__.py
    │   └── ...
    │
    ├── documents/
    │   └── agriculture/          base de connaissances fournie avec le projet
    │       ├── catalogue.json    culture, thème et langue de chaque document (filtres du RAG)
    │       ├── guide_pratique_olivier.pdf
    │       └── guide_*.docx      une fiche par culture (tomate, blé, agrumes, palmier, olivier) + une en arabe
    │
    ├── vector_db/          (créé au démarrage, hors dépôt)
    ├── uploads/
    │   └── photos/
    │
    ├── requirements.txt
    └── .env
```

# Étape 1 — Base de données et backend (authentification)

### 1. Base de données MySQL

Base de données MySQL avec XAMPP (port 3307).

```powershell
Get-Content database\schema.sql -Raw | C:\xampp\mysql\bin\mysql.exe -u root -P 3307 --protocol=TCP
```

### 2. Installation du backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Lancement du serveur :

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Swagger : [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### 3. Endpoints d'authentification

| Méthode | URL              | Description                          |
| ------- | ---------------- | ------------------------------------ |
| GET     | `/health`        | Vérifier l'API et la connexion MySQL |
| POST    | `/auth/register` | Inscription                          |
| POST    | `/auth/login`    | Connexion et génération du token JWT |
| GET     | `/auth/me`       | Consulter le profil                  |
| PATCH   | `/auth/me`       | Modifier le nom ou la langue         |

# Étape 2 — Gestion des parcelles

Toutes les opérations nécessitent un token JWT.

Chaque agriculteur peut uniquement consulter et gérer ses propres parcelles.

| Méthode | URL                          | Description            |
| ------- | ---------------------------- | ---------------------- |
| POST    | `/parcelles`                 | Créer une parcelle     |
| GET     | `/parcelles?culture=olivier` | Lister les parcelles   |
| GET     | `/parcelles/{id}`            | Consulter une parcelle |
| PATCH   | `/parcelles/{id}`            | Modifier une parcelle  |
| DELETE  | `/parcelles/{id}`            | Supprimer une parcelle |

Cultures acceptées :

- `olivier`
- `tomate`
- `ble`
- `agrumes`
- `palmier_dattier`
- `autre`

# Étape 3 — Conversations, questions et photos

Toutes les opérations nécessitent un token JWT.

Une conversation est associée à une parcelle. L'agriculteur peut poser ses questions en français ou en arabe et joindre jusqu'à 3 photos.

| Méthode | URL                            | Description                           |
| ------- | ------------------------------ | ------------------------------------- |
| POST    | `/conversations`               | Créer une conversation                |
| GET     | `/conversations?parcelle_id=1` | Lister les conversations              |
| GET     | `/conversations/{id}`          | Consulter les messages et photos      |
| DELETE  | `/conversations/{id}`          | Supprimer une conversation            |
| POST    | `/conversations/{id}/messages` | Envoyer une question et des photos    |
| GET     | `/parcelles/{id}/historique`   | Consulter l'historique d'une parcelle |

### Fonctionnalités développées

- Contrôle qualité des photos : détection des images floues, trop sombres ou trop claires.
- Les photos à reprendre sont retournées dans `photos_a_reprendre`.
- Détection automatique de la langue : français (`fr`) ou arabe (`ar`).
- Enregistrement des photos dans `backend/uploads/photos/`.
- Accès aux photos via `/uploads/photos/{nom}.jpg`.

### Dépendance supplémentaire

```powershell
pip install -r requirements.txt
```

La bibliothèque Pillow est utilisée pour le traitement et le contrôle qualité des images.

# Étape 4 — Développement du module RAG (analyse des documents PDF)

**Objectif :** permettre à l'assistant agricole de rechercher des informations dans les documents PDF afin de récupérer des passages pertinents pour répondre aux questions des agriculteurs.

Le module RAG (Retrieval-Augmented Generation) prépare une base de connaissances documentaires qui sera utilisée par le système d'intelligence artificielle.

## 1. Structure du module RAG

Dossier créé :

```text
backend/app/services/rag/
```

Fichiers développés :

| Fichier           | Rôle                                            |
| ----------------- | ----------------------------------------------- |
| `pdf_loader.py`   | Extraction du texte des documents PDF           |
| `text_chunker.py` | Découpage du texte en petits segments           |
| `embeddings.py`   | Transformation du texte en vecteurs numériques  |
| `vector_store.py` | Stockage et recherche vectorielle avec ChromaDB |
| `indexer.py`      | Indexation des documents PDF                    |
| `retriever.py`    | Recherche des passages pertinents               |
| `rag_routes.py`   | Intégration du module RAG dans FastAPI          |
| `__init__.py`     | Initialisation du package Python                |

## 2. Extraction du texte des PDF

Le fichier `pdf_loader.py` a été implémenté avec la bibliothèque PyMuPDF.

Fonctionnalités :

- Ouverture et lecture des fichiers PDF.
- Extraction du texte page par page.
- Conservation du nom du document source.
- Conservation du numéro de chaque page.
- Vérification de l'existence et du format du fichier.
- Fermeture du document après lecture.

Chaque page extraite est représentée par les informations suivantes :

```python
{
    "text": text,
    "source": path.name,
    "page": page_number
}
```

## 3. Découpage du texte

Le fichier `text_chunker.py` permet de diviser les documents en petits segments appelés chunks.

Chaque chunk conserve :

- Le contenu textuel.
- Le nom du fichier PDF.
- Le numéro de page.
- L'indice du chunk.

Cette opération facilite la recherche ciblée dans les documents.

## 4. Génération des embeddings

Le fichier `embeddings.py` transforme les passages textuels en vecteurs numériques.

Ces vecteurs permettent de comparer sémantiquement une question avec les informations présentes dans les documents.

Deux fonctions principales sont utilisées :

- `generate_embeddings()` : génération des vecteurs des documents.
- `generate_query_embedding()` : génération du vecteur d'une question.

## 5. Stockage vectoriel avec ChromaDB

Le fichier `vector_store.py` assure le stockage des chunks et de leurs embeddings dans ChromaDB.

Fonctionnalités :

- Initialisation d'une base vectorielle persistante.
- Création de la collection `agriculture_documents`.
- Enregistrement et mise à jour des chunks.
- Recherche des passages similaires à une question.
- Conservation des métadonnées : source, page et indice du chunk.
- Consultation des statistiques de la collection.
- Suppression des chunks associés à un document.

Le stockage est effectué dans `backend/vector_db/`. Ce dossier n'est pas dans le dépôt : au premier
démarrage, si la base est vide, l'API indexe toute seule les PDF de `backend/documents/agriculture`
(réglage `RAG_INDEXATION_AUTO`). Les documents ajoutés depuis le dashboard se réindexent avec le bouton « Réindexer ».

## 6. Indexation des documents

Le fichier `indexer.py` automatise le traitement des documents PDF.

Pipeline d'indexation :

```text
PDF
 ↓
Extraction du texte (pdf_loader.py)
 ↓
Découpage en chunks (text_chunker.py)
 ↓
Génération des embeddings (embeddings.py)
 ↓
Enregistrement dans ChromaDB (vector_store.py)
```

Dossier contenant les documents agricoles :

```text
backend/documents/agriculture/
```

Commande d'indexation :

```powershell
python -m app.services.rag.indexer
```

## 7. Recherche des passages pertinents

Le fichier `retriever.py` permet de rechercher les passages les plus pertinents à partir d'une question.

Fonctionnalités :

- Recherche sémantique dans ChromaDB.
- Récupération des meilleurs passages.
- Retour du contenu des passages.
- Identification du document source.
- Conservation des numéros de pages.
- Retour du score de distance.
- Préparation du contexte documentaire pour la future génération de réponses.

## 8. Intégration dans FastAPI

Le fichier `rag_routes.py` expose les fonctionnalités RAG sous forme d'endpoints API.

Le routeur est intégré dans `app/main.py`.

Endpoints développés :

| Méthode | URL              | Description                            |
| ------- | ---------------- | -------------------------------------- |
| POST    | `/rag/index`     | Indexer un document PDF                |
| POST    | `/rag/index-all` | Indexer tous les PDF agricoles         |
| POST    | `/rag/search`    | Rechercher les passages pertinents     |
| GET     | `/rag/stats`     | Consulter les statistiques de ChromaDB |

### Exemple de recherche

Requête :

```json
{
    "question": "Comment cultiver un olivier ?",
    "top_k": 5
}
```

Exemple de structure de réponse :

```json
{
    "success": true,
    "question": "Comment cultiver un olivier ?",
    "nombre_passages": 2,
    "passages": [
        {
            "contenu": "Contenu extrait du document...",
            "source": "guide_pratique_olivier.pdf",
            "page": 1,
            "score_distance": 0.245
        }
    ],
    "message": "Passages récupérés avec succès."
}
```

Les résultats dépendent du contenu réel des documents indexés.

## 9. Tests et vérifications

Vérification de PyMuPDF :

```powershell
python -c "import fitz; print('PyMuPDF fonctionne correctement')"
```

Vérification de ChromaDB :

```powershell
python -c "from app.services.rag.vector_store import get_collection_stats; print(get_collection_stats())"
```

Test de recherche :

```powershell
python -c "from app.services.rag.retriever import retrieve_context; print(retrieve_context('Comment cultiver un olivier ?', 5))"
```

Lancement du serveur :

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Documentation Swagger :

[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### État d'avancement de l'étape 4

- [x] Création du dossier RAG.
- [x] Création des fichiers du module RAG.
- [x] Extraction du texte PDF avec PyMuPDF.
- [x] Extraction du texte page par page.
- [x] Conservation des références des pages et des documents.
- [x] Découpage du texte en chunks.
- [x] Génération des embeddings.
- [x] Mise en place du stockage vectoriel avec ChromaDB.
- [x] Indexation des documents PDF.
- [x] Recherche des passages pertinents.
- [x] Intégration du module RAG dans FastAPI.
- [x] Validation complète des endpoints sur Swagger.



# Étape 5 — Intégration de l'intelligence artificielle (prochaine étape)

L'objectif est de connecter les différents composants intelligents de l'application afin de produire des conseils agricoles adaptés aux besoins de l'agriculteur.

### 1. RAG — Recherche documentaire

- Récupération des informations pertinentes dans les PDF agricoles.
- Transmission du contexte documentaire au modèle de langage.
- Conservation des sources et des numéros de pages.

### 2. LLM — Génération des réponses

- Génération de réponses à partir des questions des agriculteurs.
- Utilisation du contexte récupéré par le RAG.
- Réponses en français ou en arabe.
- Refus de fournir des informations non présentes dans les sources lorsque celles-ci sont insuffisantes.

### 3. VLM — Analyse des photos

- Analyse des images des cultures.
- Identification des problèmes visibles.
- Détection éventuelle des maladies et des anomalies.
- Combinaison des informations visuelles avec les connaissances documentaires.

### 4. Météo — Informations météorologiques

- Récupération des conditions météorologiques.
- Prise en compte de la météo dans les recommandations agricoles.
- Adaptation des conseils selon les conditions climatiques.

### 5. Vérification des réponses

- Vérification de la cohérence des réponses avec les documents.
- Affichage des sources et des pages utilisées.
- Signalement lorsque les documents ne contiennent pas suffisamment d'informations.
- Réduction des risques d'hallucination.

# Technologies utilisées

| Domaine                   | Technologies               |
| ------------------------- | -------------------------- |
| Backend                   | Python, FastAPI            |
| Base de données           | MySQL                      |
| Authentification          | JWT                        |
| Traitement PDF            | PyMuPDF                    |
| Découpage du texte        | Python                     |
| Embeddings                | Sentence Transformers      |
| Stockage vectoriel        | ChromaDB                   |
| Traitement des images     | Pillow                     |
| Intelligence artificielle | RAG, LLM, VLM              |
| Documentation API         | Swagger / OpenAPI          |
| Environnement             | Python Virtual Environment |

# Lancement du projet

Depuis le dossier `backend` :

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Documentation Swagger :

[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

**Projet : Assistant agricole intelligent (VLM + RAG)**

Objectif : développer un assistant intelligent permettant aux agriculteurs d'obtenir des conseils fiables à partir de photos, de questions et de documents agricoles.

## Étape 4 — Validation des comptes par l'administrateur
Un compte créé par `/auth/register` est **en attente** : la personne ne peut pas se connecter
tant qu'un administrateur ne l'a pas accepté.

### Ce qui change
- Nouvelle colonne `statut` dans `users` : `en_attente`, `valide` ou `refuse` (+ `valide_par`, `valide_le`).
- Login refusé (403) si le compte est en attente ou refusé. Un token déjà donné ne marche plus après un refus.
- Nouvelle section Swagger **Administration** (rôle `admin` seulement) :

| Méthode | URL | Description |
|---|---|---|
| GET | /admin/users?statut=en_attente | Lister les comptes (filtre par statut) |
| GET | /admin/users/{id} | Voir un compte |
| PATCH | /admin/users/{id}/valider | Accepter un compte |
| PATCH | /admin/users/{id}/refuser | Refuser un compte |

La validation se fait depuis le dashboard web (page « Comptes »).

### Mise à jour d'une base existante + compte admin
```powershell
cd backend
.\.venv\Scripts\python creer_admin.py ton.email@exemple.com MotDePasse1
```
Le script ajoute les nouvelles colonnes (les anciens comptes restent « valide ») et crée l'admin.

### Autres corrections
- `database/schema.sql` : colonne `statut` ajoutée.

## Étape 5 — Profil, mot de passe et statistiques admin

| Méthode | URL | Description |
|---|---|---|
| PATCH | /auth/me | Modifier son nom, son téléphone ou sa langue |
| POST | /auth/me/mot-de-passe | Changer son mot de passe (ancien + nouveau) |
| GET | /admin/stats | Statistiques : comptes, parcelles, questions, photos, satisfaction (admin) |

- Routes RAG protégées : `/rag/index`, `/rag/index-all`, `/rag/stats` réservées à l'admin et à l'expert ;
  `/rag/search` demande d'être connecté.

## Étape 6 — Réponse de l'assistant (VLM via Ollama)
`POST /conversations/{id}/messages` renvoie maintenant la réponse de l'assistant (champ `reponse`),
enregistrée dans l'historique avec `diagnostic`, `confiance` et `temps_reponse_ms`.

1. Installer Ollama : https://ollama.com/download
2. Télécharger le modèle : `ollama pull qwen3-vl:2b-instruct` (≈ 2 Go)
   (si le disque C: est plein : `setx OLLAMA_MODELS "D:\ollama\models"` puis redémarrer Ollama)
3. Vérifier : `GET /assistant/etat` → `"ollama": true, "modele_installe": true`

- Le modèle reçoit la question, les photos (réduites à 1024 px) et la parcelle (culture, surface, date de plantation).
- Il répond en JSON : observations, diagnostic, confiance (0 à 1), causes, actions, quand contacter un expert,
  questions complémentaires. Le backend en fait un texte clair, en français ou en arabe.
- Confiance < `SEUIL_CONFIANCE` (0,5) : la réponse le signale (sera envoyée à l'expert à l'étape F7).
- Si Ollama est arrêté ou le modèle absent : la question est enregistrée et `assistant_erreur` explique quoi faire.
- Réglages dans `.env` : `OLLAMA_URL`, `VLM_MODELE`, `VLM_TIMEOUT_S`.

## Étape 7 — Avis de l'agriculteur et vérification par un expert (F7)

**Idée :** une réponse de l'assistant part dans la **file de l'expert** quand
- sa confiance est sous `SEUIL_CONFIANCE` (0,5) → motif `confiance_basse` ;
- ou l'agriculteur dit qu'elle ne l'a **pas aidé** → motif `avis_negatif`.

L'expert la **valide**, la **corrige** (avec la bonne réponse) ou la **rejette**.
L'agriculteur voit le résultat dans sa conversation (`verification` dans chaque réponse).

| Route | Qui | Rôle |
|---|---|---|
| `POST /conversations/{id}/messages/{message_id}/avis` | agriculteur | `{"utile": false, "commentaire": "..."}` (un avis par réponse, modifiable) |
| `GET /expert/dossiers?statut=en_attente` | expert, admin | file de l'expert (`tous` = tous les dossiers) |
| `GET /expert/dossiers/{id}` | expert, admin | question + photos, réponse, avis, culture |
| `PATCH /expert/dossiers/{id}` | expert, admin | `{"decision": "corrige", "correction": "..."}` (`valide`, `corrige`, `rejete`) |

`GET /admin/stats` donne aussi le nombre de dossiers par statut (`expert`).

**Mise à jour de la base :** relancer `python creer_admin.py` (crée `feedbacks` et
`expert_validations`, ajoute les colonnes `motif` et `traite_le`).

## Étape 8 — Le RAG dans la réponse de l'assistant (F2)

Avant de répondre, le backend cherche dans les **documents agricoles** (RAG de Nour :
ChromaDB + `paraphrase-multilingual-MiniLM-L12-v2`) les 3 extraits les plus proches de
la question (et de la culture de la parcelle). Ils sont donnés au VLM, et la réponse
se termine par la liste numérotée **« Documents consultés »** ([1], [2]…).

- Les extraits trop éloignés de la question (`RAG_DISTANCE_MAX`, 0,65) sont ignorés.
- Chaque réponse garde ses sources (`sources` dans les messages, table `message_sources`).
- `GET /assistant/etat` indique si le RAG marche (`rag`, `rag_extraits`, `rag_erreur`).
- Si le RAG n'est pas installé, l'assistant répond quand même, sans documents.

**Installation** (≈ 300 Mo de bibliothèques + 0,5 Go pour le modèle d'embeddings) :

```powershell
pip install --no-cache-dir -r requirements.txt
python creer_admin.py
```

Mettre `HF_HOME=D:\hf_cache` dans `.env` si le disque C: est plein (modèle téléchargé au 1er démarrage).

## Étape 9 — L'agent : historique, météo, maladies, documents (F3)

Avant d'appeler le VLM, un **agent** lance des outils, dans cet ordre :

| Outil | Ce qu'il fait | Quand |
|---|---|---|
| `historique` | 3 derniers diagnostics de la même parcelle | parcelle choisie |
| `meteo` | météo actuelle + 3 jours ([Open-Meteo](https://open-meteo.com), gratuit, sans clé) | la parcelle a une latitude et une longitude |
| `maladie` | risque de maladies selon la culture et la météo (**règles indicatives**, pas un modèle entraîné) | météo disponible |
| `rag` | extraits des documents agricoles (étape 8) | toujours |
| `vlm` | réponse finale avec tout ce qui précède | toujours |

- La réponse contient une partie **« Météo et risques »** (pluie prévue → ne pas pulvériser, vent fort…).
- Chaque réponse garde ce que l'agent a fait : `outils` dans les messages, table `agent_traces`.
- Un outil en panne (pas d'internet…) n'empêche pas la réponse.
- `GET /parcelles/{id}/meteo` : météo et risques d'une parcelle, sans poser de question.

**Mise à jour de la base :** `python creer_admin.py`, puis redémarrer le serveur.

## Étape 10 — La voix et le tunisien en lettres latines (F4)

| Route | Rôle |
|---|---|
| `POST /conversations/{id}/messages/vocal` | question **parlée** (mp3, wav, m4a, ogg, webm… 10 Mo max) + 0 à 3 photos |
| `GET /conversations/{id}/messages/{message_id}/audio` | réponse de l'assistant **lue à voix haute** (mp3) |

- **Entrée vocale :** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) en local (modèle `WHISPER_MODELE`,
  `small` ≈ 0,5 Go, téléchargé au 1er usage dans `HF_HOME`). Il reconnaît le français et l'arabe / le tunisien.
  La réponse contient `transcription` (texte compris) et `langue_audio`.
- **Lecture vocale :** [edge-tts](https://github.com/rany2/edge-tts) avec une voix française (`fr-FR-DeniseNeural`)
  ou **tunisienne** (`ar-TN-HediNeural`). Il faut internet. Le mp3 est gardé dans `uploads/audio/`.
- **Tunisien en lettres latines** (« 3lech wra9 zitouna sfaret ? ») : détecté (`tunisien_latin: true`),
  réponse en arabe ; une translittération approximative en lettres arabes est donnée au modèle.
- `GET /assistant/etat` indique `voix_entree` et `voix_lecture`.

**Installation :** `pip install --no-cache-dir -r requirements.txt` (ajout de `faster-whisper` et `edge-tts`).

## Étape 11 — Tableau de bord admin (F8)

**Documents de la base de connaissances** (rôles admin et expert) :

| Route | Rôle |
|---|---|
| `GET /documents` | liste (les PDF déjà dans `documents/agriculture` sont ajoutés automatiquement) |
| `POST /documents` | ajouter un PDF (titre, culture, thème, langue) : il est indexé tout de suite |
| `POST /documents/{id}/reindexer` | refaire l'indexation (sans doublons) |
| `DELETE /documents/{id}` | supprimer le PDF et ses extraits dans ChromaDB |

**Statistiques** (`GET /admin/stats`) : en plus des comptes, parcelles, questions, photos, satisfaction
et file de l'expert, la partie `assistant` donne le **temps de réponse** (moyen, max), les **questions sans
réponse**, les **5 maladies les plus fréquentes** et les **outils de l'agent** (appels, échecs, durée).

**Comptes :** `PATCH /admin/users/{id}/desactiver` et `/reactiver` (un administrateur ne peut pas être désactivé).

**Mise à jour de la base :** `python creer_admin.py`, puis redémarrer le serveur.

## Étape 12 — Journal des traitements (F5) et comptes créés par l'admin (F6)

| Route | Qui | Rôle |
|---|---|---|
| `GET /parcelles/{id}/traitements` | agriculteur | journal de la parcelle (le plus récent d'abord) |
| `POST /parcelles/{id}/traitements` | agriculteur | `{"date": "2026-11-28", "type": "fongicide", "produit": "bouillie bordelaise", "quantite": "2 kg"}` |
| `DELETE /parcelles/{id}/traitements/{traitement_id}` | agriculteur | supprimer une ligne |
| `POST /admin/users` | admin | créer un compte **déjà validé** (expert par défaut) |

Types : `engrais`, `fongicide`, `insecticide`, `herbicide`, `irrigation`, `taille`, `recolte`, `autre`.
L'outil `historique` de l'agent donne au modèle les 5 derniers traitements et les derniers diagnostics,
avec « il y a N jours » (ex. « fongicide il y a 14 jours » → l'assistant en tient compte).

**Mise à jour de la base :** `python creer_admin.py`, puis redémarrer le serveur.

## Étape 13 — RAG complet (F2) : Word, pages web, recherche hybride, filtres

- **Types de documents :** PDF, **Word (.docx)** (paragraphes + tableaux) et **pages web** (texte visible, sans menus ni scripts).
- **Métadonnées :** culture, région, saison (`printemps`, `ete`, `automne`, `hiver`, `toute_annee`), langue, thème.
  Un document sans culture/région/saison est **général** : il passe tous les filtres.
- **Recherche hybride :** sémantique (ChromaDB) + **mots-clés BM25** (noms précis : « Phytophthora »),
  fusionnées par *Reciprocal Rank Fusion*. L'assistant l'utilise avec la culture de la parcelle comme filtre.

| Route | Qui | Rôle |
|---|---|---|
| `POST /documents` | admin, expert | PDF **ou Word**, avec culture, région, saison, langue, thème |
| `POST /documents/web` | admin, expert | `{"url": "https://...", "culture": "olivier"}` |
| `PATCH /documents/{id}` | admin, expert | changer les métadonnées (réindexation automatique) |
| `POST /documents/recherche` | connecté | `{"question": "...", "culture": "tomate", "saison": "printemps", "mode": "hybride"}` |

**Installation :** `pip install --no-cache-dir -r requirements.txt` (ajout de `python-docx` et `rank-bm25`), puis `python creer_admin.py`.

## Étape 14 — Agent LangGraph et reconnaissance de maladies sur photo (F3)

L'agent est un **graphe [LangGraph](https://langchain-ai.github.io/langgraph/)** : il **choisit son chemin** selon la situation.

```
START ─► historique ─┬─► meteo ─┬─► maladie ─► rag ─► vlm ─► END
      (si parcelle)  │ (si GPS) │  (météo et/ou photo d'une culture connue)
                     └──────────┴─────────────► rag
```

| Situation | Chemin |
|---|---|
| tomate + GPS + photo | historique → meteo → maladie → rag → vlm |
| tomate + photo, sans GPS | historique → maladie → rag → vlm |
| olivier sans GPS ni photo | historique → rag → vlm |
| sans parcelle | rag → vlm |

- **Outil maladie** : règles météo + **modèle d'images** `linkanjarad/mobilenet_v2_1.0_224-plant-disease-identification`
  (MobileNetV2 affiné sur PlantVillage, ≈ 95 % de précision sur ce jeu). Les probabilités sont gardées pour la culture
  de la parcelle (tomate, agrumes). Pour l'olivier, le blé et le palmier, il n'y a pas de classes : l'agent garde les règles.
  Autre modèle possible avec `MALADIE_MODELE` dans `.env`.
- La réponse affiche « Reconnaissance sur la photo : Mildiou (75 %)… (estimation indicative) ».
- `GET /assistant/etat` : `agent` (`langgraph` ou `séquentiel` si LangGraph n'est pas installé) et `modele_maladies`.

**Installation :** `pip install --no-cache-dir -r requirements.txt` (ajout de `langgraph` et `transformers`).

## Étape 15 — Performance et sécurité

**Performance**
- `POST /conversations/{id}/messages/flux` : **réponse en direct** (Server-Sent Events). L'application voit
  chaque outil de l'agent (`outil`), la génération (`generation` : nombre de jetons) puis la réponse complète (`fin`).
- **Cache** : exactement la même demande (question, contexte, photos) → réponse immédiate (`CACHE_TTL_S`, 1 h).
  La météo d'une parcelle est gardée 30 min (`METEO_CACHE_S`).
- **Modèle gardé en mémoire** dans Ollama (`VLM_KEEP_ALIVE=30m`) et **préchauffé** au démarrage du serveur.

**Sécurité**
- `ENVIRONNEMENT=prod` : le serveur refuse de démarrer avec une clé JWT faible. Générer une clé :
  `python -c "import secrets; print(secrets.token_urlsafe(48))"` → `JWT_SECRET=...` dans `.env`.
- **Anti force brute** : 10 essais ratés par identifiant → bloqué 15 min (429).
- **Limite de questions** : 10 par minute et par compte (429).
- En-têtes `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` ; `HTTPS=true` ajoute HSTS.
- `CORS_ORIGINES` : adresses autorisées (ex. celle du dashboard) au lieu de `*`.
- HTTPS : à mettre au déploiement derrière un proxy (voir l'étape 16, Docker).

## Étape 16 — Tests automatiques (pytest), Docker et PostgreSQL

### Tests pytest (sans serveur, sans base, sans Ollama)

```powershell
cd backend
pip install -r requirements-dev.txt
pytest
```

**55 tests** dans `backend/tests/` : comptes, parcelles et traitements, météo, assistant (agent LangGraph,
photos, langues, réponse en direct, cache, limites), expert, documents (PDF, Word, web, recherche hybride,
filtres), voix, sécurité. Tout ce qui est externe est simulé (`tests/fakes/` : ChromaDB, embeddings,
modèle de maladies, Whisper, voix ; Ollama et Open-Meteo dans `conftest.py`) ; base SQLite temporaire.
Les mêmes tests tournent sur PostgreSQL : `TEST_DATABASE_URL=postgresql+psycopg://... pytest`.

**GitHub Actions** (`.github/workflows/tests.yml`) : à chaque push / Pull Request, pytest sur SQLite
**et** sur PostgreSQL, plus la vérification de `docker-compose.yml`.

### Docker : tout le projet en une commande

```bash
cp .env.docker.example .env        # puis mettre de vrais mots de passe et une JWT_SECRET
docker compose up -d               # PostgreSQL + Ollama (+ téléchargement du modèle) + API
# API : http://localhost:8000/docs
docker compose --profile https up -d   # + HTTPS automatique (Caddy, Let's Encrypt) avec DOMAINE=...
```

| Service | Rôle |
|---|---|
| `db` | PostgreSQL 16 (demandé par le cahier des charges) |
| `ollama` + `ollama-modele` | serveur du VLM + téléchargement du modèle au 1er démarrage |
| `api` | FastAPI ; au démarrage : attente de la base, `creer_admin.py`, puis uvicorn |
| `caddy` (profil `https`) | HTTPS automatique devant l'API (réponses en direct comprises) |
| `dashboard` | dashboard web (nginx) sur http://localhost:8080, `/api` envoyé vers `api` |

Volumes : base, modèles Ollama, photos, documents, ChromaDB, modèles Hugging Face.

### PostgreSQL ou MySQL

Le code marche avec les deux (et SQLite pour les tests) : il suffit de changer `DATABASE_URL`.
- MySQL (XAMPP, en local) : `mysql+pymysql://root:@localhost:3307/agri_assistant?charset=utf8mb4`
- PostgreSQL (Docker, cahier des charges) : `postgresql+psycopg://agri:mdp@localhost:5432/agri_assistant`

`creer_admin.py` crée toutes les tables sur n'importe quelle base ; les mises à jour des anciennes bases
ne s'appliquent qu'à MySQL. Les types ENUM ont un nom (obligatoire pour PostgreSQL).

## Dashboard web — administrateur et expert (F6, F7, F8)

Application web React (dossier `dashboard/`) pour l'administrateur et l'expert agricole.
Les agriculteurs, eux, utilisent l'application mobile.

| Page | Qui | Ce qu'on y fait |
|---|---|---|
| Tableau de bord | admin | indicateurs (comptes, questions, satisfaction, temps de réponse), **chaîne de l'agent** (appels, échecs, durée de chaque outil LangGraph), diagnostics fréquents, langues, photos, parcelles, état du système (Ollama, VLM, RAG, voix, modèle de maladies) |
| Comptes | admin | valider / refuser les inscriptions, désactiver / réactiver, créer un compte (expert par défaut), recherche |
| File de l'expert | admin, expert | dossiers à vérifier (confiance basse ou réponse jugée pas utile) : question, photos, réponse, outils de l'agent, documents consultés, avis ; décision *valider*, *corriger* (texte obligatoire) ou *rejeter* |
| Documents | admin, expert | ajouter un PDF / Word / une page web avec culture, saison, région, langue, thème ; modifier, réindexer, supprimer ; **tester la recherche** (hybride, sens, mots-clés) |
| Parcelles | admin | toutes les parcelles avec leur agriculteur, surface, GPS, nombre de questions et de traitements ; supprimer |
| Conversations | admin | recherche par mot, culture, langue ; lecture de l'échange complet (photos, outils de l'agent, sources, avis, correction) ; supprimer |
| Journal de l'agent | admin | chaque outil lancé (historique, météo, maladie, documents, VLM) avec sa durée et son résultat ; filtre « échecs seulement » |
| Assistant IA | admin | choisir le modèle VLM parmi ceux installés dans Ollama, seuil de confiance, RAG activé ou non, nombre d'extraits, longueur des réponses |

Dans **Comptes**, le menu « ⋯ » de chaque ligne permet aussi de **modifier** un compte (nom, contact, rôle, langue),
de lui donner un **nouveau mot de passe** et de le **supprimer** avec toutes ses données (il faut taper son nom
pour confirmer). Un administrateur ne peut être ni désactivé ni supprimé.

Dans la **file de l'expert**, une réponse validée ou corrigée peut être **ajoutée à la base de connaissances** (F7) :
la question et la bonne réponse deviennent un document Word indexé dans le RAG, que l'assistant utilise ensuite.

Routes ajoutées pour ces pages :

| Méthode | URL | Description |
|---|---|---|
| PATCH / DELETE | /admin/users/{id} | Modifier / supprimer un compte |
| POST | /admin/users/{id}/mot-de-passe | Nouveau mot de passe donné par l'admin |
| GET / DELETE | /admin/parcelles, /admin/parcelles/{id} | Toutes les parcelles / supprimer |
| GET | /admin/conversations?q=&culture=&langue= | Conversations des agriculteurs |
| GET | /admin/journal?outil=&echecs=true | Journal de l'agent |
| GET / PATCH | /admin/parametres | Réglages de l'assistant (gardés dans la table `parametres`) |
| POST | /expert/dossiers/{id}/base | Ajouter une réponse vérifiée à la base de connaissances |

Après la mise à jour : `python creer_admin.py` (crée la table `parametres`), puis redémarrer le serveur.

Interface en **français et en arabe** (de droite à gauche), thème clair et sombre, adaptée au téléphone.
Chaque graphique a une vue « Voir les chiffres » (tableau), les états ont toujours une icône et un texte.

Technologies : React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router, Vitest.

### Lancer en développement

```powershell
# 1) le backend (port 8000), dans un premier terminal
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000

# 2) le dashboard, dans un second terminal (Node.js 20 ou plus)
cd dashboard
npm install
npm run dev          # http://localhost:5173  (connexion : admin@agri.tn / Admin1234)
```

Vite envoie `/api/...` vers le backend (pas de problème de CORS). Si le backend tourne sur un autre
port : `$env:API_CIBLE="http://127.0.0.1:8001"; npm run dev`.

### Tests et compilation

```powershell
cd dashboard
npm test             # 26 tests Vitest (connexion, rôles, tableau de bord, comptes, parcelles, conversations, journal, réglages, expert, documents)
npm run build        # vérification TypeScript + fichiers dans dist/
```

Les tests tournent aussi dans GitHub Actions (job « dashboard »).

### Docker

`docker compose up -d` lance aussi le service `dashboard` (nginx) : **http://localhost:8080**.
nginx sert l'application et envoie `/api` vers le service `api`.


## Application mobile Flutter (agriculteur)

Dossier `mobile/` : voir [mobile/README.md](mobile/README.md). Ouverte dans Android Studio, lancée sur un téléphone
Android branché en USB. Le backend doit écouter sur le réseau (`--host 0.0.0.0`) et le téléphone doit être sur le
même Wi-Fi que le PC.


## Évaluation et conformité au cahier des charges

- `evaluation/` : jeu de test (40 questions fr / ar / tunisien), scripts de mesure (système complet, RAG, voix,
  modèle de maladies) et notebooks Colab (entraînement du ViT, fine-tuning LoRA du VLM). Voir
  [evaluation/README.md](evaluation/README.md).
- `docs/conformite.md` : chaque exigence du cahier des charges, où elle est réalisée et comment elle est testée.

Nouveaux réglages du `.env` :

| Réglage | Rôle |
|---|---|
| `RAG_EMBEDDINGS` | modèle d'embeddings (par défaut MiniLM multilingue ; `intfloat/multilingual-e5-small` comme dans le cahier). Chaque modèle a sa collection, remplie au démarrage |
| `MALADIE_CULTURES` | cultures reconnues sur photo (`tomate,agrumes`, + `olivier` avec le modèle entraîné par le notebook) |
| `METEO_DECIMALES` | précision de la position envoyée à Open-Meteo (2 décimales ≈ 1 km : la position exacte ne sort pas du serveur) |

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://root:@localhost:3307/agri_assistant?charset=utf8mb4"
    jwt_secret: str = "dev-secret-a-changer"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # --- Assistant IA (VLM servi par Ollama, cahier des charges F1) ---
    ollama_url: str = "http://localhost:11434"
    vlm_modele: str = "qwen3-vl:2b-instruct"   # petit modèle (≈ 2 Go), sans mode « thinking »
    vlm_timeout_s: int = 300          # un PC sans carte graphique peut être lent
    vlm_max_mots: int = 700           # nombre maximum de tokens générés par réponse
    seuil_confiance: float = 0.5      # en dessous : la réponse est signalée comme douteuse

    # --- RAG dans la réponse (cahier des charges F2) ---
    rag_actif: bool = True            # False = l'assistant répond sans les documents
    rag_nb_passages: int = 3          # nombre d'extraits de documents donnés au modèle
    rag_distance_max: float = 0.65    # au-dessus : extrait trop éloigné de la question, ignoré
    hf_home: str = ""                 # dossier du modèle d'embeddings (ex. D:\hf_cache si C: est plein)

    # --- Agent : outils météo, maladies, historique (cahier des charges F3) ---
    meteo_url: str = "https://api.open-meteo.com/v1/forecast"   # gratuit, sans clé
    meteo_decimales: int = 2   # confidentialité : position envoyée à ~1 km près (2 décimales)
    meteo_timeout_s: int = 8
    meteo_jours: int = 3              # jours de prévision donnés à l'assistant

    # --- Modèle de maladies sur image (F3) : classifieur PlantVillage (Hugging Face) ---
    maladie_actif: bool = True
    maladie_modele: str = "linkanjarad/mobilenet_v2_1.0_224-plant-disease-identification"
    # Cultures connues du modèle. Après le notebook d'entraînement (ViT avec l'olivier) :
    # MALADIE_MODELE=chemin/vers/modele_maladies et MALADIE_CULTURES=tomate,agrumes,olivier
    maladie_cultures: str = "tomate,agrumes"

    # --- Voix (cahier des charges F4) ---
    whisper_modele: str = "small"     # tiny / base / small / medium : plus gros = plus juste mais plus lent
    tts_voix_fr: str = "fr-FR-DeniseNeural"
    tts_voix_ar: str = "ar-TN-HediNeural"   # voix tunisienne (ou ar-TN-ReemNeural)

    # --- Performance (étape 15) ---
    vlm_keep_alive: str = "30m"       # Ollama garde le modèle en mémoire (pas de rechargement à chaque question)
    vlm_prechauffage: bool = True     # charge le modèle au démarrage du serveur
    rag_indexation_auto: bool = True   # base ChromaDB vide au démarrage -> indexe les PDF de documents/agriculture
    # Modèle d'embeddings (textes FR + AR -> vecteurs). Le cahier des charges cite BGE-M3 ou multilingual-e5 :
    # RAG_EMBEDDINGS=intfloat/multilingual-e5-small (comparer avec evaluation/evaluer_rag.py avant de changer).
    # Chaque modèle a sa propre collection ChromaDB, remplie automatiquement au démarrage.
    rag_embeddings: str = "paraphrase-multilingual-MiniLM-L12-v2"
    cache_actif: bool = True          # même question + mêmes photos + même contexte -> réponse immédiate
    cache_ttl_s: int = 3600
    cache_max: int = 200
    meteo_cache_s: int = 1800         # la météo d'une parcelle est gardée 30 min

    # --- Sécurité (étape 15) ---
    environnement: str = "dev"        # "prod" : clé JWT forte obligatoire
    cors_origines: str = "*"          # ex. "https://admin.mon-site.tn,https://localhost:4200"
    https: bool = False               # True derrière HTTPS : ajoute l'en-tête HSTS
    limite_login_essais: int = 10     # essais ratés par identifiant...
    limite_login_minutes: int = 15    # ...pendant cette durée
    limite_questions_minute: int = 10  # questions à l'assistant par compte et par minute

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

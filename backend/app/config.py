from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://root:@localhost:3307/agri_assistant?charset=utf8mb4"
    jwt_secret: str = "dev-secret-a-changer"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # --- Emails (validation des comptes) ---
    # Si smtp_host est vide, les emails ne partent pas : ils sont enregistrés
    # dans backend/emails_dev/ et visibles sur /dev/emails (pratique pour tester).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Assistant agricole <no-reply@agri.tn>"
    # Durée de validité des boutons Accepter / Refuser reçus par l'admin
    decision_lien_heures: int = 72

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
    meteo_timeout_s: int = 8
    meteo_jours: int = 3              # jours de prévision donnés à l'assistant

    # --- Modèle de maladies sur image (F3) : classifieur PlantVillage (Hugging Face) ---
    maladie_actif: bool = True
    maladie_modele: str = "linkanjarad/mobilenet_v2_1.0_224-plant-disease-identification"

    # --- Voix (cahier des charges F4) ---
    whisper_modele: str = "small"     # tiny / base / small / medium : plus gros = plus juste mais plus lent
    tts_voix_fr: str = "fr-FR-DeniseNeural"
    tts_voix_ar: str = "ar-TN-HediNeural"   # voix tunisienne (ou ar-TN-ReemNeural)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

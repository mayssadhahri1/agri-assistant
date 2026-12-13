
from sentence_transformers import SentenceTransformer

from app.config import settings


# Modèle choisi dans le .env (RAG_EMBEDDINGS). Par défaut : paraphrase-multilingual-MiniLM-L12-v2.
MODEL_NAME = settings.rag_embeddings

# Les modèles e5 ont été entraînés avec un préfixe : « query: » pour la question, « passage: » pour les extraits.
_E5 = "e5" in MODEL_NAME.lower()

model = SentenceTransformer(MODEL_NAME)


def generate_embeddings(texts, prefixe="passage: "):
    """
    Transforme une liste de textes en vecteurs.
    Fonctionne avec le français et l'arabe.
    """

    if not texts:
        return []

    if _E5:
        texts = [prefixe + t for t in texts]

    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    return embeddings.tolist()


def generate_query_embedding(question):
    """
    Transforme une question en vecteur.
    """

    embeddings = generate_embeddings([question], prefixe="query: ")

    return embeddings[0]

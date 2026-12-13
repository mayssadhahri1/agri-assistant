"""Faux modèle d'embeddings : vecteur « sac de mots » haché (deux textes proches partagent des mots)."""
import hashlib
import re
import unicodedata


class _Vecteurs(list):
    def tolist(self):
        return list(self)


class SentenceTransformer:
    def __init__(self, nom):
        self.nom = nom

    def encode(self, textes, normalize_embeddings=True, convert_to_numpy=True):
        sortie = _Vecteurs()
        for t in textes:
            v = [0.0] * 256
            t = re.sub(r"^(query|passage): ", "", t)   # préfixes des modèles e5
            t = "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c))
            for mot in re.findall(r"\w{4,}", t):
                v[int(hashlib.md5(mot[:6].encode()).hexdigest(), 16) % 256] += 1
            sortie.append(v)
        return sortie

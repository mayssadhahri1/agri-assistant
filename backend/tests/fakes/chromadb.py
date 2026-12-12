"""Faux ChromaDB en mémoire (distance cosinus), avec l'API utilisée par le RAG."""
import math


class _Collection:
    def __init__(self):
        self.donnees = {}

    def count(self):
        return len(self.donnees)

    def upsert(self, ids, documents, embeddings, metadatas):
        for i, d, e, m in zip(ids, documents, embeddings, metadatas):
            self.donnees[i] = (d, e, m)

    def _garde(self, meta, where):
        return all(meta.get(k) == v for k, v in (where or {}).items())

    def get(self, where=None, include=None):
        ids = [i for i, (_, _, m) in self.donnees.items() if self._garde(m, where)]
        return {"ids": ids, "documents": [self.donnees[i][0] for i in ids],
                "metadatas": [self.donnees[i][2] for i in ids]}

    def delete(self, ids):
        for i in ids:
            self.donnees.pop(i, None)

    def query(self, query_embeddings, n_results, include=None):
        q = query_embeddings[0]

        def distance(e):
            num = sum(a * b for a, b in zip(q, e))
            return 1 - num / ((math.sqrt(sum(a * a for a in q)) or 1) * (math.sqrt(sum(b * b for b in e)) or 1))

        tri = sorted(self.donnees.items(), key=lambda kv: distance(kv[1][1]))[:n_results]
        return {"ids": [[i for i, _ in tri]], "documents": [[v[0] for _, v in tri]],
                "metadatas": [[v[2] for _, v in tri]], "distances": [[distance(v[1]) for _, v in tri]]}


class PersistentClient:
    def __init__(self, path=None):
        self.collection = _Collection()

    def get_or_create_collection(self, name, metadata=None):
        return self.collection

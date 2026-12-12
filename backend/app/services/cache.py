"""Étape 15 : petit cache en mémoire avec durée de vie (TTL) et taille maximale (LRU)."""
import threading
import time
from collections import OrderedDict


class CacheTTL:
    def __init__(self, ttl_s: int, taille_max: int = 200):
        self.ttl_s, self.taille_max = ttl_s, taille_max
        self._donnees: OrderedDict = OrderedDict()
        self._verrou = threading.Lock()
        self.succes = self.echecs = 0     # pour les statistiques

    def lire(self, cle):
        with self._verrou:
            element = self._donnees.get(cle)
            if element is None or element[0] < time.monotonic():
                self._donnees.pop(cle, None)
                self.echecs += 1
                return None
            self._donnees.move_to_end(cle)
            self.succes += 1
            return element[1]

    def ecrire(self, cle, valeur) -> None:
        with self._verrou:
            self._donnees[cle] = (time.monotonic() + self.ttl_s, valeur)
            self._donnees.move_to_end(cle)
            while len(self._donnees) > self.taille_max:
                self._donnees.popitem(last=False)

    def vider(self) -> None:
        with self._verrou:
            self._donnees.clear()

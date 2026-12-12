"""Étape 15 : limites de débit (anti force brute et anti abus de l'assistant), en mémoire."""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, status


class Limiteur:
    """Fenêtre glissante : au plus `maximum` événements par `fenetre_s` secondes pour une clé."""

    def __init__(self):
        self._evenements = defaultdict(deque)
        self._verrou = threading.Lock()

    def _nettoyer(self, cle: str, fenetre_s: float) -> deque:
        file = self._evenements[cle]
        limite = time.monotonic() - fenetre_s
        while file and file[0] < limite:
            file.popleft()
        return file

    def compter(self, cle: str, fenetre_s: float) -> int:
        with self._verrou:
            return len(self._nettoyer(cle, fenetre_s))

    def noter(self, cle: str) -> None:
        with self._verrou:
            self._evenements[cle].append(time.monotonic())

    def effacer(self, cle: str) -> None:
        with self._verrou:
            self._evenements.pop(cle, None)

    def verifier(self, cle: str, maximum: int, fenetre_s: float, message: str) -> None:
        """Note l'événement, ou refuse (429) si la limite est atteinte."""
        with self._verrou:
            file = self._nettoyer(cle, fenetre_s)
            if len(file) >= maximum:
                attente = int(fenetre_s - (time.monotonic() - file[0])) + 1
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, message,
                                    headers={"Retry-After": str(attente)})
            file.append(time.monotonic())


limiteur = Limiteur()

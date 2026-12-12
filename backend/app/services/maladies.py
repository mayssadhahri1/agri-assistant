"""F3 : risque de maladies selon la culture et la météo (règles simples).

Ce n'est PAS un modèle entraîné : ce sont des règles agronomiques générales
(beaucoup de maladies à champignons aiment l'humidité et les températures douces).
Le risque est indicatif ; le diagnostic se fait sur le terrain.
"""
from dataclasses import dataclass

from .meteo import Meteo


@dataclass
class Risque:
    maladie: str
    niveau: str        # "élevé" ou "moyen"
    raison: str


# culture -> (maladie, humidité mini %, température mini °C, température maxi °C)
REGLES = {
    "olivier": [("Œil de paon (cycloconium)", 80, 10, 25)],
    "tomate": [("Mildiou", 85, 10, 25), ("Oïdium", 60, 20, 30)],
    "ble": [("Septoriose", 80, 10, 25), ("Rouille brune", 70, 15, 25)],
    "agrumes": [("Gommose (Phytophthora)", 80, 15, 30)],
    "palmier_dattier": [("Pourriture des inflorescences (khamedj)", 70, 15, 30)],
}


def evaluer_risques(culture: str | None, meteo: Meteo) -> list[Risque]:
    if not culture or culture not in REGLES:
        return []
    temperatures = [j.t_max for j in meteo.jours if j.t_max is not None]
    temperatures += [j.t_min for j in meteo.jours if j.t_min is not None]
    if meteo.temperature is not None:
        temperatures.append(meteo.temperature)
    if not temperatures:
        return []
    t_moy = sum(temperatures) / len(temperatures)
    humidite = meteo.humidite_max()
    pluie = meteo.pluie_totale()

    risques = []
    for maladie, hum_min, t_min, t_max in REGLES[culture]:
        if not (t_min <= t_moy <= t_max):
            continue
        if humidite >= hum_min and pluie >= 2:
            niveau = "élevé"
        elif humidite >= hum_min or pluie >= 2:
            niveau = "moyen"
        else:
            continue
        risques.append(Risque(maladie, niveau,
                              f"humidité jusqu'à {humidite} %, pluie {pluie} mm, environ {round(t_moy)} °C"))
    return risques

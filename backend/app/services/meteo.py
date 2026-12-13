"""F3 : météo de la parcelle avec Open-Meteo (gratuit, sans clé).

https://open-meteo.com — on demande la météo actuelle et une prévision sur quelques jours.
"""
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from ..config import settings


class MeteoIndisponible(Exception):
    """Pas d'internet, service en panne ou réponse illisible."""


@dataclass
class Jour:
    date: str
    t_min: float | None
    t_max: float | None
    pluie_mm: float | None
    proba_pluie: int | None       # %
    humidite: int | None          # % (moyenne du jour)


@dataclass
class Meteo:
    temperature: float | None     # °C maintenant
    humidite: int | None          # % maintenant
    vent: float | None            # km/h maintenant
    jours: list[Jour] = field(default_factory=list)

    def pluie_totale(self) -> float:
        return round(sum(j.pluie_mm or 0 for j in self.jours), 1)

    def proba_pluie_max(self) -> int:
        return max((j.proba_pluie or 0 for j in self.jours), default=0)

    def humidite_max(self) -> int:
        valeurs = [j.humidite for j in self.jours if j.humidite is not None]
        if self.humidite is not None:
            valeurs.append(self.humidite)
        return max(valeurs, default=0)

    def resume(self) -> str:
        """Une ligne lisible pour l'agriculteur et pour le modèle."""
        parties = []
        if self.temperature is not None:
            parties.append(f"{round(self.temperature)} °C")
        if self.humidite is not None:
            parties.append(f"humidité {self.humidite} %")
        if self.vent is not None:
            parties.append(f"vent {round(self.vent)} km/h")
        if self.jours:
            t_min = min((j.t_min for j in self.jours if j.t_min is not None), default=None)
            t_max = max((j.t_max for j in self.jours if j.t_max is not None), default=None)
            prevision = f"{len(self.jours)} prochains jours : pluie {self.pluie_totale()} mm"
            if self.proba_pluie_max():
                prevision += f" (risque de pluie jusqu'à {self.proba_pluie_max()} %)"
            if t_min is not None and t_max is not None:
                prevision += f", de {round(t_min)} à {round(t_max)} °C"
            parties.append(prevision)
        return ", ".join(parties)


def _nombre(liste, i):
    try:
        return liste[i]
    except (IndexError, TypeError):
        return None


def _entier(v):
    """Humidité, probabilité de pluie : en % entier (le service peut envoyer 82.5)."""
    return None if v is None else int(round(v))


_cache_meteo = None


def lire_meteo(latitude: float, longitude: float) -> Meteo:
    """Météo actuelle + prévision (gardée METEO_CACHE_S secondes par position, étape 15)."""
    global _cache_meteo
    if _cache_meteo is None:
        from .cache import CacheTTL
        _cache_meteo = CacheTTL(settings.meteo_cache_s, 500)
    cle = (round(latitude, 3), round(longitude, 3))   # ≈ 100 m
    meteo = _cache_meteo.lire(cle)
    if meteo is None:
        meteo = _lire_meteo_service(latitude, longitude)
        _cache_meteo.ecrire(cle, meteo)
    return meteo


def _lire_meteo_service(latitude: float, longitude: float) -> Meteo:
    """Météo actuelle + prévision à la position de la parcelle (appel à Open-Meteo)."""
    # Confidentialité (cahier des charges) : la position exacte de la parcelle ne sort pas du serveur,
    # Open-Meteo reçoit une position arrondie (2 décimales ≈ 1 km), suffisante pour la météo.
    params = {
        "latitude": round(latitude, settings.meteo_decimales),
        "longitude": round(longitude, settings.meteo_decimales),
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                 "precipitation_probability_max,relative_humidity_2m_mean",
        "forecast_days": settings.meteo_jours,
        "timezone": "Africa/Tunis",   # obligatoire quand on demande des valeurs par jour
    }
    url = settings.meteo_url + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=settings.meteo_timeout_s) as r:
            data = json.loads(r.read())
    except Exception as e:
        raise MeteoIndisponible(f"Météo indisponible ({type(e).__name__})") from e

    actuel = data.get("current") or {}
    jour = data.get("daily") or {}
    jours = [
        Jour(
            date=d,
            t_min=_nombre(jour.get("temperature_2m_min"), i),
            t_max=_nombre(jour.get("temperature_2m_max"), i),
            pluie_mm=_nombre(jour.get("precipitation_sum"), i),
            proba_pluie=_entier(_nombre(jour.get("precipitation_probability_max"), i)),
            humidite=_entier(_nombre(jour.get("relative_humidity_2m_mean"), i)),
        )
        for i, d in enumerate(jour.get("time") or [])
    ]
    return Meteo(
        temperature=actuel.get("temperature_2m"),
        humidite=_entier(actuel.get("relative_humidity_2m")),
        vent=actuel.get("wind_speed_10m"),
        jours=jours,
    )


def conseils_traitement(meteo: Meteo) -> list[str]:
    """Conseils pratiques liés à la météo (pulvérisation, irrigation)."""
    conseils = []
    if meteo.proba_pluie_max() >= 60 or meteo.pluie_totale() >= 5:
        conseils.append("Pluie prévue : éviter de pulvériser un traitement, il serait lessivé.")
    if meteo.vent is not None and meteo.vent >= 20:
        conseils.append("Vent fort : ne pas pulvériser (dérive du produit).")
    if meteo.pluie_totale() >= 5:
        conseils.append("Pluie prévue : réduire ou retarder l'irrigation.")
    return conseils

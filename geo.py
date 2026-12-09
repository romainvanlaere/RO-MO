"""Géographie : distance à vol d'oiseau, arcs de grand cercle pour la carte, coordonnées via Nominatim.

Nominatim (nominatim.openstreetmap.org) est un service public gratuit : une requête par seconde au plus.
"""
from __future__ import annotations

from math import asin, atan2, cos, degrees, radians, sin, sqrt

import requests

NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "A4.7-flux-logistiques/1.0 (projet etudiant)"}  # exigé par Nominatim
TIMEOUT = 20


class ErreurAPI(Exception):
    """Erreur lisible : service injoignable, réponse invalide, ville introuvable…"""


class ErreurReseau(ErreurAPI):
    """Le service n'a pas pu être contacté (pas de connexion, délai dépassé, refus)."""


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance à vol d'oiseau en km."""
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(a))


def arc(lat1: float, lon1: float, lat2: float, lon2: float, n: int = 48) -> list[tuple[float, float]]:
    """Points du grand cercle entre deux villes (la plus courte route à la surface du globe).

    Les longitudes sont « déroulées » (jamais d'écart > 180° entre deux points) pour qu'une liaison
    qui traverse le méridien ±180° reste une ligne continue sur la carte.
    """
    p1, l1, p2, l2 = map(radians, (lat1, lon1, lat2, lon2))
    d = 2 * asin(sqrt(sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin((l2 - l1) / 2) ** 2))
    if d < 1e-9:
        return [(lat1, lon1), (lat2, lon2)]
    pts, prec = [], lon1
    for k in range(n + 1):
        f = k / n
        a, b = sin((1 - f) * d) / sin(d), sin(f * d) / sin(d)
        x = a * cos(p1) * cos(l1) + b * cos(p2) * cos(l2)
        y = a * cos(p1) * sin(l1) + b * cos(p2) * sin(l2)
        z = a * sin(p1) + b * sin(p2)
        lat, lon = degrees(atan2(z, sqrt(x * x + y * y))), degrees(atan2(y, x))
        while lon - prec > 180:
            lon -= 360
        while lon - prec < -180:
            lon += 360
        pts.append((lat, lon))
        prec = lon
    return pts


def geocoder(nom: str) -> tuple[float, float, str]:
    """Coordonnées d'une ville (API Nominatim) : (latitude, longitude, libellé complet)."""
    try:
        r = requests.get(NOMINATIM, params={"q": nom, "format": "jsonv2", "limit": 1}, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        raise ErreurReseau(f"Service injoignable ({e.__class__.__name__}). Vérifiez la connexion Internet.") from e
    except ValueError as e:
        raise ErreurAPI("Réponse invalide du service.") from e
    if not isinstance(data, list) or not data:
        raise ErreurAPI(f"« {nom} » est introuvable.")
    return float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", nom)

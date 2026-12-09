"""Données du projet : villes connues (coordonnées) et jeu de test de l'annexe du sujet."""
from __future__ import annotations

import unicodedata

# Villes connues (latitude, longitude) : permet de saisir un site sans Internet.
# Pour toute autre ville, l'application interroge l'API Nominatim (OpenStreetMap).
VILLES = {
    # Les 12 villes de l'annexe
    "Louisville": (38.2527, -85.7585), "Los Angeles": (34.0522, -118.2437), "Mexico": (19.4326, -99.1332),
    "Shenzhen": (22.5431, 114.0579), "Tunis": (36.8065, 10.1815), "Chicago": (41.8781, -87.6298),
    "San Francisco": (37.7749, -122.4194), "Bruxelles": (50.8503, 4.3517), "Sao Paulo": (-23.5505, -46.6333),
    "Pékin": (39.9042, 116.4074), "New Delhi": (28.6139, 77.2090), "Durban": (-29.8587, 31.0218),
    # Quelques grandes villes pour construire d'autres exemples
    "Paris": (48.8566, 2.3522), "Lyon": (45.7640, 4.8357), "Marseille": (43.2965, 5.3698),
    "Londres": (51.5072, -0.1276), "Berlin": (52.5200, 13.4050), "Madrid": (40.4168, -3.7038),
    "Rome": (41.9028, 12.4964), "Amsterdam": (52.3676, 4.9041), "Anvers": (51.2194, 4.4025),
    "Rotterdam": (51.9244, 4.4777), "Hambourg": (53.5511, 9.9937), "Istanbul": (41.0082, 28.9784),
    "Moscou": (55.7558, 37.6173), "Casablanca": (33.5731, -7.5898), "Le Caire": (30.0444, 31.2357),
    "Lagos": (6.5244, 3.3792), "Nairobi": (-1.2921, 36.8219), "Johannesburg": (-26.2041, 28.0473),
    "Le Cap": (-33.9249, 18.4241), "Dubaï": (25.2048, 55.2708), "Mumbai": (19.0760, 72.8777),
    "Shanghai": (31.2304, 121.4737), "Hong Kong": (22.3193, 114.1694), "Tokyo": (35.6762, 139.6503),
    "Séoul": (37.5665, 126.9780), "Singapour": (1.3521, 103.8198), "Bangkok": (13.7563, 100.5018),
    "Jakarta": (-6.2088, 106.8456), "Sydney": (-33.8688, 151.2093), "New York": (40.7128, -74.0060),
    "Houston": (29.7604, -95.3698), "Toronto": (43.6532, -79.3832), "Montréal": (45.5017, -73.5673),
    "Buenos Aires": (-34.6037, -58.3816), "Rio de Janeiro": (-22.9068, -43.1729), "Lima": (-12.0464, -77.0428),
    "Bogota": (4.7110, -74.0721), "Santiago": (-33.4489, -70.6693),
}

# Autres écritures acceptées (l'annexe écrit « Shenzehn » et « Bruxelles »).
ALIAS = {"shenzehn": "Shenzhen", "sao paulo": "Sao Paulo", "beijing": "Pékin", "pekin": "Pékin",
         "brussels": "Bruxelles", "london": "Londres", "mexico city": "Mexico", "new delhi": "New Delhi",
         "delhi": "New Delhi", "cairo": "Le Caire", "cape town": "Le Cap", "seoul": "Séoul",
         "singapore": "Singapour", "dubai": "Dubaï", "moscow": "Moscou", "rome": "Rome"}


def normaliser(nom) -> str:
    """Nom comparable : sans accents, en minuscules, sans tirets ni doubles espaces."""
    sans_accents = unicodedata.normalize("NFD", str(nom)).encode("ascii", "ignore").decode()
    return " ".join(sans_accents.lower().replace("-", " ").replace("'", " ").split())


_INDEX = {normaliser(nom): (nom, lat, lon) for nom, (lat, lon) in VILLES.items()}
for _alias, _nom in ALIAS.items():
    _INDEX.setdefault(normaliser(_alias), (_nom, *VILLES[_nom]))


def trouver_ville(nom) -> tuple[str, float, float] | None:
    """(nom canonique, latitude, longitude) si la ville est connue, sinon None."""
    if nom is None:
        return None
    return _INDEX.get(normaliser(nom))


def cle(usine, entrepot) -> tuple[str, str]:
    """Clé d'un coût unitaire : le couple (usine, entrepôt), insensible aux accents et à la casse."""
    return (normaliser(usine), normaliser(entrepot))


# ---------------------------------------------------------------------------
# Jeu de test : annexe du sujet
# ---------------------------------------------------------------------------
TEST_USINES = [("Louisville", 15000), ("Los Angeles", 27000), ("Mexico", 25000), ("Shenzhen", 50000), ("Tunis", 33000)]
TEST_ENTREPOTS = [("Chicago", 25000), ("San Francisco", 20000), ("Bruxelles", 20000), ("Sao Paulo", 15000),
                  ("Pékin", 30000), ("New Delhi", 20000), ("Durban", 20000)]
#                   Chicago  SF   Bruxelles  Sao Paulo  Pékin  New Delhi  Durban
TEST_COUTS = [
    [50, 75, 700, 200, 900, 950, 450],     # Louisville
    [75, 50, 750, 220, 900, 960, 440],     # Los Angeles
    [130, 140, 750, 150, 960, 970, 500],   # Mexico
    [900, 940, 860, 900, 150, 300, 980],   # Shenzhen
    [600, 650, 200, 700, 500, 500, 700],   # Tunis
]
# « Exemple de plan de distribution calculé » donné dans l'annexe (coût indiqué : 38 280 000 €)
TEST_PLAN_ANNEXE = {
    ("Louisville", "Chicago"): 7000, ("Louisville", "Durban"): 8000,
    ("Los Angeles", "Sao Paulo"): 15000, ("Los Angeles", "Durban"): 12000,
    ("Mexico", "Chicago"): 5000, ("Mexico", "San Francisco"): 20000,
    ("Shenzhen", "Pékin"): 30000, ("Shenzhen", "New Delhi"): 20000,
    ("Tunis", "Chicago"): 13000, ("Tunis", "Bruxelles"): 20000,
}
TEST_COUT_ANNEXE = 38_280_000

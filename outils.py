"""Préparation et contrôle des données (sans Streamlit : testables seules)."""
from __future__ import annotations

import math

import pandas as pd

import algo
import donnees as dn
import geo

COLS_U = ["Usine", "Capacité", "Latitude", "Longitude", "Production (€/u)"]
COLS_E = ["Entrepôt", "Demande", "Latitude", "Longitude", "Préparation (€/u)"]
NAN = float("nan")


def fmt(x: float) -> str:
    """12345.6 -> « 12 346 » (espace fine insécable, comme en français)."""
    return f"{round(x):,}".replace(",", " ")


def fmt1(x: float) -> str:
    """1234.56 -> « 1 234,6 »."""
    return f"{x:,.1f}".replace(",", " ").replace(".", ",")


def fini(x) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def df_vide(cols: list[str]) -> pd.DataFrame:
    return pd.DataFrame({cols[0]: pd.Series(dtype="object"), **{c: pd.Series(dtype="float64") for c in cols[1:]}})


def nettoyer(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Types propres, noms sans espaces superflus, lignes entièrement vides retirées."""
    df = df.reset_index(drop=True).copy()
    df[cols[0]] = df[cols[0]].fillna("").astype(str).str.strip()
    for c in cols[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    vide = (df[cols[0]] == "") & df[cols[1:]].isna().all(axis=1)
    return df[~vide].reset_index(drop=True)


def sites_depuis(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    """Tableau -> liste de sites {nom, val (capacité ou demande), lat, lon, extra (production ou préparation)}."""
    return [{"nom": r[cols[0]], "val": r[cols[1]], "lat": r[cols[2]], "lon": r[cols[3]], "extra": r[cols[4]]}
            for _, r in df.iterrows()]


def remplir_villes_connues(df: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, bool]:
    """Un nom de ville connue sans coordonnées reçoit ses coordonnées (et son écriture canonique)."""
    df, change = df.copy(), False
    for idx, r in df.iterrows():
        v = dn.trouver_ville(r[cols[0]]) if r[cols[0]] else None
        if v and pd.isna(r[cols[2]]) and pd.isna(r[cols[3]]):
            df.at[idx, cols[0]], df.at[idx, cols[2]], df.at[idx, cols[3]] = v
            change = True
    return df, change


# ---------------------------------------------------------------------------
# Matrice des coûts unitaires : lignes = usines, colonnes = entrepôts
# ---------------------------------------------------------------------------
def matrice_df(usines: list[str], entrepots: list[str], couts: dict) -> pd.DataFrame:
    donnees = [[couts.get(dn.cle(u, e)) for e in entrepots] for u in usines]
    return pd.DataFrame(donnees, index=usines, columns=entrepots, dtype="float64")


def synchroniser(usines: list[str], entrepots: list[str], edite: pd.DataFrame, couts: dict):
    """Reporte les saisies de la matrice dans le dictionnaire des coûts (cases vidées = coût supprimé)."""
    for r, u in enumerate(usines):
        for c, e in enumerate(entrepots):
            v, k = edite.iat[r, c], dn.cle(u, e)
            if pd.notna(v):
                couts[k] = float(v)
            else:
                couts.pop(k, None)


def estimer(usines: list[dict], entrepots: list[dict], couts: dict, tarif: float, toutes: bool) -> tuple[int, int]:
    """Estime des coûts : distance à vol d'oiseau × tarif (€ par unité et par 1000 km).
    Retourne (coûts estimés, paires sans coordonnées)."""
    nb = sans_coord = 0
    for u in usines:
        for e in entrepots:
            k = dn.cle(u["nom"], e["nom"])
            if not toutes and k in couts:
                continue
            if not all(fini(x) for x in (u["lat"], u["lon"], e["lat"], e["lon"])):
                sans_coord += 1
                continue
            couts[k] = float(round(geo.haversine(u["lat"], u["lon"], e["lat"], e["lon"]) * tarif / 1000))
            nb += 1
    return nb, sans_coord


# ---------------------------------------------------------------------------
# Contrôle des données et résolution
# ---------------------------------------------------------------------------
def _doublons(noms: list[str]) -> list[str]:
    vus, doubles = set(), []
    for x in noms:
        k = dn.normaliser(x)
        if k in vus and x not in doubles:
            doubles.append(x)
        vus.add(k)
    return doubles


def verifier(usines: list[dict], entrepots: list[dict], couts: dict):
    """Contrôle les données. Retourne (erreurs, problème) ; problème = None s'il y a des erreurs.

    problème : {couts (transport + production + préparation), transport, offres, demandes, prod, prep}.
    """
    erreurs = []
    if not usines:
        erreurs.append("Ajoutez au moins une usine.")
    if not entrepots:
        erreurs.append("Ajoutez au moins un entrepôt.")
    for etiquette, sites in (("usine", usines), ("entrepôt", entrepots)):
        noms = [s["nom"] for s in sites]
        if any(not x for x in noms):
            erreurs.append(f"Chaque {etiquette} doit avoir un nom.")
        elif _doublons(noms):
            erreurs.append(f"Les noms des {etiquette}s doivent être uniques (en double : {', '.join(_doublons(noms))}).")
    if erreurs:
        return erreurs, None

    for sites, mot in ((usines, "Capacité"), (entrepots, "Demande")):
        manque = [s["nom"] for s in sites if not fini(s["val"])]
        negatif = [s["nom"] for s in sites if fini(s["val"]) and s["val"] < 0]
        if manque:
            erreurs.append(f"{mot} manquante : {', '.join(manque)}.")
        if negatif:
            erreurs.append(f"{mot} négative : {', '.join(negatif)}.")
    for sites, mot in ((usines, "production"), (entrepots, "préparation")):
        if any(fini(s["extra"]) and s["extra"] < 0 for s in sites):
            erreurs.append(f"Un coût de {mot} est négatif.")
    if erreurs:
        return erreurs, None

    offres, demandes = [float(s["val"]) for s in usines], [float(s["val"]) for s in entrepots]
    if sum(offres) <= 0:
        erreurs.append("Aucune usine n'a de capacité : renseignez les capacités.")
    if sum(demandes) <= 0:
        erreurs.append("Aucun entrepôt n'a de demande : renseignez les demandes.")

    prod = [float(s["extra"]) if fini(s["extra"]) else 0.0 for s in usines]
    prep = [float(s["extra"]) if fini(s["extra"]) else 0.0 for s in entrepots]
    transport = [[couts.get(dn.cle(u["nom"], e["nom"]), NAN) for e in entrepots] for u in usines]
    manquants = [f"{usines[i]['nom']} → {entrepots[j]['nom']}" for i in range(len(usines)) for j in range(len(entrepots))
                 if offres[i] > 0 and demandes[j] > 0 and not fini(transport[i][j])]
    if manquants:
        erreurs.append(f"{len(manquants)} coût(s) unitaire(s) manquant(s), par exemple {', '.join(manquants[:4])}"
                       f"{'…' if len(manquants) > 4 else ''}. Saisissez-les ou cliquez sur « Compléter ».")
    if erreurs:
        return erreurs, None

    transport = [[v if fini(v) else 0.0 for v in ligne] for ligne in transport]
    effectifs = [[transport[i][j] + prod[i] + prep[j] for j in range(len(entrepots))] for i in range(len(usines))]
    return [], {"couts": effectifs, "transport": transport, "offres": offres, "demandes": demandes,
                "prod": prod, "prep": prep}


def liaisons(pb: dict, plan, usines: list[dict], entrepots: list[dict]) -> list[dict]:
    """Liaisons retenues (quantité > 0), dans l'ordre des usines puis des entrepôts."""
    sortie = []
    for i, ligne in enumerate(plan):
        for j, q in enumerate(ligne):
            if q > algo.EPS:
                unitaire = pb["couts"][i][j]
                sortie.append({
                    "i": i, "j": j, "usine": usines[i]["nom"], "entrepot": entrepots[j]["nom"], "qte": q,
                    "transport": pb["transport"][i][j], "extra": pb["prod"][i] + pb["prep"][j],
                    "unitaire": unitaire, "total": q * unitaire})
    return sortie


def cout_plan_reference(pb: dict, usines: list[dict], entrepots: list[dict], plan_ref: dict):
    """Coût d'un plan donné (ex. celui de l'annexe) avec les coûts actuels, s'il est valable pour ces données :
    mêmes usines et entrepôts, et quantités égales aux capacités et aux demandes. Sinon None."""
    iu = {dn.normaliser(u["nom"]): i for i, u in enumerate(usines)}
    ie = {dn.normaliser(e["nom"]): j for j, e in enumerate(entrepots)}
    sortie, recu = [0.0] * len(usines), [0.0] * len(entrepots)
    total = 0.0
    for (u, e), q in plan_ref.items():
        i, j = iu.get(dn.normaliser(u)), ie.get(dn.normaliser(e))
        if i is None or j is None:
            return None
        sortie[i] += q
        recu[j] += q
        total += q * pb["couts"][i][j]
    ok = (all(abs(a - b) < 1e-6 for a, b in zip(sortie, pb["offres"])) and len(sortie) == len(pb["offres"])
          and all(abs(a - b) < 1e-6 for a, b in zip(recu, pb["demandes"])) and len(recu) == len(pb["demandes"]))
    return total if ok else None

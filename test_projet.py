"""Tests automatiques du projet A4.7 (méthode des pénalités).

Lancer :  pytest -q
Le test de comparaison avec un solveur indépendant (scipy.optimize.linprog) est ignoré si scipy n'est pas installé.
"""
import random
from pathlib import Path

import pytest

import algo
import carte
import donnees as dn
import geo
import outils as o

ICI = Path(__file__).parent

OFFRES = [c for _, c in dn.TEST_USINES]
DEMANDES = [d for _, d in dn.TEST_ENTREPOTS]
COUTS = dn.TEST_COUTS


def sites_annexe():
    def site(nom, val):
        _, lat, lon = dn.trouver_ville(nom)
        return {"nom": nom, "val": float(val), "lat": lat, "lon": lon, "extra": 0.0}
    usines = [site(n, v) for n, v in dn.TEST_USINES]
    entrepots = [site(n, v) for n, v in dn.TEST_ENTREPOTS]
    couts = {dn.cle(u, e): float(dn.TEST_COUTS[i][j])
             for i, (u, _) in enumerate(dn.TEST_USINES) for j, (e, _) in enumerate(dn.TEST_ENTREPOTS)}
    return usines, entrepots, couts


def plan_valide(plan, couts, offres, demandes, tol=1e-6):
    """Plan réalisable : positif, jamais au-dessus des capacités, et chaque demande exactement servie
    (ou chaque capacité entièrement expédiée si la demande dépasse l'offre)."""
    m, n = len(offres), len(demandes)
    assert len(plan) == m and all(len(l) == n for l in plan)
    assert all(q >= -tol for l in plan for q in l)
    sortie = [sum(l) for l in plan]
    recu = [sum(plan[i][j] for i in range(m)) for j in range(n)]
    assert all(s <= offres[i] + tol for i, s in enumerate(sortie))
    assert all(r <= demandes[j] + tol for j, r in enumerate(recu))
    assert abs(sum(sortie) - min(sum(offres), sum(demandes))) < tol


# ---------------------------------------------------------------------------
# Algorithme : méthode des pénalités (Vogel)
# ---------------------------------------------------------------------------
def test_annexe_premiere_iteration_calculee_a_la_main():
    r = algo.resoudre(COUTS, OFFRES, DEMANDES)
    it = r.iterations[0]
    assert it.pen_lignes == {0: 25, 1: 25, 2: 10, 3: 150, 4: 300}
    assert it.pen_colonnes == {0: 25, 1: 25, 2: 500, 3: 50, 4: 350, 5: 200, 6: 10}
    assert (it.type_choix, it.indice_choix, it.penalite) == ("colonne", 2, 500)   # Bruxelles
    assert it.cellule == (4, 2) and it.cout == 200 and it.quantite == 20000       # Tunis -> Bruxelles
    assert (it.reste_ligne, it.reste_colonne) == (13000, 0)


def test_annexe_cout_des_penalites_et_optimum():
    r = algo.resoudre(COUTS, OFFRES, DEMANDES)
    assert r.cout_vogel == 35_580_000 and r.cout == 35_580_000
    assert r.cout_optimal == 31_980_000
    assert r.pivots == 4 and not r.est_optimal and not r.ameliore
    plan_valide(r.plan, COUTS, OFFRES, DEMANDES)
    assert algo.cout_total(COUTS, r.plan) == r.cout


def test_annexe_avec_modi():
    r = algo.resoudre(COUTS, OFFRES, DEMANDES, optimiser=True)
    assert r.ameliore and r.cout == 31_980_000 and r.cout_vogel == 35_580_000
    plan_valide(r.plan, COUTS, OFFRES, DEMANDES)
    assert algo.cout_total(COUTS, r.plan) == 31_980_000


def test_le_plan_de_l_annexe_est_realisable_mais_pas_minimal():
    usines, entrepots, couts = sites_annexe()
    erreurs, pb = o.verifier(usines, entrepots, couts)
    assert not erreurs
    cout_ref = o.cout_plan_reference(pb, usines, entrepots, dn.TEST_PLAN_ANNEXE)
    assert cout_ref == dn.TEST_COUT_ANNEXE == 38_280_000
    assert algo.resoudre(pb["couts"], pb["offres"], pb["demandes"]).cout_optimal < cout_ref


def test_exemple_classique_de_cours():
    # Exemple classique : 3 usines, 4 entrepôts, offre = demande = 34. Vogel donne 779, l'optimum est 743.
    couts = [[19, 30, 50, 10], [70, 30, 40, 60], [40, 8, 70, 20]]
    r = algo.resoudre(couts, [7, 9, 18], [5, 8, 7, 14])
    plan_valide(r.plan, couts, [7, 9, 18], [5, 8, 7, 14])
    assert r.cout_vogel == 779 and r.cout_optimal == 743 and not r.est_optimal
    assert algo.resoudre(couts, [7, 9, 18], [5, 8, 7, 14], optimiser=True).cout == 743


def test_offre_superieure_a_la_demande():
    r = algo.resoudre([[1, 4], [3, 2]], [60, 50], [40, 30])
    plan_valide(r.plan, [[1, 4], [3, 2]], [60, 50], [40, 30])
    assert sum(r.stock_non_expedie) == pytest.approx(40) and sum(r.demande_non_servie) == 0
    assert r.cout == algo.cout_total([[1, 4], [3, 2]], r.plan)


def test_demande_superieure_a_l_offre():
    r = algo.resoudre([[1, 4], [3, 2]], [20, 30], [40, 30])
    plan_valide(r.plan, [[1, 4], [3, 2]], [20, 30], [40, 30])
    assert sum(r.demande_non_servie) == pytest.approx(20) and sum(r.stock_non_expedie) == 0


def test_usine_sans_capacite_et_entrepot_sans_demande():
    couts = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    r = algo.resoudre(couts, [10, 0, 10], [0, 10, 10])
    plan_valide(r.plan, couts, [10, 0, 10], [0, 10, 10])
    assert sum(r.plan[1]) == 0 and sum(r.plan[i][0] for i in range(3)) == 0


def test_une_seule_usine_un_seul_entrepot():
    r = algo.resoudre([[7]], [5], [5])
    assert r.plan == [[5]] and r.cout == 35 and r.est_optimal


def test_cas_degenere_plusieurs_egalites():
    couts = [[4, 4, 4], [4, 4, 4], [4, 4, 4]]
    r = algo.resoudre(couts, [10, 10, 10], [10, 10, 10], optimiser=True)
    plan_valide(r.plan, couts, [10, 10, 10], [10, 10, 10])
    assert r.cout == 120


def aleatoire(graine):
    rnd = random.Random(graine)
    m, n = rnd.randint(1, 6), rnd.randint(1, 7)
    offres = [rnd.choice([0, rnd.randint(1, 60)]) for _ in range(m)]
    demandes = [rnd.choice([0, rnd.randint(1, 60)]) for _ in range(n)]
    if sum(offres) == 0:
        offres[0] = 10
    if sum(demandes) == 0:
        demandes[0] = 10
    couts = [[rnd.randint(1, 40) for _ in range(n)] for _ in range(m)]
    return couts, offres, demandes


@pytest.mark.parametrize("graine", range(150))
def test_instances_aleatoires_plan_realisable(graine):
    couts, offres, demandes = aleatoire(graine)
    r = algo.resoudre(couts, offres, demandes)
    plan_valide(r.plan, couts, offres, demandes)
    assert r.cout_optimal <= r.cout_vogel + 1e-6
    r2 = algo.resoudre(couts, offres, demandes, optimiser=True)
    plan_valide(r2.plan, couts, offres, demandes)
    assert r2.cout == pytest.approx(r2.cout_optimal)


@pytest.mark.parametrize("graine", range(150))
def test_modi_egal_au_solveur_lineaire(graine):
    linprog = pytest.importorskip("scipy.optimize").linprog
    couts, offres, demandes = aleatoire(graine)
    m, n = len(offres), len(demandes)
    # Si l'offre et la demande diffèrent, on n'expédie que min(offre, demande) : contraintes en inégalité.
    total = min(sum(offres), sum(demandes))
    c = [couts[i][j] for i in range(m) for j in range(n)]
    a_ub, b_ub, a_eq, b_eq = [], [], [], []
    for i in range(m):
        a_ub.append([1 if k // n == i else 0 for k in range(m * n)]); b_ub.append(offres[i])
    for j in range(n):
        a_ub.append([1 if k % n == j else 0 for k in range(m * n)]); b_ub.append(demandes[j])
    a_eq.append([1] * (m * n)); b_eq.append(total)
    ref = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    assert ref.success
    assert algo.resoudre(couts, offres, demandes).cout_optimal == pytest.approx(ref.fun, abs=1e-4)


# ---------------------------------------------------------------------------
# Données, vérifications et liaisons
# ---------------------------------------------------------------------------
def test_villes_connues_et_alias():
    assert dn.trouver_ville("shenzehn")[0] == "Shenzhen"
    assert dn.trouver_ville("  BEIJING ")[0] == "Pékin"
    assert dn.trouver_ville("Sao Paulo") is not None
    assert dn.trouver_ville("Ville inconnue xyz") is None
    assert dn.cle("Tunis", "Chicago") == dn.cle(" tunis", "CHICAGO")


def test_verifier_donnees_valides():
    usines, entrepots, couts = sites_annexe()
    erreurs, pb = o.verifier(usines, entrepots, couts)
    assert erreurs == [] and pb["couts"] == [[float(x) for x in ligne] for ligne in COUTS]


def test_verifier_detecte_les_problemes():
    usines, entrepots, couts = sites_annexe()
    assert o.verifier([], entrepots, couts)[0]
    assert o.verifier(usines, [], couts)[0]
    # coût manquant
    manque = dict(couts)
    del manque[dn.cle("Tunis", "Chicago")]
    err, pb = o.verifier(usines, entrepots, manque)
    assert pb is None and "manquant" in err[0]
    # noms en double
    err, _ = o.verifier(usines + [dict(usines[0])], entrepots, couts)
    assert "uniques" in err[0] and "Louisville" in err[0]
    # capacité négative, demande absente
    u2 = [dict(u) for u in usines]
    u2[0]["val"] = -5.0
    assert "négative" in o.verifier(u2, entrepots, couts)[0][0]
    e2 = [dict(e) for e in entrepots]
    e2[0]["val"] = float("nan")
    assert "manquante" in o.verifier(usines, e2, couts)[0][0]


def test_couts_de_production_et_de_preparation_s_ajoutent():
    usines, entrepots, couts = sites_annexe()
    usines[0]["extra"], entrepots[0]["extra"] = 10.0, 5.0
    _, pb = o.verifier(usines, entrepots, couts)
    assert pb["couts"][0][0] == 50 + 10 + 5 and pb["transport"][0][0] == 50
    assert pb["couts"][1][0] == 75 + 0 + 5 and pb["couts"][0][1] == 75 + 10 + 0


def test_liaisons_somme_des_couts():
    usines, entrepots, couts = sites_annexe()
    usines[0]["extra"] = 3.0
    _, pb = o.verifier(usines, entrepots, couts)
    r = algo.resoudre(pb["couts"], pb["offres"], pb["demandes"], optimiser=True)
    liens = o.liaisons(pb, r.plan, usines, entrepots)
    assert sum(l["total"] for l in liens) == pytest.approx(r.cout)
    assert sum(l["qte"] for l in liens) == pytest.approx(sum(pb["demandes"]))
    assert all(l["qte"] > 0 and l["unitaire"] == pytest.approx(l["transport"] + l["extra"]) for l in liens)


def test_plan_de_reference_refuse_si_les_donnees_changent():
    usines, entrepots, couts = sites_annexe()
    usines[0]["val"] += 1000
    _, pb = o.verifier(usines, entrepots, couts)
    assert o.cout_plan_reference(pb, usines, entrepots, dn.TEST_PLAN_ANNEXE) is None


def test_estimer_complete_les_couts_manquants():
    usines, entrepots, couts = sites_annexe()
    couts = dict(couts)
    del couts[dn.cle("Tunis", "Bruxelles")]
    nb, sans = o.estimer(usines, entrepots, couts, tarif=100.0, toutes=False)
    assert (nb, sans) == (1, 0)
    d = geo.haversine(36.8065, 10.1815, 50.8503, 4.3517)
    assert couts[dn.cle("Tunis", "Bruxelles")] == pytest.approx(d * 100 / 1000, rel=0.02)
    assert couts[dn.cle("Louisville", "Chicago")] == 50       # un coût saisi n'est pas écrasé


def test_remplir_villes_connues():
    df = o.df_vide(o.COLS_U)
    df.loc[0] = ["shenzehn", 100.0, float("nan"), float("nan"), 0.0]
    df, change = o.remplir_villes_connues(df, o.COLS_U)
    assert change and df.iloc[0]["Usine"] == "Shenzhen" and df.iloc[0]["Latitude"] == pytest.approx(22.5431, abs=1e-3)


# ---------------------------------------------------------------------------
# Géographie
# ---------------------------------------------------------------------------
def test_haversine():
    assert geo.haversine(48.8566, 2.3522, 45.7640, 4.8357) == pytest.approx(392, abs=5)   # Paris - Lyon
    assert geo.haversine(10, 10, 10, 10) == 0


def test_arc_extremites_et_continuite():
    pts = geo.arc(22.5431, 114.0579, 34.0522, -118.2437)       # Shenzhen -> Los Angeles (traverse le Pacifique)
    assert pts[0] == pytest.approx((22.5431, 114.0579)) and pts[-1][0] == pytest.approx(34.0522)
    assert all(abs(b[1] - a[1]) < 40 for a, b in zip(pts, pts[1:]))      # pas de saut de longitude


# ---------------------------------------------------------------------------
# Carte
# ---------------------------------------------------------------------------
def carte_annexe(optimiser=True):
    usines, entrepots, couts = sites_annexe()
    _, pb = o.verifier(usines, entrepots, couts)
    r = algo.resoudre(pb["couts"], pb["offres"], pb["demandes"], optimiser=optimiser)
    liens = o.liaisons(pb, r.plan, usines, entrepots)
    return carte.construire_carte(usines, entrepots, liens), liens


def test_carte_marqueurs_bleus_et_rouges_et_infobulles():
    m, liens = carte_annexe(optimiser=False)
    html = m.get_root().render()
    assert html.count(carte.BLEU) >= len(dn.TEST_USINES)
    assert html.count(carte.ROUGE) >= len(dn.TEST_ENTREPOTS)
    assert "Louisville → Chicago" in html and "Coût unitaire" in html and "Coût total de la liaison" in html
    assert "12 000" in html and "600 000 €" in html
    assert html.count("bindTooltip") >= len(liens)


def test_epaisseur_proportionnelle_a_la_quantite():
    e = [carte.epaisseur(q, 30000) for q in (3000, 15000, 30000)]
    assert e[0] < e[1] < e[2]
    assert e[2] == pytest.approx(carte.EPAISSEUR_MAX) and e[0] >= carte.EPAISSEUR_MIN


def test_carte_sans_liaison_ni_coordonnees():
    usines = [{"nom": "A", "val": 1.0, "lat": float("nan"), "lon": float("nan"), "extra": 0.0}]
    assert carte.construire_carte(usines, [], []) is not None


# ---------------------------------------------------------------------------
# Interface Streamlit (AppTest)
# ---------------------------------------------------------------------------
@pytest.fixture
def app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(ICI / "app.py"), default_timeout=60).run()


def valeurs(at):
    return {m.label: m.value for m in at.metric}


def test_app_demarre_avec_les_donnees_de_test(app):
    assert not app.exception and not app.error
    v = valeurs(app)
    assert v["Coût total"] == "35 580 000 €" and v["Liaisons retenues"] == "10"
    assert any("31 980 000" in i.value for i in app.info)


def test_app_case_modi(app):
    app.checkbox(key="modi").check().run()
    assert not app.exception
    v = valeurs(app)
    assert v["Coût total minimal"] == "31 980 000 €" and v["Optimalité"] == "Optimal ✓"


def test_app_tout_vider_puis_recharger(app):
    next(b for b in app.button if b.label == "Tout vider").click().run()
    assert not app.exception
    assert any("Ajoutez au moins une usine" in e.value for e in app.error)
    next(b for b in app.button if b.label == "Charger les données de test").click().run()
    assert valeurs(app)["Coût total"] == "35 580 000 €"


def test_app_tarif_et_estimation(app):
    next(b for b in app.button if b.label == "Tout estimer").click().run()
    assert not app.exception
    assert valeurs(app)["Coût total"] != "35 580 000 €"      # les coûts sont maintenant des estimations
    assert any("estimé" in s.value for s in app.success)

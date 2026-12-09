"""Problème de transport : plan de distribution usines -> entrepôts au coût minimal.

Méthode des pénalités (approximation de Vogel), appliquée cellule par cellule :
  1. pour chaque ligne (usine) et chaque colonne (entrepôt) encore active, la pénalité est l'écart entre
     les deux coûts unitaires les plus faibles de cette ligne ou colonne ;
  2. on retient la ligne ou la colonne de plus forte pénalité (c'est celle où choisir la mauvaise cellule
     coûterait le plus cher) ;
  3. dans cette ligne ou colonne, on remplit la cellule de coût unitaire minimal avec le maximum possible
     (min(capacité restante, demande restante)), puis on retire l'usine ou l'entrepôt épuisé ;
  4. on recommence jusqu'à ce que toute la demande soit servie.

Un contrôle d'optimalité (méthode MODI / des potentiels) indique ensuite si le plan peut encore être
amélioré, et le fait au besoin. Aucune dépendance : Python pur.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

EPS = 1e-9


@dataclass
class Iteration:
    """Une étape de la méthode des pénalités (pour l'affichage détaillé)."""
    numero: int
    pen_lignes: dict[int, float | None]     # pénalité de chaque usine active (None : une seule cellule libre)
    pen_colonnes: dict[int, float | None]
    type_choix: str                         # « ligne » ou « colonne »
    indice_choix: int
    penalite: float
    cellule: tuple[int, int]
    cout: float
    quantite: float
    reste_ligne: float
    reste_colonne: float


@dataclass
class Resultat:
    plan: list[list[float]]                 # plan retenu (sans usine ni entrepôt fictifs)
    cout: float                             # coût total du plan retenu
    plan_vogel: list[list[float]]
    cout_vogel: float
    cout_optimal: float                     # coût du plan après contrôle MODI
    est_optimal: bool                       # le plan de Vogel est-il déjà optimal ?
    pivots: int                             # nombre d'améliorations MODI nécessaires
    iterations: list[Iteration] = field(default_factory=list)
    stock_non_expedie: list[float] = field(default_factory=list)   # par usine (offre > demande)
    demande_non_servie: list[float] = field(default_factory=list)  # par entrepôt (demande > offre)
    ameliore: bool = False                  # le plan retenu est-il celui de MODI ?


def cout_total(couts, plan) -> float:
    return sum(c * q for lc, lq in zip(couts, plan) for c, q in zip(lc, lq) if q > EPS)


def equilibrer(couts, offres, demandes):
    """Ajoute, si offre et demande diffèrent, un entrepôt fictif (stock invendu) ou une usine fictive
    (demande non servie), de coût nul. Retourne (couts, offres, demandes, a_colonne_fictive, a_ligne_fictive)."""
    couts = [list(l) for l in couts]
    offres, demandes = list(offres), list(demandes)
    ecart = sum(offres) - sum(demandes)
    if ecart > EPS:
        for l in couts:
            l.append(0.0)
        demandes.append(ecart)
        return couts, offres, demandes, True, False
    if ecart < -EPS:
        couts.append([0.0] * len(demandes))
        offres.append(-ecart)
        return couts, offres, demandes, False, True
    return couts, offres, demandes, False, False


def _penalite(valeurs):
    """Écart entre les deux plus petits coûts ; None s'il ne reste qu'une seule cellule."""
    v = sorted(valeurs)
    return v[1] - v[0] if len(v) > 1 else None


def vogel(couts, offres, demandes):
    """Méthode des pénalités sur un problème équilibré. Retourne (plan, itérations)."""
    m, n = len(offres), len(demandes)
    reste_o, reste_d = list(offres), list(demandes)
    plan = [[0.0] * n for _ in range(m)]
    lignes, colonnes = set(range(m)), set(range(n))
    trace: list[Iteration] = []

    while lignes and colonnes:
        pl = {i: _penalite([couts[i][j] for j in colonnes]) for i in sorted(lignes)}
        pc = {j: _penalite([couts[i][j] for i in lignes]) for j in sorted(colonnes)}

        def poids(p):                      # une ligne/colonne à cellule unique passe en premier : plus de choix
            return float("inf") if p is None else p

        candidats = [("ligne", i, poids(p)) for i, p in pl.items()] + [("colonne", j, poids(p)) for j, p in pc.items()]
        pmax = max(c[2] for c in candidats)
        egaux = [c for c in candidats if c[2] >= pmax - EPS]

        def meilleur_cout(c):              # départage : la ligne/colonne qui contient la cellule la moins chère
            type_, k, _ = c
            return min(couts[k][j] for j in colonnes) if type_ == "ligne" else min(couts[i][k] for i in lignes)

        type_, k, _ = min(egaux, key=lambda c: (meilleur_cout(c), c[0] != "ligne", c[1]))

        if type_ == "ligne":               # cellule la moins chère de la ligne (à égalité : la plus grande quantité)
            i, j = k, min(colonnes, key=lambda j: (couts[k][j], -min(reste_o[k], reste_d[j]), j))
            pen = pl[k]
        else:
            i, j = min(lignes, key=lambda i: (couts[i][k], -min(reste_o[i], reste_d[k]), i)), k
            pen = pc[k]

        q = min(reste_o[i], reste_d[j])
        plan[i][j] += q
        reste_o[i] -= q
        reste_d[j] -= q
        trace.append(Iteration(len(trace) + 1, pl, pc, type_, k, 0.0 if pen is None else pen, (i, j),
                               couts[i][j], q, reste_o[i], reste_d[j]))
        if reste_o[i] <= EPS:
            lignes.discard(i)
        if reste_d[j] <= EPS:
            colonnes.discard(j)
        if not lignes or not colonnes:
            break
    return plan, trace


# ---------------------------------------------------------------------------
# Contrôle et amélioration : méthode MODI (potentiels u_i + v_j)
# ---------------------------------------------------------------------------
class _Union:
    def __init__(self, n):
        self.p = list(range(n))

    def trouver(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def unir(self, a, b):
        a, b = self.trouver(a), self.trouver(b)
        if a == b:
            return False
        self.p[a] = b
        return True


def _base(couts, plan):
    """Cellules de base : les cellules servies, complétées par des cellules à zéro (dégénérescence)
    pour obtenir m + n - 1 cellules sans cycle."""
    m, n = len(plan), len(plan[0])
    u = _Union(m + n)
    base = set()
    for i in range(m):
        for j in range(n):
            if plan[i][j] > EPS and u.unir(i, m + j):
                base.add((i, j))
    for i, j in sorted(((i, j) for i in range(m) for j in range(n)), key=lambda c: (couts[c[0]][c[1]], c)):
        if len(base) >= m + n - 1:
            break
        if (i, j) not in base and u.unir(i, m + j):
            base.add((i, j))
    return base


def _potentiels(couts, base, m, n):
    adj = {k: [] for k in range(m + n)}
    for i, j in base:
        adj[i].append(m + j)
        adj[m + j].append(i)
    pot = {0: 0.0}
    file = deque([0])
    while file:
        x = file.popleft()
        for y in adj[x]:
            if y in pot:
                continue
            i, j = (x, y - m) if x < m else (y, x - m)
            pot[y] = couts[i][j] - pot[x] if x < m else couts[i][j] - pot[x]
            file.append(y)
    return [pot.get(i, 0.0) for i in range(m)], [pot.get(m + j, 0.0) for j in range(n)]


def _chemin(base, m, n, i0, j0):
    """Chaîne de cellules de base reliant la ligne i0 à la colonne j0 (liste ordonnée de cellules)."""
    adj = {k: [] for k in range(m + n)}
    for i, j in base:
        adj[i].append(m + j)
        adj[m + j].append(i)
    prec = {i0: None}
    file = deque([i0])
    while file:
        x = file.popleft()
        if x == m + j0:
            break
        for y in adj[x]:
            if y not in prec:
                prec[y] = x
                file.append(y)
    chemin, x = [], m + j0
    while prec[x] is not None:
        y = prec[x]
        chemin.append((y, x - m) if y < m else (x, y - m))
        x = y
    return chemin[::-1]


def ameliorer(couts, plan, max_pivots=10_000):
    """Méthode MODI : améliore le plan jusqu'à l'optimum. Retourne (plan, nombre d'améliorations)."""
    m, n = len(plan), len(plan[0])
    plan = [list(l) for l in plan]
    base = _base(couts, plan)
    pivots = 0
    while pivots < max_pivots:
        u, v = _potentiels(couts, base, m, n)
        entrant, pire = None, -1e-9
        for i in range(m):
            for j in range(n):
                if (i, j) not in base:
                    delta = couts[i][j] - u[i] - v[j]
                    if delta < pire - 1e-12:
                        entrant, pire = (i, j), delta
        if entrant is None:
            break
        i0, j0 = entrant
        chemin = _chemin(base, m, n, i0, j0)         # cellules de base : signes -, +, -, … en partant de la ligne i0
        moins = chemin[0::2]
        theta = min(plan[i][j] for i, j in moins)
        sortant = min((c for c in moins if plan[c[0]][c[1]] <= theta + EPS), key=lambda c: (couts[c[0]][c[1]], c))
        plan[i0][j0] += theta
        for k, (i, j) in enumerate(chemin):
            plan[i][j] += theta if k % 2 else -theta
        plan[sortant[0]][sortant[1]] = 0.0
        base.discard(sortant)
        base.add(entrant)
        pivots += 1
    return plan, pivots


def resoudre(couts, offres, demandes, optimiser=False) -> Resultat:
    """Plan de distribution par la méthode des pénalités, avec contrôle d'optimalité MODI.

    couts[i][j] : coût unitaire de l'usine i vers l'entrepôt j ; offres[i] : capacités ; demandes[j] : demandes.
    optimiser=True : le plan retenu est celui amélioré jusqu'à l'optimum (sinon, celui de Vogel).
    Les usines sans capacité et les entrepôts sans demande sont ignorés. Si l'offre et la demande diffèrent,
    une usine ou un entrepôt fictif de coût nul est ajouté : son indice est alors m (usine) ou n (entrepôt)
    dans les itérations, et les quantités correspondantes sont rendues dans stock_non_expedie / demande_non_servie.
    """
    m, n = len(offres), len(demandes)
    actives = [i for i in range(m) if offres[i] > EPS]
    utiles = [j for j in range(n) if demandes[j] > EPS]
    if not actives or not utiles:
        raise ValueError("Il faut au moins une usine avec une capacité et un entrepôt avec une demande.")
    sous = [[couts[i][j] for j in utiles] for i in actives]
    c, o, d, col_fictive, lig_fictive = equilibrer(sous, [offres[i] for i in actives], [demandes[j] for j in utiles])
    plan_v, trace = vogel(c, o, d)
    plan_o, pivots = ameliorer(c, plan_v)
    cout_v, cout_o = cout_total(c, plan_v), cout_total(c, plan_o)

    def ligne(k):                          # indice d'origine d'une ligne de l'instance réduite (fictive : m)
        return actives[k] if k < len(actives) else m

    def colonne(k):                        # idem pour une colonne (fictive : n)
        return utiles[k] if k < len(utiles) else n

    def developper(plan):                  # plan réduit -> plan m × n, stock non expédié, demande non servie
        complet = [[0.0] * n for _ in range(m)]
        stock, manque = [0.0] * m, [0.0] * n
        for a, lg in enumerate(plan):
            for b, q in enumerate(lg):
                if q > EPS:
                    i, j = ligne(a), colonne(b)
                    if j == n:
                        stock[i] += q
                    elif i == m:
                        manque[j] += q
                    else:
                        complet[i][j] = q
        return complet, stock, manque

    for it in trace:                       # indices de la trace -> indices d'origine
        it.pen_lignes = {ligne(k): v for k, v in it.pen_lignes.items()}
        it.pen_colonnes = {colonne(k): v for k, v in it.pen_colonnes.items()}
        it.indice_choix = ligne(it.indice_choix) if it.type_choix == "ligne" else colonne(it.indice_choix)
        it.cellule = (ligne(it.cellule[0]), colonne(it.cellule[1]))

    retenu, stock, manque = developper(plan_o if optimiser else plan_v)
    return Resultat(
        plan=retenu, cout=cout_o if optimiser else cout_v,
        plan_vogel=developper(plan_v)[0], cout_vogel=cout_v, cout_optimal=cout_o,
        est_optimal=cout_v <= cout_o + 1e-6, pivots=pivots, iterations=trace,
        stock_non_expedie=stock, demande_non_servie=manque, ameliore=optimiser)

"""A4.7 – Projet RO / Supply Chain
Outil d'aide à la décision pour l'optimisation des flux logistiques (usines -> entrepôts)
par la méthode des pénalités.

Lancer :  streamlit run app.py
"""
from __future__ import annotations

import hashlib
import html
import inspect
import time

import pandas as pd
import streamlit as st

import algo
import carte
import donnees as dn
import geo
from outils import (COLS_E, COLS_U, NAN, df_vide, estimer, fini, fmt, fmt1, liaisons, matrice_df, nettoyer,
                    cout_plan_reference, remplir_villes_connues, sites_depuis, synchroniser, verifier)

try:
    from streamlit_folium import st_folium
except ImportError:  # repli si streamlit-folium n'est pas installé
    st_folium = None

st.set_page_config(page_title="A4.7 · Flux logistiques", page_icon="🏭", layout="wide")

ss = st.session_state
esc = html.escape
# Pleine largeur : « width="stretch" » dans les versions récentes de Streamlit, « use_container_width » dans les anciennes
PLEIN = {"width": "stretch"} if "width" in inspect.signature(st.data_editor).parameters else {"use_container_width": True}


# ---------------------------------------------------------------------------
# État de l'application (session)
# ---------------------------------------------------------------------------
def nouvelle_version():
    """Change la clé des tableaux éditables : ils repartent de leurs données de base."""
    for k in ("ver_u", "ver_e"):
        ss[k] = ss.get(k, 0) + 1
    ss.ver = ss.get("ver", 0) + 1


def charger_test():
    """Charge le jeu de test de l'annexe (callback de bouton : s'exécute avant l'affichage)."""
    def lignes(couples, cols):
        sortie = []
        for nom, val in couples:
            _, lat, lon = dn.trouver_ville(nom)
            sortie.append({cols[0]: nom, cols[1]: float(val), cols[2]: lat, cols[3]: lon, cols[4]: 0.0})
        return pd.DataFrame(sortie, columns=cols)

    ss.usines_base = lignes(dn.TEST_USINES, COLS_U)
    ss.entrepots_base = lignes(dn.TEST_ENTREPOTS, COLS_E)
    ss.couts = {dn.cle(u, e): float(dn.TEST_COUTS[i][j])
                for i, (u, _) in enumerate(dn.TEST_USINES) for j, (e, _) in enumerate(dn.TEST_ENTREPOTS)}
    ss.plan_ref = dict(dn.TEST_PLAN_ANNEXE)
    nouvelle_version()
    ss.message = ("success", "Données de test de l'annexe chargées.")


def tout_vider():
    ss.usines_base, ss.entrepots_base = df_vide(COLS_U), df_vide(COLS_E)
    ss.couts, ss.plan_ref = {}, None
    nouvelle_version()
    ss.message = ("info", "Usines, entrepôts et coûts supprimés.")


if "ver" not in ss:
    charger_test()
    ss.pop("message", None)


# ---------------------------------------------------------------------------
# En-tête et messages
# ---------------------------------------------------------------------------
st.markdown(
    '<style>'
    '.entete{display:flex;flex-wrap:wrap;align-items:center;gap:14px 20px;background:#0b3b8c;color:#fff;'
    'border-radius:14px;padding:16px 22px;margin-bottom:6px;'
    'box-shadow:inset 0 0 0 3px #0b3b8c,inset 0 0 0 5px rgba(255,255,255,.9)}'
    '.entete .route{font:700 22px/1 "Arial Narrow",Arial,sans-serif;letter-spacing:.03em;background:#fff;'
    'color:#0b2a63;padding:7px 10px;border-radius:6px}'
    '.entete .titre{font:700 clamp(24px,3.6vw,36px)/1.05 "Arial Narrow",Arial,sans-serif;'
    'text-transform:uppercase;letter-spacing:.02em}'
    '.entete .sous{font-size:14px;opacity:.9;margin-top:4px}'
    '[data-testid="stMetricValue"]{font-size:1.8rem}'
    '.tab{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}'
    '.tab th{text-align:left;font-size:12px;letter-spacing:.04em;opacity:.8;padding:0 8px 6px;vertical-align:bottom}'
    '.tab td{padding:8px;border-top:1px solid rgba(128,128,128,.35);vertical-align:middle}'
    '.tab .num{text-align:right;white-space:nowrap}'
    '.tab .sous{font-weight:400;opacity:.7;font-size:11px}'
    '.tab .tot td,.tab .tot th{border-top:2px solid rgba(128,128,128,.6);font-weight:700}'
    '.tab .pastille{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px;vertical-align:middle}'
    '.tab .qte{display:inline-block;min-width:64px;text-align:center;border-radius:6px;padding:3px 8px;font-weight:700}'
    '.tab .fictif{opacity:.6;font-style:italic}'
    '</style>'
    '<div class="entete"><span class="route">A4.7</span><div><div class="titre">Flux logistiques</div>'
    '<div class="sous">Outil d\'aide à la décision · plan de distribution usines → entrepôts · méthode des pénalités</div>'
    '</div></div>',
    unsafe_allow_html=True)

message = ss.pop("message", None)
if message:
    {"success": st.success, "info": st.info, "warning": st.warning, "error": st.error}[message[0]](message[1])

a1, a2, _ = st.columns([1.3, 0.8, 3])
a1.button("Charger les données de test", on_click=charger_test, type="primary",
          help="Annexe du sujet : 5 usines, 7 entrepôts, coûts unitaires de transport.")
a2.button("Tout vider", on_click=tout_vider, help="Supprime les usines, les entrepôts et les coûts.")


# ---------------------------------------------------------------------------
# 1 · Usines et entrepôts
# ---------------------------------------------------------------------------
def configuration(cols, aide_extra):
    """Colonnes du tableau : étiquettes courtes et largeurs en pixels pour que rien ne soit tronqué."""
    extra = "Prod. €/u" if cols is COLS_U else "Prép. €/u"
    return {
        cols[0]: st.column_config.TextColumn(cols[0], required=True, width=125),
        cols[1]: st.column_config.NumberColumn(cols[1], min_value=0, width=95, help="Quantité (unités)."),
        cols[2]: st.column_config.NumberColumn("Lat.", format="%.4f", width=80, min_value=-90.0, max_value=90.0,
                                               help="Latitude en degrés décimaux."),
        cols[3]: st.column_config.NumberColumn("Long.", format="%.4f", width=85, min_value=-180.0, max_value=180.0,
                                               help="Longitude en degrés décimaux."),
        cols[4]: st.column_config.NumberColumn(extra, min_value=0, width=90, help=aide_extra),
    }


def bloc_sites(qui: str, titre: str, cols: list[str], singulier: str, aide: str, aide_extra: str) -> pd.DataFrame:
    """Tableau éditable + formulaire d'ajout pour les usines (qui = 'u') ou les entrepôts (qui = 'e')."""
    base, ver = f"{'usines' if qui == 'u' else 'entrepots'}_base", f"ver_{qui}"
    st.subheader(titre)
    st.caption(aide)
    edites = st.data_editor(ss[base], key=f"{qui}_{ss[ver]}", num_rows="dynamic", hide_index=True,
                            column_config=configuration(cols, aide_extra), **PLEIN)
    courant, rempli = remplir_villes_connues(nettoyer(edites, cols), cols)
    if rempli:                                   # coordonnées des villes connues remplies automatiquement
        ss[base] = courant
        ss[ver] += 1
        st.rerun()

    with st.form(f"ajout_{qui}", clear_on_submit=True):
        f1, f2, f3 = st.columns([2.2, 1.6, 1.2], vertical_alignment="bottom")
        nom_ajout = f1.text_input(f"Ajouter {singulier}", placeholder="ex. Rotterdam")
        val_ajout = f2.number_input(cols[1], min_value=0, step=1000, value=10000)
        ajoute = f3.form_submit_button("Ajouter")
    if ajoute:
        nom = nom_ajout.strip()
        existants = {dn.normaliser(x) for x in courant[cols[0]]}
        if not nom:
            ss.message = ("warning", "Saisissez d'abord un nom de ville.")
        elif dn.normaliser(nom) in existants:
            ss.message = ("error", f"« {nom} » existe déjà : les noms doivent être uniques.")
        else:
            connue = dn.trouver_ville(nom)
            if connue:
                nom, lat, lon = connue
                ss.message = ("success", f"« {nom} » ajouté.")
            else:
                try:
                    with st.spinner("Recherche des coordonnées (Nominatim)…"):
                        lat, lon, _ = geo.geocoder(nom)
                    ss.message = ("success", f"« {nom} » ajouté (coordonnées trouvées via Nominatim).")
                except geo.ErreurAPI as e:
                    lat = lon = NAN
                    ss.message = ("warning", f"« {nom} » ajouté sans coordonnées : {e} "
                                             "Renseignez sa latitude et sa longitude dans le tableau.")
            ligne = pd.DataFrame([{cols[0]: nom, cols[1]: float(val_ajout), cols[2]: lat, cols[3]: lon, cols[4]: 0.0}],
                                 columns=cols)
            ss[base] = ligne if courant.empty else pd.concat([courant, ligne], ignore_index=True)
            ss[ver] += 1
        st.rerun()

    manquantes = courant[courant[cols[2]].isna() | courant[cols[3]].isna()]
    if len(manquantes):
        st.warning("Coordonnées manquantes : " + ", ".join(manquantes[cols[0]].replace("", "(sans nom)")) + ".")
        if st.button("Chercher les coordonnées manquantes (API Nominatim)", key=f"geo_{qui}"):
            trouvees, echecs, reseau_ko = 0, [], None
            with st.spinner("Recherche des coordonnées…"):
                for idx, r in manquantes.iterrows():
                    try:
                        lat, lon, _ = geo.geocoder(r[cols[0]])
                        courant.at[idx, cols[2]], courant.at[idx, cols[3]] = lat, lon
                        trouvees += 1
                        time.sleep(1.1)  # Nominatim : au plus une requête par seconde
                    except geo.ErreurReseau as e:
                        reseau_ko = e
                        break
                    except geo.ErreurAPI:
                        echecs.append(r[cols[0]])
            ss[base] = courant
            ss[ver] += 1
            if reseau_ko:
                ss.message = ("error", f"{reseau_ko} Saisissez les coordonnées à la main.")
            elif echecs:
                ss.message = ("warning", f"{trouvees} ville(s) géolocalisée(s). Introuvables : {', '.join(echecs)}.")
            else:
                ss.message = ("success", f"{trouvees} ville(s) géolocalisée(s).")
            st.rerun()
    return courant


st.subheader("1 · Usines et entrepôts")
col_u, col_e = st.columns(2, gap="large")
with col_u:
    usines_df = bloc_sites(
        "u", "Usines (offre)", COLS_U, "une usine",
        "Capacité de production et localisation. Le nom d'une ville connue remplit ses coordonnées ; "
        "le « + » du tableau ajoute une ligne.",
        "Coût de production par unité (optionnel).")
with col_e:
    entrepots_df = bloc_sites(
        "e", "Entrepôts (demande)", COLS_E, "un entrepôt",
        "Demande à satisfaire et localisation. La case de gauche d'une ligne permet de la supprimer.",
        "Coût de préparation par unité (optionnel).")
usines, entrepots = sites_depuis(usines_df, COLS_U), sites_depuis(entrepots_df, COLS_E)

# ---------------------------------------------------------------------------
# 2 · Coûts unitaires de transport
# ---------------------------------------------------------------------------
st.subheader("2 · Coûts unitaires de transport (€ par unité)")
st.caption("Une ligne par usine, une colonne par entrepôt. Les coûts sont liés aux noms des villes. "
           "Les coûts de production et de préparation (optionnels) s'ajoutent au coût de transport.")
t1, _ = st.columns([1, 3])
t1.number_input("Tarif d'estimation (€ par unité et par 1000 km)", min_value=0.0, step=10.0, value=100.0, key="tarif",
                help="Coût estimé = distance à vol d'oiseau × ce tarif. Sert uniquement à compléter des coûts manquants.")
zone_boutons = st.container()   # affiché au-dessus du tableau, mais traité après lui (voir plus bas)
noms_u, noms_e = [s["nom"] for s in usines], [s["nom"] for s in entrepots]
noms_valides = (bool(usines) and bool(entrepots) and all(noms_u) and all(noms_e)
                and len({dn.normaliser(x) for x in noms_u}) == len(noms_u)
                and len({dn.normaliser(x) for x in noms_e}) == len(noms_e))
if not usines or not entrepots:
    st.info("Ajoutez au moins une usine et un entrepôt pour saisir des coûts.")
elif not noms_valides:
    st.warning("Chaque usine et chaque entrepôt doit avoir un nom unique pour afficher la matrice.")
else:
    # Le tableau garde en mémoire les modifications de l'utilisateur : on lui donne donc une base FIGÉE
    # (ss.couts_base), renouvelée seulement si la structure change (autres noms) ou si le programme modifie
    # les coûts (boutons : ss.ver change). Les saisies sont reportées dans ss.couts.
    empreinte = hashlib.md5(("|".join(noms_u) + "//" + "|".join(noms_e)).encode()).hexdigest()[:8]
    cle_matrice = f"couts_{ss.ver}_{empreinte}"
    if ss.get("cle_matrice") != cle_matrice:
        ss.couts_base = dict(ss.couts)
        ss.cle_matrice = cle_matrice
    options = {"placeholder": "–"} if "placeholder" in inspect.signature(st.data_editor).parameters else {}
    edite_m = st.data_editor(
        matrice_df(noms_u, noms_e, ss.couts_base), key=cle_matrice, **PLEIN,
        column_config={e: st.column_config.NumberColumn(e, min_value=0) for e in noms_e}, **options)
    synchroniser(noms_u, noms_e, edite_m, ss.couts)

with zone_boutons:
    b1, b2, _ = st.columns([1, 1, 3])
    complete = b1.button("Compléter", disabled=not noms_valides,
                         help="Estime les coûts manquants : distance à vol d'oiseau × tarif.")
    toutes = b2.button("Tout estimer", disabled=not noms_valides,
                       help="Remplace tous les coûts par l'estimation distance × tarif.")
if complete or toutes:
    nb, sans_coord = estimer(usines, entrepots, ss.couts, ss.tarif, toutes=toutes)
    if sans_coord:
        ss.message = ("warning", f"{nb} coût(s) estimé(s). {sans_coord} paire(s) sans coordonnées complètes.")
    elif nb:
        ss.message = ("success", f"{nb} coût(s) estimé(s) (distance à vol d'oiseau × {fmt1(ss.tarif)} € / 1000 km).")
    else:
        ss.message = ("info", "Aucun coût manquant.")
    ss.ver += 1
    st.rerun()

# ---------------------------------------------------------------------------
# 3 · Plan de distribution
# ---------------------------------------------------------------------------
st.subheader("3 · Plan de distribution")
st.checkbox("Améliorer jusqu'à l'optimum (méthode MODI)", key="modi",
            help="La méthode des pénalités donne un plan de départ, en général très bon mais pas toujours optimal. "
                 "Le contrôle MODI (potentiels) cherche s'il existe moins cher et améliore le plan au besoin.")
erreurs, pb = verifier(usines, entrepots, ss.couts)
if erreurs:
    st.error("**Le plan ne peut pas être calculé.**\n\n" + "\n".join(f"- {e}" for e in erreurs))
    st.stop()

res = algo.resoudre(pb["couts"], pb["offres"], pb["demandes"], optimiser=ss.modi)
liens = liaisons(pb, res.plan, usines, entrepots)
ecart = res.cout_vogel - res.cout_optimal
pct = 100 * ecart / res.cout_optimal if res.cout_optimal > 0 else 0.0
n_u, n_e = len(usines), len(entrepots)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Coût total minimal" if res.ameliore else "Coût total", f"{fmt(res.cout)} €",
          help="Somme, sur chaque liaison retenue, de quantité × coût unitaire.")
k2.metric("Quantité expédiée", f"{fmt(sum(l['qte'] for l in liens))} unités")
k3.metric("Liaisons retenues", len(liens), help="Nombre de couples usine → entrepôt utilisés par le plan.")
if res.ameliore or res.est_optimal:
    k4.metric("Optimalité", "Optimal ✓")
else:
    k4.metric("Écart à l'optimum", f"+{fmt1(pct)} %", delta=f"+{fmt(ecart)} €", delta_color="inverse")

part_extra = sum(l["qte"] * l["extra"] for l in liens)
if part_extra > 1e-9:
    st.caption(f"Dont transport : {fmt(res.cout - part_extra)} € · production et préparation : {fmt(part_extra)} €.")

if res.ameliore and not res.est_optimal:
    st.success(f"Plan amélioré par la méthode MODI en {res.pivots} itération(s) : "
               f"{fmt(res.cout_vogel)} € → {fmt(res.cout_optimal)} € (−{fmt(ecart)} €, −{fmt1(pct)} %).")
elif res.est_optimal:
    st.success("Le contrôle MODI ne trouve aucune amélioration : ce plan est optimal.")
else:
    st.info(f"Le contrôle MODI trouve un plan moins cher : {fmt(res.cout_optimal)} € "
            f"(−{fmt(ecart)} €, soit −{fmt1(pct)} %). Cochez « Améliorer jusqu'à l'optimum » pour l'afficher.")

if any(x > algo.EPS for x in res.stock_non_expedie):
    st.warning(f"La capacité totale ({fmt(sum(pb['offres']))}) dépasse la demande ({fmt(sum(pb['demandes']))}) : "
               f"{fmt(sum(res.stock_non_expedie))} unités ne sont pas expédiées (entrepôt fictif de coût nul).")
if any(x > algo.EPS for x in res.demande_non_servie):
    st.warning(f"La demande totale ({fmt(sum(pb['demandes']))}) dépasse la capacité ({fmt(sum(pb['offres']))}) : "
               f"{fmt(sum(res.demande_non_servie))} unités ne sont pas servies (usine fictive de coût nul).")

# Comparaison avec le plan d'exemple de l'annexe (seulement si les données sont celles de l'annexe)
cout_ref = cout_plan_reference(pb, usines, entrepots, ss.plan_ref) if ss.get("plan_ref") else None
if cout_ref is not None:
    def ligne_cmp(nom, valeur, gras=False):
        delta = "" if valeur == cout_ref else f"{fmt(valeur - cout_ref)} € ({100 * (valeur - cout_ref) / cout_ref:+.1f} %)".replace(".", ",")
        b = ("<b>", "</b>") if gras else ("", "")
        return f'<tr><td>{b[0]}{nom}{b[1]}</td><td class="num">{b[0]}{fmt(valeur)} €{b[1]}</td><td class="num">{delta}</td></tr>'
    st.markdown('<table class="tab" style="max-width:640px"><thead><tr><th>Comparaison des coûts</th>'
                '<th class="num">Coût total</th><th class="num">Écart au plan de l\'annexe</th></tr></thead><tbody>'
                + ligne_cmp("Plan d'exemple de l'annexe", cout_ref)
                + ligne_cmp("Méthode des pénalités (Vogel)", res.cout_vogel, not res.ameliore)
                + ligne_cmp("Optimum (méthode MODI)", res.cout_optimal, res.ameliore)
                + '</tbody></table>', unsafe_allow_html=True)
    st.caption("Le plan d'exemple de l'annexe est réalisable, mais d'autres plans coûtent moins cher : "
               "il ne s'agit donc pas d'un minimum.")

# Matrice du plan, comme dans l'annexe
def pastille_qte(q: float, c: str) -> str:
    """Quantité d'une case du plan, sur la couleur de l'usine (comme sur la carte)."""
    if q <= algo.EPS:
        return ""
    return f'<span class="qte" style="background:{c};color:{carte.encre(c)}">{fmt(q)}</span>'


fict_col = any(x > algo.EPS for x in res.stock_non_expedie)
fict_lig = any(x > algo.EPS for x in res.demande_non_servie)
entete = "".join(f'<th class="num">{esc(e["nom"])}<div class="sous">demande {fmt(e["val"])}</div></th>' for e in entrepots)
if fict_col:
    entete += '<th class="num fictif">Stock non expédié<div class="sous">entrepôt fictif</div></th>'
corps = ""
for i, u in enumerate(usines):
    c = carte.couleur(i)
    cases = "".join(f'<td class="num">{pastille_qte(res.plan[i][j], c)}</td>' for j in range(n_e))
    if fict_col:
        s = res.stock_non_expedie[i]
        cases += f'<td class="num fictif">{fmt(s) if s > algo.EPS else ""}</td>'
    corps += (f'<tr><td><span class="pastille" style="background:{c}"></span><b>{esc(u["nom"])}</b>'
              f'<div class="sous">capacité {fmt(u["val"])}</div></td>{cases}'
              f'<td class="num"><b>{fmt(sum(res.plan[i]))}</b></td></tr>')
if fict_lig:
    cases = "".join(f'<td class="num fictif">{fmt(res.demande_non_servie[j]) if res.demande_non_servie[j] > algo.EPS else ""}</td>'
                    for j in range(n_e))
    corps += (f'<tr><td class="fictif"><b>Demande non servie</b><div class="sous">usine fictive</div></td>{cases}'
              f'<td class="num fictif">{fmt(sum(res.demande_non_servie))}</td></tr>')
recus = "".join(f'<td class="num">{fmt(sum(res.plan[i][j] for i in range(n_u)))}</td>' for j in range(n_e))
if fict_col:
    recus += f'<td class="num fictif">{fmt(sum(res.stock_non_expedie))}</td>'
st.markdown(f'<table class="tab"><thead><tr><th>Plan (unités)</th>{entete}<th class="num">Expédié</th></tr></thead>'
            f'<tbody>{corps}<tr class="tot"><td>Reçu</td>{recus}<td class="num">{fmt(sum(l["qte"] for l in liens))}</td></tr></tbody></table>',
            unsafe_allow_html=True)

with st.expander("Détail des itérations (méthode des pénalités)"):
    st.latex(r"\text{pénalité d'une ligne ou d'une colonne} = (2^{\text{e}}\ \text{plus petit coût}) - (\text{plus petit coût})")
    st.caption("À chaque étape, on retient la ligne (usine) ou la colonne (entrepôt) de plus forte pénalité, "
               "puis on remplit sa cellule la moins chère avec le maximum possible, et on retire l'usine ou "
               "l'entrepôt épuisé. « 1 cellule » : il ne reste qu'une cellule libre dans cette ligne ou colonne.")
    nu, ne = noms_u + ["Usine fictive"], noms_e + ["Entrepôt fictif"]

    def texte_pen(pens, noms):
        return ", ".join(f"{noms[k]} : {'1 cellule' if p is None else fmt(p)}" for k, p in pens.items())

    st.dataframe(pd.DataFrame([{
        "N°": it.numero,
        "Pénalités des usines": texte_pen(it.pen_lignes, nu),
        "Pénalités des entrepôts": texte_pen(it.pen_colonnes, ne),
        "Retenu": f"{'usine' if it.type_choix == 'ligne' else 'entrepôt'} "
                  f"{(nu if it.type_choix == 'ligne' else ne)[it.indice_choix]}",
        "Cellule remplie": f"{nu[it.cellule[0]]} → {ne[it.cellule[1]]}",
        "Coût unitaire": it.cout,
        "Quantité": it.quantite,
        "Reste usine": it.reste_ligne,
        "Reste entrepôt": it.reste_colonne,
    } for it in res.iterations]), hide_index=True, **PLEIN,
        column_config={"Coût unitaire": st.column_config.NumberColumn(format="%g"),
                       "Quantité": st.column_config.NumberColumn(format="%d"),
                       "Reste usine": st.column_config.NumberColumn(format="%d"),
                       "Reste entrepôt": st.column_config.NumberColumn(format="%d"),
                       "Pénalités des usines": st.column_config.TextColumn(width="large"),
                       "Pénalités des entrepôts": st.column_config.TextColumn(width="large")})

# ---------------------------------------------------------------------------
# 4 · Carte des flux
# ---------------------------------------------------------------------------
st.subheader("4 · Carte des flux")
sans_position = [s["nom"] for s in (*usines, *entrepots) if not carte.geo_ok(s["lat"], s["lon"])]
if sans_position:
    st.warning("Absents de la carte (coordonnées manquantes) : " + ", ".join(sans_position) + ".")
m = carte.construire_carte(usines, entrepots, liens)
if st_folium is not None:
    st_folium(m, height=600, use_container_width=True, returned_objects=[])
else:
    import streamlit.components.v1 as components
    components.html(m.get_root().render(), height=600)
st.caption("Usines : marqueurs bleus · entrepôts : marqueurs rouges · une couleur de ligne par usine, "
           "épaisseur proportionnelle à la quantité. Survolez une liaison pour voir la quantité, le coût unitaire "
           "et le coût total ; le panneau de droite permet de masquer des calques.")

st.subheader("Liaisons retenues")
lignes = "".join(
    f'<tr><td><span class="pastille" style="background:{carte.couleur(l["i"])}"></span>{esc(l["usine"])}</td>'
    f'<td>{esc(l["entrepot"])}</td><td class="num">{fmt(l["qte"])}</td>'
    f'<td class="num">{fmt1(l["unitaire"])} €</td><td class="num"><b>{fmt(l["total"])} €</b></td></tr>' for l in liens)
st.markdown('<table class="tab" style="max-width:820px"><thead><tr><th>Usine</th><th>Entrepôt</th>'
            '<th class="num">Quantité</th><th class="num">Coût unitaire</th><th class="num">Coût total</th></tr></thead>'
            f'<tbody>{lignes}<tr class="tot"><td colspan="2">Total</td><td class="num">{fmt(sum(l["qte"] for l in liens))}</td>'
            f'<td></td><td class="num">{fmt(res.cout)} €</td></tr></tbody></table>', unsafe_allow_html=True)

with st.expander("Résumé et exports"):
    resume = "\n".join(f"{l['usine']} → {l['entrepot']} : {fmt(l['qte'])} unités × {fmt1(l['unitaire'])} € = {fmt(l['total'])} €"
                       for l in liens)
    resume += f"\nCoût total : {fmt(res.cout)} €"
    st.code(resume, language=None)
    tableau = pd.DataFrame([{"Usine": l["usine"], "Entrepôt": l["entrepot"], "Quantité": l["qte"],
                             "Coût unitaire (€)": l["unitaire"], "Coût total (€)": l["total"]} for l in liens])
    matrice_plan = pd.DataFrame(res.plan, index=noms_u, columns=noms_e)
    d1, d2, d3 = st.columns(3)
    d1.download_button("Liaisons (CSV)", data=tableau.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name="liaisons.csv", mime="text/csv")
    d2.download_button("Plan en matrice (CSV)", data=matrice_plan.to_csv(sep=";", decimal=",").encode("utf-8-sig"),
                       file_name="plan_de_distribution.csv", mime="text/csv")
    d3.download_button("Carte (HTML)", data=m.get_root().render().encode("utf-8"),
                       file_name="carte_flux.html", mime="text/html")

st.divider()
st.caption("Fonds de carte : © contributeurs OpenStreetMap, © OpenTopoMap. Coordonnées des villes inconnues : "
           "API publique Nominatim (usage modéré). Estimation de coûts sans Internet : distance à vol d'oiseau × tarif.")

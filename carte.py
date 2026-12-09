"""Carte Folium des flux : usines (marqueurs bleus), entrepôts (marqueurs rouges), liaisons colorées."""
from __future__ import annotations

import html

import folium
from folium.plugins import PolyLineTextPath

import geo

BLEU, ROUGE = "#1f5fd6", "#d62728"           # marqueurs des usines et des entrepôts (imposés par le sujet)
# Couleurs des liaisons, une par usine : palette lisible (Okabe-Ito), sans bleu ni rouge purs.
COULEURS = ["#E69F00", "#009E73", "#CC79A7", "#8C564B", "#56B4E9", "#B8A600", "#6A3D9A", "#D55E00", "#5B7083", "#17BECF"]
EPAISSEUR_MIN, EPAISSEUR_MAX = 2.5, 14.0


def couleur(k: int) -> str:
    return COULEURS[k % len(COULEURS)]


def encre(hex_: str) -> str:
    """Texte noir ou blanc, selon la luminosité de la couleur de fond."""
    n = int(hex_[1:], 16)
    r, g, b = n >> 16, (n >> 8) & 255, n & 255
    return "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def _fmt(x: float) -> str:
    return f"{round(x):,}".replace(",", " ")


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00") + " €"


def epaisseur(q: float, q_max: float) -> float:
    """Épaisseur du trait proportionnelle à la quantité transportée."""
    return EPAISSEUR_MIN + (EPAISSEUR_MAX - EPAISSEUR_MIN) * (q / q_max if q_max > 0 else 0.0)


def _pin(couleur_fond: str, symbole: str, rond: bool) -> str:
    rayon = "50%" if rond else "7px"
    return (f'<div style="background:{couleur_fond};color:#fff;width:32px;height:32px;border-radius:{rayon};'
            'border:3px solid #fff;box-shadow:0 0 5px rgba(0,0,0,.65);font:17px/26px sans-serif;text-align:center">'
            f'{symbole}</div>')


def construire_carte(usines, entrepots, liaisons) -> folium.Map:
    """Carte des flux.

    usines, entrepots : listes de dicts {nom, lat, lon, val, ...} (val = capacité ou demande) ;
    liaisons          : liste de dicts {i, j, usine, entrepot, qte, unitaire, total, extra, transport}.
    Les sites sans coordonnées ne sont pas affichés (ni leurs liaisons).
    """
    def place(s):
        return geo_ok(s["lat"], s["lon"])

    sites = [s for s in (*usines, *entrepots) if place(s)]
    if not sites:
        sites = [{"lat": 20.0, "lon": 0.0}]
    m = folium.Map(location=[sum(s["lat"] for s in sites) / len(sites), sum(s["lon"] for s in sites) / len(sites)],
                   zoom_start=2, tiles=None, control_scale=True, world_copy_jump=True)
    # Fonds sans clé d'API (CartoDB en exige une depuis peu)
    folium.TileLayer("openstreetmap", name="OpenStreetMap").add_to(m)
    folium.TileLayer(
        tiles="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", name="Relief (OpenTopoMap)", show=False, max_zoom=17,
        attr='Données © contributeurs <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, '
             'SRTM · Style © <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)').add_to(m)

    q_max = max((l["qte"] for l in liaisons), default=0.0)
    expedie = {i: 0.0 for i in range(len(usines))}
    recu = {j: 0.0 for j in range(len(entrepots))}
    cout_usine = {i: 0.0 for i in range(len(usines))}
    for l in liaisons:
        expedie[l["i"]] += l["qte"]
        recu[l["j"]] += l["qte"]
        cout_usine[l["i"]] += l["total"]

    # Liaisons : un calque par usine (activable), épaisseur ∝ quantité, infobulle au survol
    for i, u in enumerate(usines):
        mes = [l for l in liaisons if l["i"] == i and place(u) and place(entrepots[l["j"]])]
        if not mes:
            continue
        c = couleur(i)
        groupe = folium.FeatureGroup(
            name=f'<span style="color:{c};font-size:16px">●</span> Liaisons de {html.escape(u["nom"])} · {_fmt(expedie[i])} unités',
            show=True)
        for l in mes:
            e = entrepots[l["j"]]
            trace = geo.arc(u["lat"], u["lon"], e["lat"], e["lon"])
            detail = ""
            if l["extra"] > 1e-9:
                detail = (f'<br><span style="opacity:.75">dont transport {_eur(l["transport"])}, '
                          f'production/préparation {_eur(l["extra"])}</span>')
            infobulle = (f'<div style="font:13px/1.5 sans-serif"><b>{html.escape(l["usine"])} → {html.escape(l["entrepot"])}</b><br>'
                         f'Quantité expédiée : <b>{_fmt(l["qte"])}</b> unités<br>'
                         f'Coût unitaire : <b>{_eur(l["unitaire"])}</b>{detail}<br>'
                         f'Coût total de la liaison : <b>{_eur(l["total"])}</b></div>')
            poids = epaisseur(l["qte"], q_max)
            ligne = folium.PolyLine(trace, color=c, weight=poids, opacity=0.9, tooltip=folium.Tooltip(infobulle, sticky=True))
            ligne.add_to(groupe)
            folium.PolyLine(trace, color=c, weight=max(poids, 16), opacity=0.01,      # zone de survol élargie
                            tooltip=folium.Tooltip(infobulle, sticky=True)).add_to(groupe)
            PolyLineTextPath(ligne, "      ►      ", repeat=True, offset=poids / 3 + 3,
                             attributes={"fill": "#ffffff", "font-weight": "bold", "font-size": str(round(6 + poids)),
                                         "stroke": c, "stroke-width": "0.6"}).add_to(groupe)
        groupe.add_to(m)

    # Usines (bleu) et entrepôts (rouge)
    g_usines = folium.FeatureGroup(name=f'<span style="color:{BLEU};font-size:16px">■</span> Usines', show=True)
    for i, u in enumerate(usines):
        if not place(u):
            continue
        ligne_prod = f"<br>Production : {_eur(u['extra'])} / unité" if _pos(u.get("extra")) else ""
        popup = folium.Popup(f"<b>🏭 {html.escape(u['nom'])}</b><br>Capacité : {_fmt(u['val'])} unités<br>"
                             f"Expédié : {_fmt(expedie[i])} unités ({_eur(cout_usine[i])}){ligne_prod}", max_width=280)
        folium.Marker((u["lat"], u["lon"]), icon=folium.DivIcon(html=_pin(BLEU, "🏭", False), icon_size=(32, 32), icon_anchor=(33, 16)),
                      tooltip=f"Usine : {u['nom']} (capacité {_fmt(u['val'])})", popup=popup, z_index_offset=900).add_to(g_usines)
    g_usines.add_to(m)

    g_entrepots = folium.FeatureGroup(name=f'<span style="color:{ROUGE};font-size:16px">●</span> Entrepôts', show=True)
    for j, e in enumerate(entrepots):
        if not place(e):
            continue
        ligne_prep = f"<br>Préparation : {_eur(e['extra'])} / unité" if _pos(e.get("extra")) else ""
        popup = folium.Popup(f"<b>📦 {html.escape(e['nom'])}</b><br>Demande : {_fmt(e['val'])} unités<br>"
                             f"Reçu : {_fmt(recu[j])} unités{ligne_prep}", max_width=280)
        folium.Marker((e["lat"], e["lon"]), icon=folium.DivIcon(html=_pin(ROUGE, "📦", True), icon_size=(32, 32), icon_anchor=(-1, 16)),
                      tooltip=f"Entrepôt : {e['nom']} (demande {_fmt(e['val'])})", popup=popup, z_index_offset=900).add_to(g_entrepots)
    g_entrepots.add_to(m)

    # Noms des villes
    noms = folium.FeatureGroup(name="Noms des villes", show=True)
    halo = "-1px -1px 0 #fff,1px -1px 0 #fff,-1px 1px 0 #fff,1px 1px 0 #fff,0 0 4px #fff"
    deja = set()
    for s in (*usines, *entrepots):
        if not place(s) or (s["nom"], round(s["lat"], 2), round(s["lon"], 2)) in deja:
            continue
        deja.add((s["nom"], round(s["lat"], 2), round(s["lon"], 2)))
        corps = (f'<div style="font:700 12px sans-serif;color:#122036;white-space:nowrap;text-shadow:{halo};'
                 f'transform:translate(-50%,20px)">{html.escape(s["nom"])}</div>')
        folium.Marker((s["lat"], s["lon"]), icon=folium.DivIcon(html=corps, icon_size=(0, 0), icon_anchor=(0, 0)),
                      interactive=False).add_to(noms)
    noms.add_to(m)

    # Légende
    lignes = "".join(
        f'<div style="margin:3px 0"><span style="display:inline-block;width:22px;height:6px;border-radius:3px;'
        f'background:{couleur(i)};margin-right:8px;vertical-align:middle"></span>'
        f'<b>{html.escape(u["nom"])}</b> · {_fmt(expedie[i])} unités · {_fmt(cout_usine[i])} €</div>'
        for i, u in enumerate(usines) if expedie[i] > 0)
    legende = ('<div style="position:fixed;bottom:44px;left:10px;z-index:9999;background:rgba(255,255,255,.95);'
               'border:1px solid #b8c2d3;border-radius:8px;padding:8px 12px;font:12px/1.4 sans-serif;color:#122036;'
               'max-width:min(330px,60%);box-shadow:0 1px 5px rgba(0,0,0,.25)">'
               f'<div style="margin-bottom:4px"><span style="color:{BLEU}">■</span> Usine &nbsp; '
               f'<span style="color:{ROUGE}">●</span> Entrepôt</div>{lignes}'
               f'<div style="margin-top:5px;opacity:.75">Épaisseur du trait proportionnelle à la quantité '
               f'({_fmt(q_max)} unités = {EPAISSEUR_MAX:g} px)</div></div>')
    m.get_root().html.add_child(folium.Element(legende))
    m.get_root().header.add_child(folium.Element(
        "<style>.leaflet-control-scale-line:not(:first-child){display:none}</style>"))  # échelle en km seulement

    lats, lons = [s["lat"] for s in sites], [s["lon"] for s in sites]
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(45, 45))
    folium.LayerControl(collapsed=True, position="topright").add_to(m)
    return m


def geo_ok(lat, lon) -> bool:
    try:
        return -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180
    except (TypeError, ValueError):
        return False


def _pos(x) -> bool:
    try:
        return x is not None and float(x) > 1e-9
    except (TypeError, ValueError):
        return False

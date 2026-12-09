# A4.7 · Optimisation des flux logistiques par la méthode des pénalités

Outil d'aide à la décision (Python · Streamlit · Folium) pour le projet **A4.7 – Recherche Opérationnelle / Supply Chain** :
répartir la production de plusieurs **usines** entre plusieurs **entrepôts** au **coût de transport minimal**.

## Lancer l'outil

```bash
pip install -r requirements.txt
streamlit run app.py
```

L'application s'ouvre sur `http://localhost:8501` avec les données de test de l'annexe déjà chargées.

## Ce que fait l'outil

| Exigence du sujet | Où le voir |
|---|---|
| Ajouter / gérer usines et entrepôts : nom, capacité ou demande, latitude/longitude | Section **1** : deux tableaux éditables (ajout avec « + », suppression via la case de gauche) et un formulaire d'ajout. Le nom d'une ville connue remplit ses coordonnées ; sinon l'API Nominatim les cherche. |
| Coûts unitaires de transport (usine × entrepôt) et coûts de production / préparation (optionnels) | Section **2** : matrice éditable. Colonnes « Prod. €/u » (usines) et « Prép. €/u » (entrepôts) : elles s'ajoutent au coût de transport. Boutons « Compléter » / « Tout estimer » (distance × tarif) si un coût manque. |
| Plan de distribution par la méthode des pénalités et coût minimal | Section **3** : plan en matrice (comme l'annexe), coût total, détail de chaque itération (pénalités de chaque ligne et colonne, cellule remplie, quantité). |
| Carte interactive | Section **4** : usines = marqueurs **bleus**, entrepôts = marqueurs **rouges**, liaisons retenues = lignes colorées (une couleur par usine) dont l'**épaisseur est proportionnelle à la quantité**. Au survol : quantité, coût unitaire, coût total. Calques masquables, fonds OSM / relief. |

Exports : liaisons (CSV), plan en matrice (CSV), carte (HTML autonome).

## La méthode

**Méthode des pénalités (Vogel)** – à chaque étape :

1. pénalité d'une ligne ou d'une colonne = 2ᵉ plus petit coût − plus petit coût (parmi les cellules restantes) ; s'il ne reste qu'une cellule, la ligne est prioritaire ;
2. on retient la ligne ou la colonne de pénalité maximale (égalité : celle qui contient la cellule la moins chère, puis les lignes avant les colonnes) ;
3. on remplit sa cellule la moins chère avec min(offre restante, demande restante) ;
4. on retire l'usine ou l'entrepôt épuisé, et on recommence jusqu'à épuisement.

**Contrôle d'optimalité (MODI, méthode des potentiels)** – la méthode des pénalités donne un très bon plan de départ, mais pas toujours le meilleur. Case « Améliorer jusqu'à l'optimum » : on calcule les potentiels uᵢ + vⱼ, on cherche le coût réduit le plus négatif, on pivote sur le cycle correspondant, jusqu'à ce qu'aucun coût réduit ne soit négatif. Les cas dégénérés sont traités (cellules de base à quantité nulle).

**Cas particuliers** : offre ≠ demande (entrepôt ou usine fictif de coût nul, signalé par un avertissement), capacité ou demande nulle (ligne ignorée), coût unitaire effectif = transport + production + préparation.

## À propos de l'annexe du sujet

Avec les données de l'annexe (5 usines, 7 entrepôts), l'outil trouve :

| | Coût total |
|---|---|
| Plan d'exemple de l'annexe | 38 280 000 € |
| **Méthode des pénalités (Vogel)** | **35 580 000 €** |
| Optimum (MODI) | 31 980 000 € |

Le plan « d'exemple » de l'annexe est réalisable (capacités et demandes respectées) mais **n'est pas minimal** : un plan moins cher existe, ce que confirme un solveur linéaire indépendant (`scipy.optimize.linprog`, utilisé dans les tests). L'outil affiche ce tableau de comparaison tant que les données sont celles de l'annexe.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `app.py` | Interface Streamlit (saisie, résultats, carte, exports) |
| `algo.py` | Méthode des pénalités, MODI, équilibrage (aucune dépendance à Streamlit) |
| `outils.py` | Tableaux, contrôle des données, estimation des coûts, liaisons |
| `carte.py` | Carte Folium (marqueurs, arcs, épaisseurs, infobulles, légende) |
| `geo.py` | Distances, arcs de grand cercle, géocodage Nominatim |
| `donnees.py` | Villes connues et jeu de test de l'annexe |
| `test_projet.py` | 327 tests automatiques |

## Tests

```bash
pip install pytest scipy
pytest -q
```

Les tests couvrent : première itération calculée à la main, exemple classique (Vogel 779, optimum 743), annexe, cas déséquilibrés, lignes nulles, dégénérescence, 150 instances aléatoires comparées à `linprog`, contrôle des données, carte (marqueurs, infobulles, épaisseurs) et interface (`streamlit.testing`).

## Déploiement (Streamlit Community Cloud)

1. Déposer ce dossier dans un dépôt GitHub (`app.py` et `requirements.txt` à la racine).
2. Sur <https://share.streamlit.io> : **Create app** → choisir le dépôt, la branche `main` et le fichier `app.py` → **Deploy**.

## Scénario conseillé pour la vidéo de démonstration (≈ 3 min)

1. **Données** : « Charger les données de test » ; montrer les tableaux des usines et des entrepôts, puis la matrice des coûts.
2. **Gestion** : ajouter un entrepôt (ex. *Londres*, coordonnées automatiques), compléter ses coûts avec « Compléter », puis le supprimer.
3. **Résultat** : lire le plan et le coût total ; ouvrir « Détail des itérations » et commenter la 1ʳᵉ ligne (pénalité 500 sur Bruxelles).
4. **Optimalité** : cocher « Améliorer jusqu'à l'optimum » (35,58 M€ → 31,98 M€) et commenter le tableau de comparaison avec l'annexe.
5. **Carte** : survoler une liaison (quantité, coût unitaire, coût total), masquer une usine avec le panneau de calques, zoomer.
6. **Exports** : télécharger le CSV et la carte HTML.

## Limites

- Les coûts estimés par « distance × tarif » sont des ordres de grandeur, pas des tarifs réels.
- Le géocodage Nominatim demande une connexion Internet et un usage modéré (une requête par seconde).
- Les arcs de la carte sont des grands cercles : ils représentent les flux, pas les routes réelles.

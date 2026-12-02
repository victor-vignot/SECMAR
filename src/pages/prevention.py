"""Page « Priorités de prévention » : où et quand agir, selon les filtres.

Tous les chiffres et toutes les phrases suivent les filtres. Les garde-fous
(effectifs minimaux, tendances par zone, états vides) sont dans
`src.utils.prevention` ; cette page ne fait que mettre en forme.
"""

import pandas as pd
from dash import Dash, Input, Output, State, dcc, html
from dash.development.base_component import Component

from config import (
    NOMS_MOIS,
    PREVENTION_APRES,
    PREVENTION_AVANT,
    PREVENTION_EXCES_MIN_PCT,
    PREVENTION_MIN_COUPLE,
    PREVENTION_MIN_POURCENTAGE,
    PREVENTION_MIN_TENDANCE,
    PREVENTION_NB_PRIORITES,
    VALEUR_TOUTES,
    ZONES,
)
from src.components.grilles import ECHELLE_ORANGE, creer_case, creer_grille
from src.components.info import creer_bulle_info, creer_titre_avec_info
from src.components.kpi import creer_carte_indicateur
from src.pages.dashboard import creer_pied_page
from src.utils import prevention as p

# En dessous de ce nombre d'opérations, la page signale une sélection réduite.
SEUIL_SELECTION_REDUITE = 100
MODE_VOLUMES = "volumes"
MODE_PARTS = "parts"
COULEURS_EVENEMENTS = ["#1F4E79", "#B5442F", "#E3B23C", "#A9B6C1"]
PERIODE_AVANT = f"{PREVENTION_AVANT[0]}–{PREVENTION_AVANT[1]}"
PERIODE_APRES = f"{PREVENTION_APRES[0]}–{PREVENTION_APRES[1]}"
PERIODE_TOTALE = f"{PREVENTION_AVANT[0]}–{PREVENTION_APRES[1]}"


def _rang(n: int) -> str:
    """1 → « 1re », 3 → « 3e »."""
    return "1re" if n == 1 else f"{n}e"


def _liste(identifiant: str, options: list[dict[str, str]], valeur: str) -> dcc.Dropdown:
    """Liste déroulante sans croix d'effacement."""
    return dcc.Dropdown(id=identifiant, options=options, value=valeur, clearable=False)


def section_filtres() -> html.Section:
    """Les trois filtres de la page."""
    evenements = [{"label": "Les quatre événements évitables", "value": VALEUR_TOUTES}] + [
        {"label": court, "value": source} for source, court in p.EVENEMENTS_EVITABLES.items()]
    embarcations = [{"label": libelle, "value": cle}
                    for cle, (_, libelle) in p.EMBARCATIONS.items()]
    facades = [{"label": "Toutes les façades", "value": VALEUR_TOUTES}] + [
        {"label": nom, "value": nom} for nom in ZONES.values()]
    return html.Section(className="panneau", children=[
        html.Div(className="grille-filtres grille-filtres--3", children=[
            html.Div([html.Label("Événement", htmlFor="prev-evenement", className="libelle-filtre"),
                      _liste("prev-evenement", evenements, VALEUR_TOUTES)]),
            html.Div([html.Label("Embarcation", htmlFor="prev-embarcation",
                                 className="libelle-filtre"),
                      _liste("prev-embarcation", embarcations, p.EMBARCATION_DEFAUT)]),
            html.Div([html.Label("Façade", htmlFor="prev-facade", className="libelle-filtre"),
                      _liste("prev-facade", facades, VALEUR_TOUTES)]),
        ]),
        html.P("Tous les indicateurs, le calendrier, le classement et la fiche suivent "
               "ces filtres.",
               className="legende"),
        html.P(id="prev-alerte", className="avertissement", hidden=True),
    ])


def bulle_evitables() -> html.Details:
    """Définition des opérations évitables."""
    return creer_bulle_info(
        "Définition des opérations évitables",
        html.P("Ce que l'on compte comme « évitable »", className="bulle-info-titre"),
        html.P("Des opérations qu'une meilleure préparation aurait souvent permis d'éviter :"),
        html.Ul([
            html.Li([html.Strong("Avarie de propulsion"),
                     " : panne moteur (entretien, carburant, refroidissement)."]),
            html.Li([html.Strong("Rupture de mouillage"),
                     " : ancre qui chasse ou amarre qui cède."]),
            html.Li([html.Strong("Échouement"), " : erreur de navigation, marée mal anticipée."]),
            html.Li([html.Strong("Hélice engagée"),
                     " : cordage, filet ou bout pris dans l'hélice."]),
        ]),
        html.P("Non comptés : urgences médicales, chavirements, voies d'eau, baignade, fausses "
               "alertes. « Inexpérience » et « dérive sans avarie » sont exclues : SEAMIS ne les "
               "utilise quasiment plus depuis 2021, elles fausseraient les tendances.",
               className="legende"),
        html.P(f"Périmètre : plaisance et loisirs nautiques en métropole, {PERIODE_TOTALE}, "
               "opérations dont le département est renseigné.", className="legende"),
    )


def section_indicateurs() -> html.Section:
    """Quatre cartes, remplies par callback."""
    return html.Section(className="grille-kpi grille-kpi--4", children=[
        creer_carte_indicateur("Opérations évitables", "—", f"sélection, {PERIODE_TOTALE}",
                               "principal", "prev-kpi-operations", bulle_evitables()),
        creer_carte_indicateur("Premier événement", "—", "", "grave", "prev-kpi-principal"),
        creer_carte_indicateur("En juillet–août", "—", "des opérations, sur deux mois",
                               "alerte", "prev-kpi-ete"),
        creer_carte_indicateur("Plus forte hausse", "—", "", "secondaire", "prev-kpi-hausse"),
    ])


def section_calendrier() -> html.Section:
    """Calendrier département × mois, rempli par callback."""
    return html.Section(className="panneau", children=[
        html.Div(className="entete-carte", children=[
            html.Div([
                html.H2("Calendrier des opérations évitables", className="titre-section"),
                html.P(id="prev-calendrier-legende", className="legende"),
            ]),
            dcc.RadioItems(id="prev-mode", className="bascule", value=MODE_VOLUMES, options=[
                {"label": "Volumes", "value": MODE_VOLUMES},
                {"label": "Part de l'année", "value": MODE_PARTS}]),
        ]),
        html.Div(id="prev-calendrier"),
    ])


def bulle_classement() -> html.Details:
    """Méthode du classement."""
    return creer_bulle_info(
        "Méthode du classement",
        html.P("Comment le classement est calculé", className="bulle-info-titre"),
        html.P(f"Pour chaque zone, la tendance de toute sa plaisance (tous événements) entre "
               f"{PERIODE_AVANT} et {PERIODE_APRES} donne le nombre d'opérations attendu. Les "
               "opérations en excès sont celles observées au-delà de cet attendu."),
        html.P(f"Seuils : au moins {PREVENTION_MIN_COUPLE} opérations du couple sur "
               f"{PERIODE_AVANT}, un écart d'au moins {PREVENTION_EXCES_MIN_PCT} % à la tendance, "
               f"et au moins {PREVENTION_MIN_TENDANCE} opérations de plaisance dans la zone pour "
               "calculer sa tendance.", className="legende"),
        html.P("Les deux périodes encadrent le changement de logiciel de 2021 : la page Qualité "
               "des données en détaille les effets. La hausse des ruptures de mouillage commence "
               "dès 2018, elle ne vient donc pas du logiciel.", className="legende"),
    )


def section_priorites_et_fiche() -> html.Div:
    """Classement des priorités et fiche zone, côte à côte."""
    return html.Div(className="rangee-panneaux", children=[
        html.Section(className="panneau panneau-large", children=[
            creer_titre_avec_info(html.H2("Où agir en premier", className="titre-section"),
                                  bulle_classement()),
            html.P(f"Couples zone + événement classés par opérations en excès : {PERIODE_APRES} "
                   f"comparé à {PERIODE_AVANT}, au-delà de la tendance de la plaisance de la zone.",
                   className="legende"),
            html.Div(id="prev-priorites"),
        ]),
        html.Aside(className="panneau panneau-fiche", children=[
            html.Label("Fiche zone", htmlFor="prev-zone", className="libelle-filtre"),
            dcc.Dropdown(id="prev-zone", clearable=False, options=[], value=None),
            html.Div(id="prev-fiche"),
        ]),
    ])


def creer_page_prevention() -> html.Div:
    """Construit la page (les contenus chiffrés sont remplis par callback)."""
    return html.Div(className="contenu-page", children=[
        html.Section(className="intro-page", children=[
            html.H2("Priorités de prévention, par zone et par saison", className="titre-page"),
            html.P(f"Plaisance et loisirs nautiques en métropole, {PERIODE_TOTALE}. Quatre "
                   "événements qu'une meilleure préparation peut éviter : panne moteur, mouillage "
                   "qui lâche, échouement, hélice engagée.", className="chapeau"),
            html.P(["Ces chiffres mesurent une ", html.Strong("concentration d'opérations"),
                    ", pas un taux de risque : sans données de fréquentation, une zone très "
                    "pratiquée ressort mécaniquement. C'est pourquoi chaque hausse est comparée "
                    "à la tendance de la plaisance de sa propre zone."], className="avertissement"),
        ]),
        section_filtres(),
        section_indicateurs(),
        section_calendrier(),
        section_priorites_et_fiche(),
        creer_pied_page(),
    ])


# --- Mise en forme des résultats -------------------------------------------------

def _ligne_calendrier(departement: str, valeurs: pd.Series, mode: str,
                      maximum: float) -> tuple[str, list[html.Span], list[str]]:
    """Une ligne du calendrier : douze cases, la part de juillet–août et le total.

    En mode « part », une zone trop peu fournie a des cases « — » : une part
    calculée sur quelques opérations (100 % pour une seule) serait trompeuse.
    """
    total = int(valeurs.sum())
    cases = []
    for mois, valeur in valeurs.items():
        partie = valeur / total if total else 0.0
        if mode == MODE_PARTS and total < PREVENTION_MIN_POURCENTAGE:
            cases.append(creer_case("—", None, f"{departement} : {total} opérations, trop peu "
                                    "pour calculer une part", ECHELLE_ORANGE))
            continue
        if mode == MODE_VOLUMES:
            texte, intensite = str(int(valeur)), (valeur / maximum) ** 0.5 if maximum else 0.0
        else:
            texte, intensite = f"{partie * 100:.0f}", partie / maximum if maximum else 0.0
        cases.append(creer_case(
            texte, float(intensite),
            f"{departement}, {NOMS_MOIS[int(str(mois))]} : {int(valeur)} opérations "
            f"({partie * 100:.0f} % de l'année)", ECHELLE_ORANGE))
    ete = p.formater_part(p.part(valeurs[7] + valeurs[8], total))
    return departement, cases, [ete, p.formater_entier(total)]


def construire_calendrier(tableau: pd.DataFrame, mode: str) -> html.Div | html.P:
    """Grille département × mois ; volumes ou part de chaque mois dans l'année de la zone."""
    if tableau.empty:
        return html.P("Aucune opération pour cette sélection.", className="etat-vide")
    totaux = tableau.sum(axis=1)
    fournies = totaux >= PREVENTION_MIN_POURCENTAGE
    parts = tableau[fournies].div(totaux[fournies], axis=0)
    if mode == MODE_VOLUMES:
        maximum = float(tableau.to_numpy().max())
    else:
        maximum = float(parts.to_numpy().max()) if not parts.empty else 0.0
    lignes = [_ligne_calendrier(str(dep), valeurs, mode, maximum)
              for dep, valeurs in tableau.iterrows()]
    entetes = [NOMS_MOIS[m][0].upper() for m in range(1, 13)]
    return html.Div([
        creer_grille(entetes, lignes, colonnes_fin=["Juil.–août", "Total"]),
        html.Div(className="reperes", children=[html.Span(className="echelle", children=[
            "Peu", html.Span(className="echelle-degrade echelle-degrade--orange"), "Beaucoup"])]),
    ])


def construire_priorites(priorites: pd.DataFrame, frequent: pd.Series | None) -> html.Div:
    """Tableau des priorités et, si utile, une note sur le couple le plus fréquent."""
    enfants: list[Component] = []
    if priorites.empty:
        enfants.append(html.P(
            "Aucun couple zone + événement ne dépasse la tendance de sa zone pour cette sélection "
            f"(ou les effectifs sont sous les seuils : {PREVENTION_MIN_COUPLE} opérations par "
            f"couple, {PREVENTION_MIN_TENDANCE} par zone).", className="etat-vide"))
    else:
        lignes = []
        for rang, ligne in enumerate(priorites.head(PREVENTION_NB_PRIORITES).itertuples(), 1):
            fort = ligne.exces_pct >= 40
            lignes.append(html.Tr([
                html.Td(str(rang), className="discret"),
                html.Td(ligne.departement, className="fort"),
                html.Td(p.EVENEMENTS_EVITABLES[ligne.evenement]),
                html.Td(f"{p.formater_entier(ligne.avant)} → {p.formater_entier(ligne.apres)}",
                        className="nombre"),
                html.Td(p.formater_part(ligne.evolution, signe=True), className="nombre"),
                html.Td(p.formater_part(ligne.tendance, signe=True), className="nombre discret"),
                html.Td(f"+{p.formater_entier(ligne.exces)}", className="nombre fort"),
                html.Td(html.Span(p.formater_part(ligne.exces_pct, signe=True),
                                  className="badge badge--fort" if fort else "badge"),
                        className="nombre"),
                html.Td(p.formater_part(ligne.ete), className="nombre"),
            ]))
        enfants.append(html.Div(className="grille-defilement", children=html.Table(
            className="tableau tableau-priorites", children=[
                html.Thead(html.Tr([
                    html.Th("#"), html.Th("Zone"), html.Th("Événement"),
                    html.Th(f"{PERIODE_AVANT} → {PERIODE_APRES}", className="nombre"),
                    html.Th("Évolution", className="nombre"),
                    html.Th("Tendance de la zone", className="nombre"),
                    html.Th("Opérations en excès", className="nombre"),
                    html.Th("Au-delà de la tendance", className="nombre"),
                    html.Th("Juil.–août", className="nombre"),
                ])),
                html.Tbody(lignes),
            ])))
    if frequent is not None:
        enfants.append(html.P(className="message message--info message-ligne", children=[
            f"{p.EVENEMENTS_EVITABLES[frequent['evenement']]} ({frequent['departement']}) : le "
            f"couple le plus fréquent ({p.formater_entier(frequent['apres'])} opérations sur "
            f"{PERIODE_APRES}), mais il progresse ",
            html.Strong("moins vite"),
            f" que la plaisance de sa zone ({p.formater_part(frequent['evolution'], signe=True)} "
            f"contre {p.formater_part(frequent['tendance'], signe=True)}) : sa priorité est le "
            "volume, pas la tendance.",
        ]))
    return html.Div(enfants)


def construire_fiche(fiche: p.FicheZone | None) -> html.Div | html.P:
    """Fiche d'une zone : volume, rang, répartition, saison, message."""
    if fiche is None:
        return html.P("Aucune zone pour cette sélection.", className="etat-vide")
    total = fiche.total
    nom = "opération évitable" if total == 1 else "opérations évitables"
    phrases = [f"{p.formater_entier(total)} {nom} sur {PERIODE_TOTALE}, "
               f"{_rang(fiche.rang)} zone sur {fiche.nb_zones} dans la sélection."]
    ete_zone, ete_moyen = fiche.ete
    if ete_zone is not None and ete_moyen is not None:
        comparaison = ("plus étalée que" if ete_zone < ete_moyen - 2 else
                       "plus concentrée que" if ete_zone > ete_moyen + 2 else "comparable à")
        phrases.append(f"{p.formater_part(ete_zone)} en juillet–août : une saison {comparaison} "
                       f"la moyenne de la sélection ({p.formater_part(ete_moyen)}).")
    barres = []
    for indice, (nom, nombre) in enumerate(fiche.repartition):
        largeur = nombre / total * 100 if total else 0
        barres.append(html.Div(className="barre-fiche", children=[
            html.Div(className="barre-fiche-libelle",
                     children=[html.Span(nom), html.Strong(p.formater_entier(nombre))]),
            html.Div(className="barre-fiche-fond", children=html.Div(
                className="barre-fiche-valeur",
                style={"width": f"{largeur:.0f}%",
                       "background": COULEURS_EVENEMENTS[indice % len(COULEURS_EVENEMENTS)]})),
        ]))
    return html.Div(className="fiche", children=[
        html.H3(fiche.departement, className="fiche-titre"),
        html.P(" ".join(phrases), className="fiche-texte"),
        html.Div(className="barres-fiche", children=barres),
        html.Div(className="message message--grave", children=[
            html.P("À retenir", className="message-titre"),
            html.P(fiche.message, className="message-texte"),
        ]),
    ])


def alerte_effectif(n: int) -> tuple[str, bool]:
    """Texte et visibilité de l'alerte « sélection réduite »."""
    if n >= SEUIL_SELECTION_REDUITE:
        return "", True
    return (f"Sélection réduite ({p.formater_entier(n)} opération{'s' if n > 1 else ''}) : les "
            "parts et les tendances ne sont calculées qu'au-delà des seuils indiqués ; « — » "
            "signale une valeur non calculable.", False)


def enregistrer_callbacks_prevention(app: Dash) -> None:
    """Interactions de la page Prévention."""
    entrees = [Input("prev-evenement", "value"), Input("prev-embarcation", "value"),
               Input("prev-facade", "value")]

    @app.callback(
        Output("prev-kpi-operations-valeur", "children"),
        Output("prev-kpi-principal-titre", "children"),
        Output("prev-kpi-principal-valeur", "children"),
        Output("prev-kpi-principal-description", "children"),
        Output("prev-kpi-ete-valeur", "children"),
        Output("prev-kpi-hausse-valeur", "children"),
        Output("prev-kpi-hausse-description", "children"),
        Output("prev-calendrier", "children"),
        Output("prev-calendrier-legende", "children"),
        Output("prev-priorites", "children"),
        Output("prev-zone", "options"),
        Output("prev-zone", "value"),
        Output("prev-alerte", "children"),
        Output("prev-alerte", "hidden"),
        *entrees,
        Input("prev-mode", "value"),
        State("prev-zone", "value"),
    )
    def mettre_a_jour_prevention(  # pylint: disable=too-many-locals
        evenement: str, embarcation: str, facade: str, mode: str, zone: str | None
    ) -> tuple[object, ...]:
        filtres = p.FiltresPrevention(evenement=evenement, embarcation=embarcation, facade=facade)
        base = p.filtrer_base(p.charger_operations_plaisance(), filtres)
        selection = p.filtrer_evitables(base, filtres.evenement)
        priorites = p.classer_priorites(base, selection)
        indicateurs = p.calculer_indicateurs(base, filtres, priorites)
        legende = (f"Nombre d'opérations par département et par mois · {PERIODE_TOTALE}"
                   if mode == MODE_VOLUMES else
                   f"Part de chaque mois dans l'année de la zone (%) · {PERIODE_TOTALE} · "
                   f"la colonne « Juil.–août » n'est affichée qu'au-delà de "
                   f"{PREVENTION_MIN_POURCENTAGE} opérations")
        zones = list(selection["departement"].value_counts().index)
        if zone not in zones:
            zone = (priorites.iloc[0]["departement"] if not priorites.empty
                    else zones[0] if zones else None)
        return (
            p.formater_entier(indicateurs.operations),
            indicateurs.principal_libelle, indicateurs.principal_valeur,
            indicateurs.principal_description, indicateurs.ete,
            indicateurs.hausse_valeur, indicateurs.hausse_description,
            construire_calendrier(p.calendrier(selection), mode), legende,
            construire_priorites(priorites, p.couple_le_plus_frequent(base, selection)),
            [{"label": z, "value": z} for z in zones], zone,
            *alerte_effectif(len(selection)),
        )

    @app.callback(Output("prev-fiche", "children"), Input("prev-zone", "value"), *entrees)
    def mettre_a_jour_fiche(
        zone: str | None, evenement: str, embarcation: str, facade: str
    ) -> html.Div | html.P:
        filtres = p.FiltresPrevention(evenement=evenement, embarcation=embarcation, facade=facade)
        base = p.filtrer_base(p.charger_operations_plaisance(), filtres)
        selection = p.filtrer_evitables(base, filtres.evenement)
        if zone is None:
            return construire_fiche(None)
        return construire_fiche(p.detailler_zone(base, selection, zone,
                                                 p.classer_priorites(base, selection)))

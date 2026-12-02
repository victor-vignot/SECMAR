"""Page « Qualité des données » : ce que l'on peut croire, et à partir de quand.

La page ne dépend d'aucun filtre : elle est construite une fois au lancement,
à partir des agrégats de `src.utils.qualite`. Tous les chiffres et toutes les
phrases sont calculés : rien n'est écrit en dur.
"""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html
from dash.development.base_component import Component

from config import ANNEE_MAX, QUALITE_PERIODE_CROSS_DEBUT, QUALITE_SEUIL_POSITION
from src.components.grilles import ECHELLE_BLEUE, creer_case, creer_grille
from src.components.info import creer_bulle_info
from src.components.kpi import creer_carte_indicateur, formater_nombre
from src.components.theme import LAYOUT_GRAPHIQUE
from src.pages.dashboard import creer_pied_page
from src.utils import qualite as q

# Échelle de complétude : 40 % ou moins = case claire, 100 % = bleu port.
COMPLETUDE_PLANCHER = 40.0
COULEURS_SYSTEMES = {q.SECMARWEB: "#1F4E79", q.SEAMIS: "#E3B23C"}
SYMBOLES_STATUTS = {
    "conforme": ("✓", "Conforme"),
    "corrige": ("!", "Corrigé au nettoyage"),
    "anomalie": ("×", "Anomalie"),
    "surveiller": ("!", "À surveiller"),
}


def _pourcent(valeur: float | None, decimales: int = 0) -> str:
    """« 93 % » (virgule décimale) ou « n.c. »."""
    if valeur is None or pd.isna(valeur):
        return "n.c."
    return f"{valeur:.{decimales}f}\u00a0%".replace(".", ",")


def _intensite(valeur: float | None) -> float | None:
    """Position d'une complétude sur l'échelle de couleur ; None = non calculé."""
    if valeur is None or pd.isna(valeur):
        return None
    return (valeur - COMPLETUDE_PLANCHER) / (100 - COMPLETUDE_PLANCHER)


def _message(titre: str, texte: str, ton: str = "info") -> html.Div:
    """Encadré « à retenir », mêmes styles que les onglets du tableau de bord."""
    return html.Div(className=f"message message--{ton}",
                    children=[html.P(titre, className="message-titre"),
                              html.P(texte, className="message-texte")])


def section_indicateurs(agregats: pd.DataFrame, controles: dict[str, int]) -> html.Section:
    """Les quatre dimensions de la qualité, une carte chacune."""
    moyenne = q.completude_moyenne(agregats)
    return html.Section(className="grille-kpi grille-kpi--4", children=[
        creer_carte_indicateur(
            "Complétude", _pourcent(moyenne, 1), "des champs clés sont renseignés", "principal",
            bulle=creer_bulle_info(
                "Définition de la complétude",
                html.P("Moyenne, sur les six champs clés, de la part des opérations où le "
                       "champ est renseigné. La distance à la côte n'est comptée qu'en "
                       "métropole : elle n'est pas calculée outre-mer."))),
        creer_carte_indicateur(
            "Validité", formater_nombre(controles["positions_impossibles"]),
            "positions impossibles retirées : (0, 0) ou à terre", "grave"),
        creer_carte_indicateur(
            "Cohérence", formater_nombre(controles["fin_avant_alerte"]),
            "opérations terminées avant d'avoir été alertées", "alerte"),
        creer_carte_indicateur(
            "Fraîcheur", q.decrire_fraicheur(controles["derniere_periode"]),
            "dernière opération présente dans la base", "secondaire"),
    ])


def reperes_par_annee(par_annee: pd.DataFrame, bascule: int | None) -> list[html.Span]:
    """Repères chiffrés sous la heatmap : position fiable, effet de la bascule."""
    reperes = []
    annees = [int(a) for a in par_annee.columns]
    fiable = q.premiere_annee_position_fiable(par_annee)
    if fiable is not None:
        reperes.append(html.Span(
            f"Position valide : {QUALITE_SEUIL_POSITION} % atteints pour la première fois "
            f"en {fiable}", className="repere"))
    if bascule is not None and bascule - 1 in annees and bascule in annees:
        avant = par_annee.loc["Position valide", bascule - 1]
        apres = par_annee.loc["Position valide", bascule]
        verbe = "retombe" if apres < avant else "passe"
        reperes.append(html.Span(
            f"{bascule}, bascule vers SEAMIS : la position valide {verbe} de "
            f"{_pourcent(avant)} à {_pourcent(apres)}", className="repere repere--alerte"))
    return reperes


def section_par_annee(par_annee: pd.DataFrame, bascule: int | None) -> html.Section:
    """Heatmap champ × année, avec les repères calculés."""
    annees = [int(a) for a in par_annee.columns]
    entetes = [str(a) if a % 5 == 0 or a == bascule else "" for a in annees]
    lignes: list[tuple[str, list[html.Span], list[str]]] = []
    for champ, valeurs in par_annee.iterrows():
        cases = [creer_case(_pourcent(v), _intensite(v), f"{champ}, {a} : {_pourcent(v, 1)}",
                            ECHELLE_BLEUE) for a, v in zip(annees, valeurs, strict=True)]
        lignes.append((str(champ), cases, []))
    reperes = reperes_par_annee(par_annee, bascule)
    return html.Section(className="panneau", children=[
        html.Div(className="entete-section", children=[
            html.H2("Complétude des champs, année par année", className="titre-section"),
            html.P(f"Part des opérations où le champ est renseigné · {annees[0]}–{annees[-1]}",
                   className="legende"),
        ]),
        creer_grille(entetes, lignes, largeur_libelle=150),
        html.Div(className="reperes", children=[
            html.Span(className="echelle", children=[
                f"{COMPLETUDE_PLANCHER:.0f} % ou moins",
                html.Span(className="echelle-degrade echelle-degrade--bleue"), "100 %"]),
            *reperes,
        ]),
    ])


def figure_systemes(par_systeme: pd.DataFrame) -> go.Figure:
    """Barres empilées : opérations par logiciel de saisie et par année."""
    figure = go.Figure()
    for systeme, libelle in q.LIBELLES_SYSTEMES.items():
        figure.add_bar(x=par_systeme.index, y=par_systeme[systeme], name=libelle,
                       marker_color=COULEURS_SYSTEMES[systeme],
                       hovertemplate=f"{libelle}<br>%{{x}} : %{{y:,}} opérations<extra></extra>")
    figure.update_layout(LAYOUT_GRAPHIQUE)
    figure.update_layout(
        barmode="stack", height=300, margin={"l": 10, "r": 10, "t": 10, "b": 10},
        legend={"orientation": "h", "y": -0.15, "x": 0, "traceorder": "normal"},
        xaxis={"dtick": 1, "title": None}, yaxis={"title": None},
    )
    return figure


def premiere_annee_secmarweb(agregats: pd.DataFrame) -> int:
    """Première année enregistrée dans SECMARweb."""
    return int(agregats.loc[agregats["systeme_source"] == q.SECMARWEB, "annee"].min())


def tableau_manquants(manquants: pd.DataFrame) -> html.Table:
    """Champs manquants par logiciel ; un écart d'au moins 5 points est coloré."""
    lignes = []
    for champ, valeurs in manquants.iterrows():
        web, seamis = valeurs["SECMARweb"], valeurs["SEAMIS"]
        classes = ("", "")
        if pd.notna(web) and pd.notna(seamis) and abs(web - seamis) >= 5:
            classes = ("meilleur", "moins-bon") if web < seamis else ("moins-bon", "meilleur")
        lignes.append(html.Tr([
            html.Td(str(champ)),
            html.Td(_pourcent(web, 1), className=f"nombre {classes[0]}"),
            html.Td(_pourcent(seamis, 1), className=f"nombre {classes[1]}"),
        ]))
    return html.Table(className="tableau", children=[
        html.Thead(html.Tr([html.Th("Champ"), html.Th("SECMARweb", className="nombre"),
                            html.Th("SEAMIS", className="nombre")])),
        html.Tbody(lignes),
    ])


def section_bascule(agregats: pd.DataFrame, evenements: pd.DataFrame,
                    par_systeme: pd.DataFrame, bascule: int | None) -> html.Div:
    """Bascule SECMARweb → SEAMIS : volumes, comparaison équitable, catégories perdues."""
    cohabitation = q.annees_cohabitation(par_systeme)
    enfants: list[Component] = [
        html.H2("La bascule SECMARweb → SEAMIS", className="titre-section"),
        html.P(f"Opérations par logiciel de saisie, {par_systeme.index[0]}–{par_systeme.index[-1]}",
               className="legende"),
        dcc.Graph(figure=figure_systemes(par_systeme), config={"displayModeBar": False}),
    ]
    if cohabitation:
        periode = f"{cohabitation[0]}–{cohabitation[-1]}"
        enfants += [
            html.H3(f"Champs manquants pendant la cohabitation ({periode})",
                    className="sous-titre"),
            html.P(f"Comparaison sur les mêmes années seulement : sinon, l'historique de "
                   f"SECMARweb (depuis {premiere_annee_secmarweb(agregats)}) fausserait la "
                   "comparaison. Écart d'au moins 5 points en couleur.", className="legende"),
            tableau_manquants(q.manquants_par_systeme(agregats, cohabitation)),
        ]
    disparues = q.categories_disparues(evenements, bascule)
    if disparues:
        details = " ; ".join(
            f"« {nom} » ({formater_nombre(maximum)} en {annee}, "
            f"{formater_nombre(apres)} en {ANNEE_MAX})"
            for nom, annee, maximum, apres in disparues)
        enfants.append(_message(
            f"{len(disparues)} catégories disparaissent avec SEAMIS",
            f"{details}. Une tendance qui les inclut serait faussée.", "alerte"))
    return html.Div(className="panneau panneau-moitie", children=enfants)


def section_cross(agregats: pd.DataFrame) -> html.Div:
    """Heatmap CROSS en activité × champ, sur une même période récente."""
    tableau = q.completude_par_cross(agregats)
    entetes = ["Position", "Vent", "Mer", "Durée", "Dist. côte", "Départ."]
    lignes: list[tuple[str, list[html.Span], list[str]]] = []
    for cross, valeurs in tableau.iterrows():
        cases = [creer_case(_pourcent(v), _intensite(v), f"{cross}, {champ} : {_pourcent(v, 1)}",
                            ECHELLE_BLEUE) for champ, v in valeurs.items()]
        lignes.append((str(cross), cases, []))
    lecture = ""
    if not tableau.empty:
        minima = tableau.min(axis=1, skipna=True).sort_values(ascending=False)
        meilleurs = list(minima.index[:2])
        moyennes = tableau.mean(axis=0, skipna=True)
        faible = moyennes.idxmin()
        lecture = (f"Lecture : {' et '.join(meilleurs)} renseignent au moins "
                   f"{_pourcent(minima.iloc[min(1, len(minima) - 1)])} de chaque champ ; le champ "
                   f"le moins rempli est « {str(faible).lower()} » ({_pourcent(moyennes[faible])} "
                   "en moyenne).")
    return html.Div(className="panneau panneau-moitie", children=[
        html.H2("Complétude par CROSS", className="titre-section"),
        html.P(f"CROSS en activité, {QUALITE_PERIODE_CROSS_DEBUT}–{ANNEE_MAX} : même période "
               "pour tous, pour une comparaison équitable. « n.c. » : distance non calculée "
               "outre-mer.", className="legende"),
        creer_grille(entetes, lignes, largeur_libelle=140, largeur_min=520),
        html.P(lecture, className="legende") if lecture else None,
    ])


def section_controles(agregats: pd.DataFrame, controles: dict[str, int]) -> html.Section:
    """Liste des contrôles de cohérence, chacun avec son statut."""
    lignes = []
    for controle in q.construire_controles(agregats, controles):
        symbole, libelle = SYMBOLES_STATUTS[controle.statut]
        aria: dict[str, Any] = {"aria-label": libelle}
        lignes.append(html.Div(className="controle", children=[
            html.Span(symbole, className=f"pastille pastille--{controle.statut}",
                      title=libelle, **aria),
            html.Div([html.P(controle.titre, className="controle-titre"),
                      html.P(controle.detail, className="legende")]),
            html.Span(formater_nombre(controle.nombre), className="controle-nombre"),
        ]))
    return html.Section(className="panneau", children=[
        html.H2("Contrôles de cohérence", className="titre-section"), *lignes])


def section_lecture(par_annee: pd.DataFrame, bascule: int | None) -> html.Section:
    """Précautions de lecture, chiffrées à partir des données."""
    messages = []
    fiable = q.premiere_annee_position_fiable(par_annee)
    if fiable is not None and fiable > int(par_annee.columns[0]):
        avant = par_annee.loc["Position valide", [a for a in par_annee.columns if a < fiable]]
        messages.append(_message(
            f"Avant {fiable}, prudence sur les cartes",
            f"Jusqu'à {_pourcent(100 - avant.min())} des opérations d'une année n'ont pas de "
            "position exploitable : les cartes anciennes sous-représentent certaines zones."))
    if bascule is not None:
        messages.append(_message(
            f"Autour de {bascule}, vérifier le logiciel",
            "Les deux logiciels ne remplissent pas les mêmes champs et n'ont pas les mêmes "
            "catégories : une rupture de tendance peut venir du changement de logiciel.", "alerte"))
    messages.append(_message(
        "Distance à la côte : métropole seulement",
        "Elle est aberrante pour plusieurs territoires d'outre-mer ; elle n'y est donc pas "
        "calculée.", "grave"))
    return html.Section(className="panneau", children=[
        html.H2("Comment lire ces données", className="titre-section"),
        html.Div(className="messages", children=messages),
    ])


def creer_page_qualite() -> html.Div:
    """Construit la page complète (une fois, au lancement)."""
    agregats, evenements, controles = q.charger_donnees_qualite()
    par_annee = q.completude_par_annee(agregats)
    par_systeme = q.operations_par_systeme(agregats, debut=ANNEE_MAX - 10)
    bascule = q.annee_bascule(par_systeme)
    return html.Div(className="contenu-page", children=[
        html.Section(className="intro-page", children=[
            html.H2("Qualité des données", className="titre-page"),
            html.P(f"Ce que l'on peut croire, et à partir de quand. Quatre contrôles sur les "
                   f"{formater_nombre(agregats['n'].sum())} opérations de la base : complétude, "
                   "validité, cohérence et fraîcheur.", className="chapeau"),
        ]),
        section_indicateurs(agregats, controles),
        section_par_annee(par_annee, bascule),
        html.Div(className="rangee-panneaux", children=[
            section_bascule(agregats, evenements, par_systeme, bascule),
            section_cross(agregats),
        ]),
        section_controles(agregats, controles),
        section_lecture(par_annee, bascule),
        creer_pied_page(),
    ])

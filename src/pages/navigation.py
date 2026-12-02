"""En-tête commun et navigation entre les trois pages de l'application.

Les trois pages sont construites au lancement et seulement masquées ou
affichées selon l'adresse : leurs callbacks restent valides, et passer d'une
page à l'autre est instantané.
"""

from dataclasses import dataclass
from typing import Any

from dash import Dash, Input, Output, dcc, html


@dataclass(frozen=True)
class Page:
    """Une page : son adresse, son libellé dans la navigation, son conteneur."""

    chemin: str
    libelle: str
    identifiant: str


ARIA_NAVIGATION: dict[str, Any] = {"aria-label": "Pages"}

PAGES = [
    Page("/", "Tableau de bord", "page-tableau"),
    Page("/qualite", "Qualité des données", "page-qualite"),
    Page("/prevention", "Prévention", "page-prevention"),
]


def page_active(chemin: str | None) -> Page:
    """Page correspondant à l'adresse ; le tableau de bord par défaut."""
    chemin_normalise = (chemin or "/").rstrip("/") or "/"
    return next((page for page in PAGES if page.chemin == chemin_normalise), PAGES[0])


def creer_entete_navigation() -> html.Header:
    """Bandeau de l'application avec les liens vers les trois pages."""
    # Import local : la page du tableau de bord lit la base à son import.
    from src.pages.dashboard import creer_entete  # pylint: disable=import-outside-toplevel

    return creer_entete(html.Nav(
        className="navigation", **ARIA_NAVIGATION,
        children=[
            dcc.Link(page.libelle, href=page.chemin, id=f"lien-{page.identifiant}",
                     className="lien-navigation")
            for page in PAGES
        ],
    ))


def enregistrer_callbacks_navigation(app: Dash) -> None:
    """Affiche la page demandée et met en évidence son lien."""

    @app.callback(
        *(Output(page.identifiant, "hidden") for page in PAGES),
        *(Output(f"lien-{page.identifiant}", "className") for page in PAGES),
        Input("url", "pathname"),
    )
    def afficher_page(chemin: str | None) -> tuple[object, ...]:
        active = page_active(chemin)
        masquees = tuple(page != active for page in PAGES)
        classes = tuple("lien-navigation lien-navigation--actif" if page == active
                        else "lien-navigation" for page in PAGES)
        return masquees + classes

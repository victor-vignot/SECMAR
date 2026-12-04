"""Bulle d'information « i » : un terme suivi de sa définition dépliable.

Construite avec <details>/<summary> : accessible au clavier et sans callback.
"""

from typing import Any

from dash import html
from dash.development.base_component import Component


def creer_bulle_info(libelle_accessible: str, *contenu: Component) -> html.Details:
    """Bouton « i » qui déplie une définition (fermé par défaut)."""
    aria: dict[str, Any] = {"aria-label": libelle_accessible}
    return html.Details(
        className="bulle-info",
        children=[
            html.Summary("i", className="bulle-info-bouton", title=libelle_accessible,
                         **aria),
            html.Div(className="bulle-info-contenu", role="note", children=list(contenu)),
        ],
    )


def creer_titre_avec_info(titre: Component, bulle: html.Details) -> html.Div:
    """Aligne un titre (ou un libellé) et sa bulle « i »."""
    return html.Div(className="titre-avec-info", children=[titre, bulle])

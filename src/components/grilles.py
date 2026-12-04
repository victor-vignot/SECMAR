"""Grilles colorées (cartes de chaleur) construites en HTML.

Chaque case affiche sa valeur et sa couleur suit une échelle continue. En HTML
plutôt qu'en Plotly : valeurs lisibles dans chaque case, rendu léger, et
infobulle native (`title`) au survol.
"""

import math
from collections.abc import Sequence

from dash import html

# Échelles : (couleur claire, couleur foncée) en RVB.
ECHELLE_BLEUE = ((242, 245, 248), (31, 78, 121))
ECHELLE_ORANGE = ((251, 243, 236), (156, 58, 38))
# Au-delà de cette intensité (0 à 1), le texte passe en blanc pour rester lisible.
SEUIL_TEXTE_BLANC = 0.55


def couleur(intensite: float, echelle: tuple[tuple[int, int, int], tuple[int, int, int]]) -> str:
    """Couleur interpolée pour une intensité entre 0 et 1 (bornée)."""
    t = 0.0 if math.isnan(intensite) else min(1.0, max(0.0, intensite))
    clair, fonce = echelle
    rouge, vert, bleu = (round(a + (b - a) * t) for a, b in zip(clair, fonce, strict=True))
    return f"rgb({rouge}, {vert}, {bleu})"


def creer_case(texte: str, intensite: float | None, infobulle: str,
               echelle: tuple[tuple[int, int, int], tuple[int, int, int]]) -> html.Span:
    """Une case colorée ; `intensite=None` donne une case hachurée « non calculé »."""
    if intensite is None:
        return html.Span(texte, title=infobulle, className="case case--vide")
    t = min(1.0, max(0.0, intensite))
    return html.Span(
        texte, title=infobulle, className="case",
        style={"background": couleur(t, echelle),
               "color": "#FFFFFF" if t >= SEUIL_TEXTE_BLANC else "#1E2A33"},
    )


def creer_grille(
    entetes: Sequence[str],
    lignes: Sequence[tuple[str, Sequence[html.Span], Sequence[str]]],
    colonnes_fin: Sequence[str] = (),
    largeur_libelle: int = 150,
    largeur_min: int = 760,
) -> html.Div:
    """Grille : une ligne d'en-têtes, puis pour chaque ligne un libellé, ses cases
    et des valeurs de fin (totaux) alignées à droite."""
    gabarit = (f"{largeur_libelle}px repeat({len(entetes)}, minmax(0, 1fr))"
               + "".join(" 76px" for _ in colonnes_fin))
    style = {"gridTemplateColumns": gabarit}
    rangees = [html.Div(
        className="grille-ligne grille-entetes", style=style,
        children=[html.Span(""), *(html.Span(e) for e in entetes),
                  *(html.Span(c, className="grille-fin") for c in colonnes_fin)],
    )]
    for libelle, cases, fins in lignes:
        rangees.append(html.Div(
            className="grille-ligne", style=style,
            children=[html.Span(libelle, className="grille-libelle"), *cases,
                      *(html.Span(f, className="grille-fin") for f in fins)],
        ))
    return html.Div(className="grille-defilement",
                    children=html.Div(className="grille", children=rangees,
                                      style={"minWidth": f"{largeur_min}px"}))

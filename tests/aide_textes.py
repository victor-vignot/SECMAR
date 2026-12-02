"""Outils de test : textes affichés par un arbre de composants Dash."""

import re

from dash.development.base_component import Component

# Motifs interdits dans un texte affiché : valeurs non calculables mal formatées.
TEXTES_ABSURDES = re.compile(r"\b(nan|NaN|inf|None|NaT)\b|<NA>")


def textes(composant: object) -> list[str]:
    """Tous les textes d'un arbre de composants Dash (enfants et infobulles)."""
    if composant is None:
        return []
    if isinstance(composant, str | int | float):
        return [str(composant)]
    if isinstance(composant, list | tuple):
        return [t for enfant in composant for t in textes(enfant)]
    if isinstance(composant, Component):
        resultat = textes(getattr(composant, "children", None))
        titre = getattr(composant, "title", None)
        return resultat + ([str(titre)] if titre else [])
    return [str(composant)]

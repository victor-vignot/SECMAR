"""Composant réutilisable pour afficher un indicateur clé (KPI).

L'apparence (couleurs, tailles) est définie dans `assets/style.css` : le
paramètre `ton` choisit la classe CSS de la valeur.
"""

from typing import Any

from dash import html

# Tons disponibles, chacun associé à une classe CSS `kpi-valeur--<ton>`.
TONS = ("principal", "secondaire", "alerte", "grave")


def creer_carte_kpi(titre: str, identifiant: str, description: str, ton: str) -> html.Div:
    """Crée une carte KPI : titre, valeur (mise à jour par callback), description."""
    if ton not in TONS:
        raise ValueError(f"Ton inconnu : {ton!r} (attendu : {', '.join(TONS)})")
    return html.Div(
        className=f"kpi kpi--{ton}",
        children=[
            html.P(titre, className="kpi-titre"),
            html.P("—", id=identifiant, className=f"kpi-valeur kpi-valeur--{ton}"),
            html.P(description, className="kpi-description"),
        ],
    )


def formater_nombre(valeur: float | None) -> str:
    """Formate un total avec une espace comme séparateur de milliers."""
    if valeur is None:
        return "N/D"
    return f"{valeur:,.0f}".replace(",", " ")


def formater_duree(heures: float | None) -> str:
    """Formate une durée en heures sous la forme « 1 h 45 min »."""
    if heures is None:
        return "N/D"
    total_minutes = round(heures * 60)
    nombre_heures, minutes = divmod(total_minutes, 60)
    return f"{nombre_heures} h {minutes:02d} min"


def creer_carte_indicateur(
    titre: str,
    valeur: str,
    description: str,
    ton: str,
    identifiant: str | None = None,
    bulle: html.Details | None = None,
) -> html.Div:
    """Carte KPI dont la valeur est connue à la construction (ou mise à jour par callback).

    Avec un `identifiant`, le titre, la valeur et la description reçoivent les
    id `<identifiant>-titre`, `-valeur` et `-description`.
    """
    if ton not in TONS:
        raise ValueError(f"Ton inconnu : {ton!r} (attendu : {', '.join(TONS)})")

    def ident(suffixe: str) -> dict[str, Any]:
        return {"id": f"{identifiant}-{suffixe}"} if identifiant else {}

    titre_p = html.P(titre, className="kpi-titre", **ident("titre"))
    entete = html.Div([titre_p, bulle], className="titre-avec-info") if bulle else titre_p
    return html.Div(
        className=f"kpi kpi--{ton}",
        children=[
            entete,
            html.P(valeur, className=f"kpi-valeur kpi-valeur--{ton}", **ident("valeur")),
            html.P(description, className="kpi-description", **ident("description")),
        ],
    )

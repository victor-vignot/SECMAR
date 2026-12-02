"""Tests de la page Qualité des données : calculs sur des agrégats fictifs et page réelle."""

import pandas as pd
import pytest

from src.utils import qualite as q
from src.utils.database import base_est_prete
from tests.aide_textes import TEXTES_ABSURDES, textes


def agregat(annee: int, cross: str, metro: int, systeme: str, n: int, **renseignes: int
            ) -> dict[str, object]:
    """Une ligne d'agrégat ; les champs non précisés sont tous renseignés."""
    ligne: dict[str, object] = {"annee": annee, "cross": cross, "est_metropolitain": metro,
                                "systeme_source": systeme, "n": n, "imprecis": 0}
    for colonne in q.CHAMPS.values():
        ligne[colonne] = renseignes.get(colonne, n)
    return ligne


@pytest.fixture(name="agregats")
def fixture_agregats() -> pd.DataFrame:
    """Deux CROSS, une bascule de logiciel en 2021, l'outre-mer sans distance."""
    lignes = [
        agregat(2019, "Étel", 1, q.SECMARWEB, 900, position=880),
        agregat(2019, "Étel", 1, q.SEAMIS, 600, position=480),
        agregat(2020, "Étel", 1, q.SECMARWEB, 800, position=780),
        agregat(2020, "Étel", 1, q.SEAMIS, 700, position=560),
        agregat(2021, "Étel", 1, q.SEAMIS, 1500, position=1200),
        agregat(2021, "Étel", 1, q.SECMARWEB, 100),
        agregat(2025, "Étel", 1, q.SEAMIS, 1000),
        agregat(2025, "Polynésie", 0, q.SEAMIS, 200, distance=0),
    ]
    return pd.DataFrame(lignes)


def test_distance_comptee_en_metropole_seulement(agregats: pd.DataFrame) -> None:
    """L'outre-mer, sans distance calculée, ne fait pas baisser la complétude."""
    assert q.completude_globale(agregats)["Distance à la côte"] == pytest.approx(100)


def test_bascule_et_cohabitation(agregats: pd.DataFrame) -> None:
    """Bascule = première année où SEAMIS domine ; cohabitation = deux logiciels fournis."""
    par_systeme = q.operations_par_systeme(agregats, 2019, 2025)
    assert q.annee_bascule(par_systeme) == 2021
    assert q.annees_cohabitation(par_systeme, minimum=500) == [2019, 2020]


def test_comparaison_sur_les_memes_annees(agregats: pd.DataFrame) -> None:
    """Positions manquantes de chaque logiciel, sur 2019–2020 seulement."""
    manquants = q.manquants_par_systeme(agregats, [2019, 2020])
    assert manquants.loc["Position valide", "SECMARweb"] == pytest.approx(40 / 1700 * 100)
    assert manquants.loc["Position valide", "SEAMIS"] == pytest.approx(260 / 1300 * 100)


def test_cross_compares_sur_la_meme_periode(agregats: pd.DataFrame) -> None:
    """Seuls les CROSS en activité ; la distance outre-mer est « non calculée »."""
    tableau = q.completude_par_cross(agregats, debut=2019, fin=2025)
    assert set(tableau.index) == {"Étel", "Polynésie"}
    assert pd.isna(tableau.loc["Polynésie", "Distance à la côte"])


def test_categories_disparues() -> None:
    """Une catégorie fréquente avant la bascule et absente ensuite est repérée."""
    evenements = pd.DataFrame({
        "annee": [2019, 2020, 2025, 2019, 2025],
        "evenement": ["Dérive", "Dérive", "Dérive", "Échouement", "Échouement"],
        "systeme_source": [q.SECMARWEB] * 5,
        "n": [250, 120, 0, 300, 280],
    })
    assert q.categories_disparues(evenements, bascule=2021, fin=2025) == [("Dérive", 2019, 250, 0)]
    assert q.categories_disparues(evenements, bascule=None) == []


def test_fraicheur() -> None:
    """Mois et année lisibles ; « N/D » si la valeur est incohérente."""
    assert q.decrire_fraicheur(202607) == "Juillet 2026"
    assert q.decrire_fraicheur(0) == "N/D"


@pytest.mark.skipif(not base_est_prete(), reason="base non construite")
def test_page_qualite_sans_valeur_absurde() -> None:
    """La page réelle se construit et n'affiche aucune valeur non calculable."""
    from src.pages.qualite import creer_page_qualite  # pylint: disable=import-outside-toplevel

    for texte in textes(creer_page_qualite()):
        assert not TEXTES_ABSURDES.search(texte), texte

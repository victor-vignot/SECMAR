"""Tests de la page : registre des onglets, construction du contenu, callbacks."""

import pandas as pd
import pytest
from dash import html

from src.components.carte import MODE_EVENEMENT, MODE_FAMILLE
from src.pages.dashboard import construire_onglet
from src.pages.onglets import ONGLETS, ONGLETS_PAR_IDENTIFIANT, Onglet
from src.utils.database import base_est_prete
from src.utils.familles import FAMILLE_INCONNUE


def test_six_onglets_aux_identifiants_uniques() -> None:
    """Six onglets, chacun avec un identifiant unique et une question."""
    assert len(ONGLETS) == 6
    assert len(ONGLETS_PAR_IDENTIFIANT) == len(ONGLETS)
    assert all(onglet.question.endswith("?") for onglet in ONGLETS)


@pytest.mark.parametrize("onglet", ONGLETS, ids=lambda o: o.identifiant)
def test_construction_de_chaque_onglet(onglet: Onglet, echantillon: pd.DataFrame) -> None:
    """Chaque onglet se construit sans erreur et commence par sa question."""
    contenu = construire_onglet(onglet, echantillon)
    assert isinstance(contenu[0], html.P)
    assert contenu[0].children == onglet.question


@pytest.mark.skipif(not base_est_prete(), reason="base non construite")
def test_application_complete() -> None:
    """L'application se crée et les trois callbacks du tableau de bord répondent aux filtres."""
    from main import creer_application  # pylint: disable=import-outside-toplevel

    app = creer_application()
    callbacks = {c["callback"].__wrapped__.__name__: c["callback"].__wrapped__
                 for c in app.callback_map.values()}
    filtres = ([2015, 2020], [6, 8], "toutes", "toutes", "metropole")
    assert callbacks["mettre_a_jour_indicateurs"](*filtres)[0] != "N/D"
    for mode in (MODE_FAMILLE, MODE_EVENEMENT):
        carte, note = callbacks["mettre_a_jour_carte"](mode, *filtres)
        assert carte.data and note
    for onglet in ONGLETS:
        assert callbacks["afficher_onglet"](onglet.identifiant, *filtres)


def test_onglet_sans_non_renseigne(echantillon: pd.DataFrame) -> None:
    """Les opérations « Non renseigné » sont écartées des analyses, et c'est signalé."""
    donnees = echantillon.astype({"famille": str})
    donnees.loc[:49, "famille"] = FAMILLE_INCONNUE
    contenu = construire_onglet(ONGLETS[0], donnees)
    assert contenu[-1].children.startswith("50 opérations sans type d'événement")

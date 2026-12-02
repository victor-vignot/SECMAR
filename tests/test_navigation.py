"""Tests de la navigation entre les pages."""

import pytest

from src.pages.navigation import PAGES, page_active


@pytest.mark.parametrize(
    ("chemin", "attendue"),
    [("/", "page-tableau"), (None, "page-tableau"), ("/qualite", "page-qualite"),
     ("/qualite/", "page-qualite"), ("/prevention", "page-prevention"),
     ("/inconnue", "page-tableau")],
)
def test_page_active(chemin: str | None, attendue: str) -> None:
    """Chaque adresse mène à sa page ; une adresse inconnue au tableau de bord."""
    assert page_active(chemin).identifiant == attendue


def test_trois_pages_uniques() -> None:
    """Trois pages aux adresses et identifiants distincts."""
    assert len({page.chemin for page in PAGES}) == len({page.identifiant for page in PAGES}) == 3

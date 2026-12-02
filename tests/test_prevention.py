"""Tests de la page Prévention : calculs, garde-fous et toutes les combinaisons de filtres."""

import itertools
import math
import re

import pandas as pd
import pytest
from dash.development.base_component import Component

from config import PREVENTION_APRES, PREVENTION_AVANT, VALEUR_TOUTES, ZONES
from src.pages import prevention as page
from src.utils import prevention as p
from src.utils.database import base_est_prete
from tests.aide_textes import TEXTES_ABSURDES, textes


def classe(composant: Component) -> str:
    """Classe CSS d'un composant Dash."""
    return str(composant.to_plotly_json()["props"].get("className"))


def operations_fictives(lignes: list[tuple[str, str, int, int, str]]) -> pd.DataFrame:
    """Opérations (département, événement, année, mois, façade), toutes de plaisance à moteur."""
    operations = pd.DataFrame(lignes, columns=["departement", "evenement", "annee", "mois", "zone"])
    operations.insert(0, "operation_id", range(len(operations)))
    embarcations = pd.DataFrame({"operation_id": operations["operation_id"], "plaisance_moteur": 1,
                                 "plaisance_voile": 0, "plaisance": 1, "loisir": 0})
    return p.joindre_embarcations(operations, embarcations)


def repeter(n: int, departement: str, evenement: str, annee: int,
            mois: int = 7, zone: str = "Atlantique") -> list[tuple[str, str, int, int, str]]:
    """`n` opérations identiques."""
    return [(departement, evenement, annee, mois, zone)] * n


AVARIE, MOUILLAGE, BAIGNADE = "Avarie du système de propulsion", "Rupture de mouillage", "Baignade"
AVANT, APRES = PREVENTION_AVANT[0], PREVENTION_APRES[0]


def test_filtres_inconnus_refuses() -> None:
    """Une valeur hors liste ne peut pas atteindre les calculs."""
    with pytest.raises(ValueError):
        p.FiltresPrevention(evenement="Baignade")
    with pytest.raises(ValueError):
        p.FiltresPrevention(facade="Pacifique")
    with pytest.raises(ValueError):
        p.FiltresPrevention(embarcation="sous-marin")


def test_exces_par_rapport_a_la_tendance_de_la_zone() -> None:
    """Zone ×2 : l'événement qui double n'est pas en excès, celui qui triple l'est."""
    lignes = (repeter(100, "Var", AVARIE, AVANT) + repeter(200, "Var", AVARIE, APRES)
              + repeter(100, "Var", MOUILLAGE, AVANT) + repeter(300, "Var", MOUILLAGE, APRES)
              + repeter(100, "Var", BAIGNADE, AVANT) + repeter(100, "Var", BAIGNADE, APRES))
    base = operations_fictives(lignes)
    priorites = p.classer_priorites(base, p.filtrer_evitables(base))
    # Tendance de la zone : 300 → 600 opérations (tous événements), soit ×2.
    assert list(priorites["evenement"]) == [MOUILLAGE]
    ligne = priorites.iloc[0]
    assert ligne["tendance"] == pytest.approx(100)
    assert ligne["exces"] == pytest.approx(100)        # 300 observées − 200 attendues
    assert ligne["exces_pct"] == pytest.approx(50)


def test_seuils_appliques() -> None:
    """Sous les effectifs minimaux : ni tendance, ni classement, ni part."""
    base = operations_fictives(repeter(10, "Var", MOUILLAGE, AVANT)
                               + repeter(40, "Var", MOUILLAGE, APRES))
    selection = p.filtrer_evitables(base)
    assert p.classer_priorites(base, selection).empty
    assert p.tendances_zones(base).empty
    assert p.part(5, 10) is None
    assert p.formater_part(None) == "—"


def test_selection_vide() -> None:
    """Une sélection vide donne des tableaux vides et des indicateurs neutres."""
    base = operations_fictives(repeter(300, "Var", AVARIE, AVANT))
    vide = base[base["departement"] == "Nulle part"]
    assert p.calendrier(vide).empty
    assert p.classer_priorites(vide, vide).empty
    assert p.couple_le_plus_frequent(vide, vide) is None
    priorites = p.classer_priorites(vide, vide)
    indicateurs = p.calculer_indicateurs(vide, p.FiltresPrevention(), priorites)
    assert indicateurs.operations == 0
    assert indicateurs.principal_valeur == "—" and indicateurs.ete == "—"
    assert classe(page.construire_fiche(None)) == "etat-vide"
    calendrier = page.construire_calendrier(p.calendrier(vide), page.MODE_VOLUMES)
    assert classe(calendrier) == "etat-vide"


def test_couple_frequent_mais_moins_rapide() -> None:
    """Le couple le plus fréquent est signalé s'il progresse moins vite que sa zone."""
    lignes = (repeter(400, "Var", AVARIE, AVANT) + repeter(440, "Var", AVARIE, APRES)
              + repeter(100, "Var", BAIGNADE, AVANT) + repeter(400, "Var", BAIGNADE, APRES))
    base = operations_fictives(lignes)
    frequent = p.couple_le_plus_frequent(base, p.filtrer_evitables(base))
    assert frequent is not None
    assert frequent["evolution"] == pytest.approx(10)
    assert frequent["tendance"] == pytest.approx(68, abs=0.1)


@pytest.mark.skipif(not base_est_prete(), reason="base non construite")
@pytest.mark.parametrize(
    ("evenement", "embarcation", "facade"),
    list(itertools.product([VALEUR_TOUTES, *p.EVENEMENTS_EVITABLES], list(p.EMBARCATIONS),
                           [VALEUR_TOUTES, *ZONES.values()])),
)
def test_aucun_resultat_absurde(evenement: str, embarcation: str, facade: str) -> None:
    """Toutes les combinaisons de filtres, tous les modes et toutes les fiches zone :
    aucun texte « nan », aucun nombre négatif ou impossible."""
    filtres = p.FiltresPrevention(evenement=evenement, embarcation=embarcation, facade=facade)
    base = p.filtrer_base(p.charger_operations_plaisance(), filtres)
    selection = p.filtrer_evitables(base, filtres.evenement)
    priorites = p.classer_priorites(base, selection)

    # Classement : excès strictement positifs, triés, valeurs finies, parts dans [0, 100].
    assert (priorites["exces"] >= 1).all()
    assert (priorites["exces_pct"] >= p.PREVENTION_EXCES_MIN_PCT).all()
    assert priorites["exces"].is_monotonic_decreasing
    assert (priorites["avant"] >= p.PREVENTION_MIN_COUPLE).all()
    numeriques = priorites[["evolution", "tendance", "attendu", "exces", "exces_pct"]]
    assert all(math.isfinite(v) for v in numeriques.to_numpy().ravel())
    assert all(v is None or 0 <= v <= 100 for v in priorites["ete"])

    # Calendrier : effectifs positifs, total cohérent avec la sélection.
    tableau = p.calendrier(selection)
    assert (tableau.to_numpy() >= 0).all()
    assert tableau.to_numpy().sum() <= len(selection)

    indicateurs = p.calculer_indicateurs(base, filtres, priorites)
    assert indicateurs.operations == len(selection)

    rendus: list[object] = [
        indicateurs.principal_valeur, indicateurs.principal_description, indicateurs.ete,
        indicateurs.hausse_valeur, indicateurs.hausse_description,
        page.construire_calendrier(tableau, page.MODE_VOLUMES),
        page.construire_calendrier(tableau, page.MODE_PARTS),
        page.alerte_effectif(len(selection))[0],
        page.construire_priorites(priorites, p.couple_le_plus_frequent(base, selection)),
    ]
    for zone in selection["departement"].unique():
        fiche = p.detailler_zone(base, selection, zone, priorites)
        assert fiche is not None and fiche.total > 0
        assert sum(n for _, n in fiche.repartition) == fiche.total
        assert 1 <= fiche.rang <= fiche.nb_zones
        rendus.append(page.construire_fiche(fiche))
    for texte in textes(rendus):
        assert not TEXTES_ABSURDES.search(texte), texte
        assert not re.search(r"[−+]0\s%", texte), texte


def test_parts_masquees_pour_les_petites_zones() -> None:
    """Une zone d'une seule opération n'affiche pas « 100 » en mode part, mais « — »."""
    base = operations_fictives(repeter(1, "Somme", AVARIE, APRES, mois=6)
                               + repeter(40, "Var", AVARIE, APRES, mois=8))
    rendu = textes(page.construire_calendrier(p.calendrier(p.filtrer_evitables(base)),
                                              page.MODE_PARTS))
    assert "100" in rendu          # le Var (40 opérations, toutes en août)
    assert rendu.count("100") == 1  # mais pas la Somme
    assert "—" in rendu


def test_alerte_selection_reduite() -> None:
    """L'alerte apparaît sous le seuil, accordée au singulier."""
    assert page.alerte_effectif(500) == ("", True)
    texte, masquee = page.alerte_effectif(1)
    assert not masquee and "(1 opération)" in texte

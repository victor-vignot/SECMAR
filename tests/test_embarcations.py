"""Tests du résumé des types d'embarcation."""

import pandas as pd

from src.utils.embarcations import resumer_flotteurs


def test_resume_des_flotteurs() -> None:
    """Une ligne par opération de plaisance ou de loisir, indicateurs combinés."""
    flotteurs = pd.DataFrame({
        "operation_id": [1, 1, 2, 3, 4],
        "type_flotteur": ["Plaisance à voile", "Annexe", "Kitesurf", "Pêche",
                          "Plaisance à moteur < 8m"],
        "categorie_flotteur": ["Plaisance", "Plaisance", "Loisir nautique", "Pêche", "Plaisance"],
    })
    resume = resumer_flotteurs(flotteurs).set_index("operation_id")
    assert list(resume.index) == [1, 2, 4]  # la pêche est écartée
    assert resume.loc[1, "plaisance_voile"] == 1 and resume.loc[1, "plaisance_moteur"] == 0
    assert resume.loc[2, "loisir"] == 1 and resume.loc[2, "plaisance"] == 0
    assert resume.loc[4, "plaisance_moteur"] == 1

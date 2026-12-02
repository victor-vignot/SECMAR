"""Types d'embarcation par opération (plaisance et loisirs nautiques).

Le fichier des flotteurs de data.gouv.fr décrit chaque embarcation impliquée
dans une opération. La page Prévention n'en garde qu'un résumé : pour chaque
opération, quatre indicateurs (plaisance à moteur, à voile, autre plaisance,
loisir nautique). Ce résumé est versionné dans `data/embarcations.csv.xz`
(la base archivée ne contient pas les flotteurs).

Reconstruction : `uv run python -m src.utils.embarcations`
(lit `data/raw/flotteurs.csv`, téléchargé par `src.utils.get_data`).
"""

from functools import lru_cache
from pathlib import Path

import pandas as pd

from config import CSV_PATHS, EMBARCATIONS_PATH

# Catégories de la source (colonne `categorie_flotteur`).
CATEGORIE_PLAISANCE = "Plaisance"
CATEGORIE_LOISIR = "Loisir nautique"
TYPE_VOILE = "Plaisance à voile"

# Colonnes du résumé, une par famille d'embarcation.
COLONNES_EMBARCATIONS = ["plaisance_moteur", "plaisance_voile", "plaisance", "loisir"]


def resumer_flotteurs(flotteurs: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par opération de plaisance ou de loisir nautique, quatre indicateurs (0/1).

    `plaisance` vaut 1 pour toute embarcation de plaisance (moteur, voile,
    annexe…) ; `plaisance_moteur` et `plaisance_voile` en sont deux sous-ensembles.
    Une opération peut impliquer plusieurs embarcations : chaque indicateur vaut
    1 si au moins une embarcation correspond.
    """
    categorie = flotteurs["categorie_flotteur"]
    type_flotteur = flotteurs["type_flotteur"].fillna("")
    est_plaisance = categorie.eq(CATEGORIE_PLAISANCE)
    indicateurs = pd.DataFrame({
        "operation_id": flotteurs["operation_id"],
        "plaisance_moteur": est_plaisance & type_flotteur.str.contains("moteur", case=False),
        "plaisance_voile": est_plaisance & type_flotteur.eq(TYPE_VOILE),
        "plaisance": est_plaisance,
        "loisir": categorie.eq(CATEGORIE_LOISIR),
    })
    resume = indicateurs.groupby("operation_id", as_index=False)[COLONNES_EMBARCATIONS].max()
    resume = resume[resume[["plaisance", "loisir"]].any(axis=1)]
    return resume.astype(dict.fromkeys(COLONNES_EMBARCATIONS, "int8")).reset_index(drop=True)


@lru_cache(maxsize=2)
def charger_embarcations(chemin: Path = EMBARCATIONS_PATH) -> pd.DataFrame:
    """Lit le résumé versionné ; tableau vide (mêmes colonnes) s'il est absent."""
    if not chemin.is_file():
        return pd.DataFrame(columns=["operation_id", *COLONNES_EMBARCATIONS], dtype="int64")
    return pd.read_csv(chemin, dtype=dict.fromkeys(COLONNES_EMBARCATIONS, "int8"))


def main() -> None:
    """Reconstruit `data/embarcations.csv.xz` à partir du CSV des flotteurs."""
    source = CSV_PATHS["flotteurs"]
    if not source.is_file():
        raise SystemExit(f"{source} absent : lancer d'abord `uv run python -m src.utils.get_data`")
    flotteurs = pd.read_csv(
        source, usecols=["operation_id", "type_flotteur", "categorie_flotteur"]
    )
    resume = resumer_flotteurs(flotteurs)
    resume.to_csv(EMBARCATIONS_PATH, index=False, compression="xz")
    print(f"{len(resume)} opérations de plaisance ou de loisir → {EMBARCATIONS_PATH.name}")


if __name__ == "__main__":
    main()

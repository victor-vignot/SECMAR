"""Calculs de la page « Priorités de prévention ».

Périmètre : opérations de plaisance et de loisirs nautiques en métropole, sur
les dix dernières années complètes, avec un département renseigné.

Garde-fous contre les résultats absurdes, quels que soient les filtres :
- une part (%) n'est calculée qu'au-delà de `PREVENTION_MIN_POURCENTAGE` opérations ;
- une tendance de zone n'est calculée qu'au-delà de `PREVENTION_MIN_TENDANCE`
  opérations de plaisance sur la première période ;
- un couple zone + événement n'est classé qu'au-delà de `PREVENTION_MIN_COUPLE`
  opérations sur la première période, et seulement s'il dépasse la tendance ;
- une sélection vide renvoie des tableaux vides, que la page signale.
"""

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from config import (
    PREVENTION_APRES,
    PREVENTION_AVANT,
    PREVENTION_EXCES_MIN_PCT,
    PREVENTION_MIN_COUPLE,
    PREVENTION_MIN_POURCENTAGE,
    PREVENTION_MIN_TENDANCE,
    PREVENTION_NB_DEPARTEMENTS,
    TABLE_CLEANED,
    VALEUR_TOUTES,
    ZONES,
)
from src.utils.database import creer_moteur
from src.utils.embarcations import charger_embarcations

# Événements évitables par une meilleure préparation : libellé source → libellé court.
EVENEMENTS_EVITABLES = {
    "Avarie du système de propulsion": "Avarie de propulsion",
    "Rupture de mouillage": "Rupture de mouillage",
    "Échouement": "Échouement",
    "Immobilisé dans engins / hélice engagée": "Hélice engagée",
}

# Filtre « embarcation » : valeur → (colonne du résumé des flotteurs, libellé).
EMBARCATIONS = {
    "tout": ("plaisance_ou_loisir", "Plaisance et loisirs nautiques"),
    "moteur": ("plaisance_moteur", "Plaisance à moteur"),
    "voile": ("plaisance_voile", "Plaisance à voile"),
    "loisir": ("loisir", "Loisirs nautiques (kayak, paddle, kite…)"),
}
EMBARCATION_DEFAUT = "tout"
MOIS_ETE = (7, 8)


class FiltresPrevention(BaseModel):
    """Filtres de la page, validés : une valeur inconnue est refusée."""

    model_config = ConfigDict(frozen=True)

    evenement: str = Field(default=VALEUR_TOUTES)
    embarcation: str = Field(default=EMBARCATION_DEFAUT,
                             pattern="^(" + "|".join(EMBARCATIONS) + ")$")
    facade: str = Field(default=VALEUR_TOUTES)

    @model_validator(mode="after")
    def verifier_listes(self) -> FiltresPrevention:
        """Vérifie l'événement et la façade (listes fermées)."""
        if self.evenement != VALEUR_TOUTES and self.evenement not in EVENEMENTS_EVITABLES:
            raise ValueError(f"événement inconnu : {self.evenement!r}")
        if self.facade != VALEUR_TOUTES and self.facade not in ZONES.values():
            raise ValueError(f"façade inconnue : {self.facade!r}")
        return self


@dataclass(frozen=True)
class Indicateurs:
    """Les quatre indicateurs en tête de page (valeur et description affichées)."""

    operations: int
    principal_libelle: str
    principal_valeur: str
    principal_description: str
    ete: str
    hausse_valeur: str
    hausse_description: str


@dataclass(frozen=True)
class FicheZone:
    """Fiche d'une zone (département) pour la sélection en cours."""

    departement: str
    total: int
    rang: int
    nb_zones: int
    repartition: list[tuple[str, int]]
    # Part de juillet–août (%) : dans la zone, puis en moyenne dans la sélection.
    ete: tuple[float | None, float | None]
    message: str


@lru_cache(maxsize=1)
def charger_operations_plaisance() -> pd.DataFrame:
    """Opérations de plaisance ou de loisir (métropole, 10 ans, département connu)."""
    requete = text(
        f"SELECT operation_id, annee, mois, departement, zone, evenement FROM {TABLE_CLEANED} "
        "WHERE est_metropolitain = 1 AND departement IS NOT NULL "
        "AND annee BETWEEN :debut AND :fin"
    )
    with creer_moteur().connect() as connexion:
        operations = pd.read_sql_query(
            requete, connexion, params={"debut": PREVENTION_AVANT[0], "fin": PREVENTION_APRES[1]}
        )
    return joindre_embarcations(operations, charger_embarcations())


def joindre_embarcations(operations: pd.DataFrame, embarcations: pd.DataFrame) -> pd.DataFrame:
    """Garde les opérations de plaisance ou de loisir et ajoute la période (avant / après)."""
    jointes = operations.merge(embarcations, on="operation_id", how="inner")
    jointes["plaisance_ou_loisir"] = (jointes["plaisance"] | jointes["loisir"]).astype("int8")
    jointes["periode"] = pd.Series(pd.NA, index=jointes.index, dtype="string")
    jointes.loc[jointes["annee"].between(*PREVENTION_AVANT), "periode"] = "avant"
    jointes.loc[jointes["annee"].between(*PREVENTION_APRES), "periode"] = "apres"
    return jointes


def filtrer_base(operations: pd.DataFrame, filtres: FiltresPrevention) -> pd.DataFrame:
    """Embarcation et façade : la base de comparaison des tendances (tous événements)."""
    colonne = EMBARCATIONS[filtres.embarcation][0]
    base = operations[operations[colonne] == 1]
    if filtres.facade != VALEUR_TOUTES:
        base = base[base["zone"] == filtres.facade]
    return base


def filtrer_evitables(base: pd.DataFrame, evenement: str = VALEUR_TOUTES) -> pd.DataFrame:
    """Les opérations évitables de la base, éventuellement d'un seul événement."""
    evenements = list(EVENEMENTS_EVITABLES) if evenement == VALEUR_TOUTES else [evenement]
    return base[base["evenement"].isin(evenements)]


def part(numerateur: float, denominateur: float) -> float | None:
    """Part en % ; None si le dénominateur est trop petit pour être fiable."""
    if denominateur < PREVENTION_MIN_POURCENTAGE:
        return None
    return numerateur / denominateur * 100


def formater_part(valeur: float | None, signe: bool = False) -> str:
    """« 45 % », « +72 % » ou « — » si non calculable."""
    if valeur is None:
        return "—"
    # Espace insécable avant « % » : le nombre et son unité restent sur la même ligne.
    if round(valeur) == 0:
        return "0\u00a0%"  # ni « +0 % » ni « −0 % »
    texte = f"{valeur:+.0f}\u00a0%" if signe else f"{valeur:.0f}\u00a0%"
    return texte.replace("-", "−")


def formater_entier(valeur: float) -> str:
    """Espace comme séparateur de milliers."""
    return f"{valeur:,.0f}".replace(",", "\u202f")


def calendrier(selection: pd.DataFrame, nb: int = PREVENTION_NB_DEPARTEMENTS) -> pd.DataFrame:
    """Tableau département × mois (1 à 12) des opérations, départements les plus touchés."""
    if selection.empty:
        return pd.DataFrame(columns=list(range(1, 13)), dtype="int64")
    tableau = pd.crosstab(selection["departement"], selection["mois"])
    tableau = tableau.reindex(columns=range(1, 13), fill_value=0)
    ordre = tableau.sum(axis=1).sort_values(ascending=False, kind="stable").index[:nb]
    return tableau.loc[ordre]


def tendances_zones(base: pd.DataFrame) -> pd.Series:
    """Évolution (rapport après / avant) de toute la plaisance de chaque zone.

    Seules les zones assez fournies sur la première période ont une tendance.
    """
    comptes = base.groupby(["departement", "periode"]).size().unstack(fill_value=0)
    for periode in ("avant", "apres"):
        if periode not in comptes:
            comptes[periode] = 0
    fiables = comptes[comptes["avant"] >= PREVENTION_MIN_TENDANCE]
    return (fiables["apres"] / fiables["avant"]).rename("tendance")


def compter_couples_comparables(base: pd.DataFrame, selection: pd.DataFrame) -> int:
    """Couples zone + événement assez fournis, dans une zone à tendance calculable."""
    avant = selection[selection["periode"] == "avant"]
    if avant.empty:
        return 0
    comptes = avant.groupby(["departement", "evenement"]).size()
    fournis = comptes[comptes >= PREVENTION_MIN_COUPLE].reset_index()["departement"]
    return int(fournis.isin(tendances_zones(base).index).sum())


def classer_priorites(base: pd.DataFrame, selection: pd.DataFrame) -> pd.DataFrame:
    """Couples zone + événement en hausse au-delà de la tendance de leur zone.

    Opérations en excès = opérations de la 2e période − (opérations de la 1re
    période × tendance de la plaisance de la zone). Seuls les écarts notables
    (au moins une opération et `PREVENTION_EXCES_MIN_PCT` %) sont gardés.
    Classement par excès décroissant.
    """
    colonnes = ["departement", "evenement", "avant", "apres", "evolution", "tendance",
                "attendu", "exces", "exces_pct", "ete"]
    if selection.empty:
        return pd.DataFrame(columns=colonnes)
    couples = (selection.groupby(["departement", "evenement", "periode"]).size()
               .unstack(fill_value=0))
    for periode in ("avant", "apres"):
        if periode not in couples:
            couples[periode] = 0
    couples = couples[couples["avant"] >= PREVENTION_MIN_COUPLE].reset_index()
    couples = couples.merge(tendances_zones(base), left_on="departement", right_index=True)
    if couples.empty:
        return pd.DataFrame(columns=colonnes)
    couples["evolution"] = (couples["apres"] / couples["avant"] - 1) * 100
    couples["attendu"] = couples["avant"] * couples["tendance"]
    couples["exces"] = couples["apres"] - couples["attendu"]
    couples["exces_pct"] = (couples["apres"] / couples["attendu"] - 1) * 100
    couples["tendance"] = (couples["tendance"] - 1) * 100
    ete = (
        selection.assign(ete=selection["mois"].isin(MOIS_ETE))
        .groupby(["departement", "evenement"])["ete"].agg(["sum", "size"])
    )
    couples = couples.merge(ete, left_on=["departement", "evenement"], right_index=True)
    couples["ete"] = [part(s, n) for s, n in zip(couples["sum"], couples["size"], strict=True)]
    notables = (couples["exces"] >= 1) & (couples["exces_pct"] >= PREVENTION_EXCES_MIN_PCT)
    couples = couples[notables].sort_values("exces", ascending=False, kind="stable")
    return couples[colonnes].reset_index(drop=True)


def couple_le_plus_frequent(base: pd.DataFrame, selection: pd.DataFrame) -> pd.Series | None:
    """Le couple le plus fréquent sur la 2e période, s'il ne dépasse pas la tendance de sa zone."""
    recents = selection[selection["periode"] == "apres"]
    if recents.empty:
        return None
    comptes = recents.groupby(["departement", "evenement"]).size().sort_values(ascending=False)
    (departement, evenement), apres = comptes.index[0], int(comptes.iloc[0])
    avant = int(((selection["periode"] == "avant") & (selection["departement"] == departement)
                 & (selection["evenement"] == evenement)).sum())
    tendances = tendances_zones(base)
    if avant < PREVENTION_MIN_COUPLE or departement not in tendances.index:
        return None
    evolution = (apres / avant - 1) * 100
    tendance = (tendances[departement] - 1) * 100
    # « Moins vite » doit se voir une fois arrondi : au moins un point d'écart.
    if tendance - evolution < 1:
        return None
    return pd.Series({"departement": departement, "evenement": evenement, "apres": apres,
                      "evolution": evolution, "tendance": tendance})


def calculer_indicateurs(
    base: pd.DataFrame, filtres: FiltresPrevention, priorites: pd.DataFrame
) -> Indicateurs:
    """Les quatre indicateurs de tête, adaptés aux filtres."""
    toutes = filtrer_evitables(base)
    selection = filtrer_evitables(base, filtres.evenement)
    n = len(selection)
    if filtres.evenement == VALEUR_TOUTES:
        if n:
            principal = selection["evenement"].value_counts().index[0]
            valeur = formater_part(part((selection["evenement"] == principal).sum(), n))
            description = EVENEMENTS_EVITABLES[principal]
        else:
            valeur, description = "—", "aucune opération dans la sélection"
        libelle = "Premier événement"
    else:
        libelle = "Part des opérations évitables"
        valeur = formater_part(part(n, len(toutes)))
        description = f"{EVENEMENTS_EVITABLES[filtres.evenement]} parmi les quatre événements"
    ete = formater_part(part(selection["mois"].isin(MOIS_ETE).sum(), n))
    if priorites.empty and compter_couples_comparables(base, selection) == 0:
        hausse, hausse_desc = "—", "effectifs trop faibles pour mesurer une tendance"
    elif priorites.empty:
        hausse, hausse_desc = "Aucune", "aucun couple nettement au-delà de la tendance de sa zone"
    else:
        tete = priorites.iloc[0]
        hausse = f"+{formater_entier(tete['exces'])}"
        hausse_desc = (f"opérations en excès : {EVENEMENTS_EVITABLES[tete['evenement']].lower()}, "
                       f"{tete['departement']}")
    return Indicateurs(n, libelle, valeur, description, ete, hausse, hausse_desc)


def _message_zone(base: pd.DataFrame, de_la_zone: pd.DataFrame, departement: str,
                  priorites: pd.DataFrame) -> str:
    """Le message « à retenir » d'une zone, prudent quand les effectifs sont faibles."""
    lignes = priorites[priorites["departement"] == departement]
    if not lignes.empty:
        tete = lignes.iloc[0]
        return (f"{EVENEMENTS_EVITABLES[tete['evenement']]} : "
                f"{formater_entier(tete['avant'])} → {formater_entier(tete['apres'])} "
                f"opérations, soit {formater_part(tete['exces_pct'], signe=True)} au-delà de la "
                f"tendance de la plaisance dans la zone "
                f"({formater_part(tete['tendance'], signe=True)}).")
    avant = de_la_zone[de_la_zone["periode"] == "avant"]["evenement"].value_counts()
    comparable = (departement in tendances_zones(base).index
                  and not avant.empty and avant.max() >= PREVENTION_MIN_COUPLE)
    premier = de_la_zone["evenement"].value_counts()
    detail = formater_part(part(premier.iloc[0], len(de_la_zone)))
    principal = EVENEMENTS_EVITABLES[premier.index[0]].lower()
    principal = principal if detail == "—" else f"{principal} ({detail})"
    if not comparable:
        return (f"Effectifs trop faibles pour comparer à la tendance de la zone. "
                f"Premier événement : {principal}.")
    return ("Aucune hausse notable au-delà de la tendance de la zone. "
            f"Premier événement : {principal}.")


def detailler_zone(base: pd.DataFrame, selection: pd.DataFrame, departement: str,
                   priorites: pd.DataFrame) -> FicheZone | None:
    """Fiche d'une zone : volume, rang, répartition par événement, saison, message."""
    par_zone = selection["departement"].value_counts()
    if departement not in par_zone.index:
        return None
    de_la_zone = selection[selection["departement"] == departement]
    total = int(par_zone[departement])
    repartition = [(EVENEMENTS_EVITABLES[e], int(c)) for e, c in
                   de_la_zone["evenement"].value_counts().items()]
    ete_zone = part(de_la_zone["mois"].isin(MOIS_ETE).sum(), total)
    ete_moyen = part(selection["mois"].isin(MOIS_ETE).sum(), len(selection))
    return FicheZone(
        departement, total, int(list(par_zone.index).index(departement)) + 1, len(par_zone),
        repartition,
        (None if ete_zone is None else float(ete_zone),
         None if ete_moyen is None else float(ete_moyen)),
        _message_zone(base, de_la_zone, departement, priorites),
    )

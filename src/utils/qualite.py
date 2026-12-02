"""Calculs de la page « Qualité des données ».

Quatre dimensions : complétude (champs renseignés), validité (valeurs
possibles), cohérence (valeurs compatibles entre elles) et fraîcheur.
Les requêtes SQL agrègent la base ; tous les calculs suivants sont faits par
des fonctions pures sur ces agrégats, testables sans base.
"""

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from sqlalchemy import text

from config import (
    ANNEE_MAX,
    NOMS_MOIS_LONGS,
    QUALITE_ANNEE_DEBUT,
    QUALITE_COHABITATION_MIN,
    QUALITE_CROSS_ACTIF_MIN,
    QUALITE_PERIODE_CROSS_DEBUT,
    QUALITE_SEUIL_POSITION,
    TABLE_CLEANED,
    TABLE_RAW,
)
from src.utils.database import creer_moteur

# Champs contrôlés : libellé affiché → colonne de l'agrégat.
CHAMPS = {
    "Position valide": "position",
    "Vent": "vent",
    "État de la mer": "mer",
    "Durée": "duree",
    "Distance à la côte": "distance",
    "Département": "departement",
}
# La distance à la côte n'est calculée qu'en métropole (aberrante outre-mer).
CHAMPS_METROPOLE_SEULEMENT = {"distance"}

SECMARWEB = "secmarweb"
SEAMIS = "seamis_json"
LIBELLES_SYSTEMES = {SECMARWEB: "SECMARweb", SEAMIS: "SEAMIS"}
EVENEMENTS_IMPRECIS = ("Autre événement", "Situation indéterminée")
# Une catégorie « disparaît » si elle comptait au moins ce nombre d'opérations
# par an avant la bascule et au plus `MAX_APRES` la dernière année complète.
DISPARITION_MIN_AVANT = 100
DISPARITION_MAX_APRES = 1

_SQL_AGREGATS = f"""
SELECT annee, cross, est_metropolitain, systeme_source, COUNT(*) AS n,
       SUM(latitude IS NOT NULL) AS position, SUM(vent_force IS NOT NULL) AS vent,
       SUM(mer_force IS NOT NULL) AS mer, SUM(duree_heures IS NOT NULL) AS duree,
       SUM(distance_cote_mn IS NOT NULL) AS distance,
       SUM(departement IS NOT NULL) AS departement,
       SUM(evenement IN {EVENEMENTS_IMPRECIS!r}) AS imprecis
FROM {TABLE_CLEANED}
GROUP BY annee, cross, est_metropolitain, systeme_source
"""
_SQL_EVENEMENTS = f"""
SELECT annee, evenement, systeme_source, COUNT(*) AS n FROM {TABLE_CLEANED}
GROUP BY annee, evenement, systeme_source
"""
_SQL_CONTROLES = f"""
SELECT
  (SELECT COUNT(*) - COUNT(DISTINCT operation_id) FROM {TABLE_CLEANED}) AS doublons,
  (SELECT COUNT(*) FROM {TABLE_RAW} r JOIN {TABLE_CLEANED} c USING (operation_id)
     WHERE r.latitude IS NOT NULL AND c.latitude IS NULL) AS positions_impossibles,
  (SELECT COUNT(*) FROM {TABLE_RAW}
     WHERE julianday(date_heure_fin_operation) < julianday(date_heure_reception_alerte))
     AS fin_avant_alerte,
  (SELECT COUNT(*) FROM {TABLE_CLEANED} WHERE duree_heures IS NULL) AS duree_manquante,
  (SELECT MAX(annee * 100 + mois) FROM {TABLE_CLEANED}) AS derniere_periode
"""


@dataclass(frozen=True)
class Controle:
    """Un contrôle de cohérence : statut (conforme, corrige, anomalie, surveiller)."""

    titre: str
    detail: str
    nombre: int
    statut: str


@lru_cache(maxsize=1)
def charger_donnees_qualite() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Agrégats de la base (une seule lecture, gardée en mémoire)."""
    with creer_moteur().connect() as connexion:
        agregats = pd.read_sql_query(text(_SQL_AGREGATS), connexion)
        evenements = pd.read_sql_query(text(_SQL_EVENEMENTS), connexion)
        ligne = connexion.execute(text(_SQL_CONTROLES)).mappings().one()
    controles = {cle: int(valeur or 0) for cle, valeur in ligne.items()}
    return agregats, evenements, controles


def _taux(agregats: pd.DataFrame, colonne: str) -> float | None:
    """Part (%) des opérations où le champ est renseigné ; None sans opération."""
    if colonne in CHAMPS_METROPOLE_SEULEMENT:
        agregats = agregats[agregats["est_metropolitain"] == 1]
    total = agregats["n"].sum()
    return None if total == 0 else float(agregats[colonne].sum() / total * 100)


def completude_globale(agregats: pd.DataFrame) -> dict[str, float | None]:
    """Complétude de chaque champ, toutes années."""
    return {libelle: _taux(agregats, colonne) for libelle, colonne in CHAMPS.items()}


def completude_moyenne(agregats: pd.DataFrame) -> float | None:
    """Moyenne des complétudes des champs contrôlés."""
    taux = [t for t in completude_globale(agregats).values() if t is not None]
    return sum(taux) / len(taux) if taux else None


def completude_par_annee(
    agregats: pd.DataFrame, debut: int = QUALITE_ANNEE_DEBUT, fin: int = ANNEE_MAX
) -> pd.DataFrame:
    """Tableau champ × année des complétudes (%), années sans opération absentes."""
    annees = [a for a in range(debut, fin + 1) if (agregats["annee"] == a).any()]
    lignes = {
        libelle: [_taux(agregats[agregats["annee"] == a], colonne) for a in annees]
        for libelle, colonne in CHAMPS.items()
    }
    return pd.DataFrame(lignes, index=annees).T


def premiere_annee_au_dessus(serie: pd.Series, seuil: float) -> int | None:
    """Première année où la valeur atteint le seuil ; None si jamais."""
    au_dessus = serie[serie >= seuil]
    return None if au_dessus.empty else int(au_dessus.index[0])


def operations_par_systeme(
    agregats: pd.DataFrame, debut: int, fin: int = ANNEE_MAX
) -> pd.DataFrame:
    """Nombre d'opérations par année et par logiciel de saisie."""
    periode = agregats[agregats["annee"].between(debut, fin)]
    tableau = periode.pivot_table(
        index="annee", columns="systeme_source", values="n", aggfunc="sum", fill_value=0
    )
    for systeme in LIBELLES_SYSTEMES:
        if systeme not in tableau:
            tableau[systeme] = 0
    return tableau[list(LIBELLES_SYSTEMES)].astype(int)


def annees_cohabitation(
    par_systeme: pd.DataFrame, minimum: int = QUALITE_COHABITATION_MIN
) -> list[int]:
    """Années où les deux logiciels ont chacun enregistré au moins `minimum` opérations."""
    masque = (par_systeme[SECMARWEB] >= minimum) & (par_systeme[SEAMIS] >= minimum)
    return [int(a) for a in par_systeme.index[masque]]


def annee_bascule(par_systeme: pd.DataFrame) -> int | None:
    """Première année où SEAMIS enregistre plus d'opérations que SECMARweb."""
    masque = par_systeme[SEAMIS] > par_systeme[SECMARWEB]
    return None if not masque.any() else int(par_systeme.index[masque][0])


def manquants_par_systeme(agregats: pd.DataFrame, annees: list[int]) -> pd.DataFrame:
    """Part (%) de champs manquants par logiciel, sur les mêmes années seulement."""
    periode = agregats[agregats["annee"].isin(annees)]
    resultat = {}
    for systeme, libelle in LIBELLES_SYSTEMES.items():
        sous_ensemble = periode[periode["systeme_source"] == systeme]
        resultat[libelle] = {
            nom: (None if (t := _taux(sous_ensemble, col)) is None else 100 - t)
            for nom, col in CHAMPS.items()
        }
    return pd.DataFrame(resultat)


def categories_disparues(
    evenements: pd.DataFrame, bascule: int | None, fin: int = ANNEE_MAX
) -> list[tuple[str, int, int, int]]:
    """Événements très utilisés avant la bascule et presque absents ensuite.

    Retourne (événement, année du maximum avant la bascule, ce maximum, effectif
    la dernière année complète).
    """
    if bascule is None:
        return []
    par_an = evenements.groupby(["evenement", "annee"])["n"].sum()
    resultat = []
    for evenement, serie in par_an.groupby(level=0):
        serie = serie.droplevel(0)
        avant = serie[(serie.index < bascule) & (serie.index >= bascule - 2)]
        if avant.empty or avant.max() < DISPARITION_MIN_AVANT:
            continue
        apres = int(serie.get(fin, 0))
        if apres <= DISPARITION_MAX_APRES:
            resultat.append((str(evenement), int(avant.idxmax()), int(avant.max()), apres))
    return sorted(resultat, key=lambda ligne: -ligne[2])


def cross_actifs(agregats: pd.DataFrame, fin: int = ANNEE_MAX) -> list[str]:
    """CROSS ayant coordonné au moins le minimum d'opérations la dernière année complète."""
    derniere = agregats[agregats["annee"] == fin].groupby("cross")["n"].sum()
    actifs = derniere[derniere >= QUALITE_CROSS_ACTIF_MIN]
    return list(actifs.sort_values(ascending=False).index)


def completude_par_cross(
    agregats: pd.DataFrame, debut: int = QUALITE_PERIODE_CROSS_DEBUT, fin: int = ANNEE_MAX
) -> pd.DataFrame:
    """Tableau CROSS actif × champ (%) sur une même période ; NaN = non calculé."""
    periode = agregats[agregats["annee"].between(debut, fin)]
    lignes = {}
    for cross in cross_actifs(agregats, fin):
        du_cross = periode[periode["cross"] == cross]
        metropolitain = du_cross["n"].where(du_cross["est_metropolitain"] == 1, 0).sum()
        lignes[cross] = {
            libelle: (
                None if colonne in CHAMPS_METROPOLE_SEULEMENT and metropolitain == 0
                else _taux(du_cross, colonne)
            )
            for libelle, colonne in CHAMPS.items()
        }
    return pd.DataFrame(lignes).T


def construire_controles(agregats: pd.DataFrame, controles: dict[str, int]) -> list[Controle]:
    """Les contrôles de cohérence affichés, avec leur statut."""
    imprecis = int(agregats["imprecis"].sum())
    fin_avant = controles["fin_avant_alerte"]
    doublons = controles["doublons"]
    return [
        Controle("Identifiants uniques", "Aucune opération en double dans la base"
                 if doublons == 0 else "Des opérations apparaissent plusieurs fois",
                 doublons, "conforme" if doublons == 0 else "anomalie"),
        Controle("Positions impossibles",
                 "En (0, 0) ou à terre loin de la côte : retirées au nettoyage, "
                 "l'opération reste comptée", controles["positions_impossibles"], "corrige"),
        Controle("Fin d'opération avant l'alerte",
                 "Horodatages incohérents : durée inexploitable",
                 fin_avant, "anomalie" if fin_avant else "conforme"),
        Controle("Durée manquante",
                 "Date de fin absente, incohérente ou durée de plus de 72 h jugée peu fiable",
                 controles["duree_manquante"], "surveiller"),
        Controle("Événement imprécis",
                 f"« {EVENEMENTS_IMPRECIS[0]} » ou « {EVENEMENTS_IMPRECIS[1]} » : "
                 "inexploitable pour la prévention", imprecis, "surveiller"),
    ]


def decrire_fraicheur(derniere_periode: int) -> str:
    """« Juillet 2026 » à partir de 202607 ; « N/D » si inconnue."""
    annee, mois = divmod(derniere_periode, 100)
    if not 1 <= mois <= 12:
        return "N/D"
    return f"{NOMS_MOIS_LONGS[mois].capitalize()} {annee}"


def premiere_annee_position_fiable(par_annee: pd.DataFrame) -> int | None:
    """Première année où la position valide atteint le seuil de fiabilité."""
    return premiere_annee_au_dessus(par_annee.loc["Position valide"], QUALITE_SEUIL_POSITION)

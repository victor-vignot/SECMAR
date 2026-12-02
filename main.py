"""Point d'entrée de l'application SECMAR : `uv run python main.py`."""

import logging

from dash import Dash

from config import DB_ARCHIVE_PATH, DB_PATH
from src.utils.database import base_est_prete, restaurer_archive


def configurer_console() -> None:
    """Garde une console lisible au lancement.

    Le serveur de développement (Werkzeug) affiche un avertissement et une
    ligne par requête : on ne garde que ses erreurs. L'adresse du tableau de
    bord reste affichée par Dash.
    """
    logging.getLogger("werkzeug").setLevel(logging.ERROR)


def preparer_base() -> None:
    """S'assure que la base SQLite est prête avant de construire la page.

    1. Base déjà prête : rien à faire.
    2. Base absente : décompression de l'archive versionnée (sans internet).
    3. Archive absente : téléchargement des CSV puis nettoyage.
    Une base existante sans table `cleaned` n'est jamais écrasée.
    """
    if base_est_prete():
        return
    if DB_PATH.exists():
        raise SystemExit(
            f"{DB_PATH} existe mais ne contient pas la table 'cleaned'.\n"
            "Lancer : uv run python -m src.utils.clean_data"
        )
    print(f"Première exécution : décompression de {DB_ARCHIVE_PATH.name}...")
    if restaurer_archive():
        return
    print("Archive absente : téléchargement et nettoyage des données...")
    # Imports locaux : ces modules ne servent qu'à la reconstruction.
    from src.utils import clean_data, get_data  # pylint: disable=import-outside-toplevel

    get_data.main()
    clean_data.main()


def creer_application() -> Dash:
    """Crée l'application Dash : en-tête commun, trois pages et leurs interactions."""
    # Imports après la préparation de la base : les pages lisent la base.
    # pylint: disable=import-outside-toplevel
    from dash import dcc, html

    from src.pages.dashboard import creer_contenu_dashboard, enregistrer_callbacks
    from src.pages.navigation import creer_entete_navigation, enregistrer_callbacks_navigation
    from src.pages.prevention import creer_page_prevention, enregistrer_callbacks_prevention
    from src.pages.qualite import creer_page_qualite

    app = Dash(__name__, title="SECMAR — Tableau de bord")
    app.layout = html.Div(
        className="page",
        children=[
            dcc.Location(id="url"),
            creer_entete_navigation(),
            html.Div(id="page-tableau", children=creer_contenu_dashboard()),
            html.Div(id="page-qualite", hidden=True, children=creer_page_qualite()),
            html.Div(id="page-prevention", hidden=True, children=creer_page_prevention()),
        ],
    )
    enregistrer_callbacks(app)
    enregistrer_callbacks_navigation(app)
    enregistrer_callbacks_prevention(app)
    return app


if __name__ == "__main__":
    configurer_console()
    preparer_base()
    creer_application().run(debug=False)

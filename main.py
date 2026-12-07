"""Point d'entrée de « Traitement des relèves NR ».

    python main.py                  # ouvre la fenêtre
    python main.py <dossier>        # ouvre directement une relève
"""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from analyzeur_nr import APP_NAME, __version__
from analyzeur_nr.ui.icon import app_icon
from analyzeur_nr.ui.main_window import MainWindow
from analyzeur_nr.ui.theme import apply_theme


def _windows_app_id() -> None:
    """Identifiant propre à l'application : sans lui, lancée par python.exe, Windows regroupe la
    fenêtre sous l'icône de Python dans la barre des tâches."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Nanoe.TraitementRelevesNR")


def main() -> int:
    _windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Nanoe")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    window = MainWindow()
    # Fenêtre agrandie sur tout l'écran dès le lancement (barre de titre et barre des tâches gardées)
    window.showMaximized()
    if len(sys.argv) > 1:
        window.open_folder(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

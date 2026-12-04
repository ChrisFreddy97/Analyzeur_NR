"""Point d'entrée de l'Analyseur NR.

    python main.py                  # ouvre la fenêtre
    python main.py <dossier>        # ouvre directement une relève
"""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from analyzeur_nr.ui.main_window import MainWindow
from analyzeur_nr.ui.theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Analyseur NR")
    app.setOrganizationName("Nanoe")
    apply_theme(app)
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.open_folder(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

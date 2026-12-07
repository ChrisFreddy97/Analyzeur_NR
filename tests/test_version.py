"""Gestion de version : un seul numéro, repris par l'historique et l'exécutable."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import analyzeur_nr
from installer.version_info import version_numbers

ROOT = Path(__file__).resolve().parent.parent


class VersionTest(unittest.TestCase):
    def test_format(self):
        self.assertRegex(analyzeur_nr.__version__, r"^\d+\.\d+\.\d+$")
        self.assertEqual(version_numbers("1.0.0"), (1, 0, 0, 0))

    def test_changelog(self):
        # La première version de CHANGELOG.md doit être celle du logiciel
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first = re.search(r"^## (\d+\.\d+\.\d+)", text, re.MULTILINE)
        self.assertIsNotNone(first)
        self.assertEqual(first.group(1), analyzeur_nr.__version__,
                         "Ajouter la nouvelle version en tête de CHANGELOG.md")

    def test_installer_id(self):
        # Identifiant fixe de l'installeur : le changer casserait les mises à jour
        iss = (ROOT / "installer" / "TraitementRelevesNR.iss").read_text(encoding="utf-8-sig")
        self.assertIn("AppId={{FACA6DDF-CCEE-49FF-8BCB-2D6F9B3E5704}", iss)


if __name__ == "__main__":
    unittest.main()

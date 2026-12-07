"""Tests de la vue Énergie horaire (données synthétiques).

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from analyzeur_nr.v2 import horaire
from analyzeur_nr.v2.details import SUM
from analyzeur_nr.v2.horaire import Mode
from analyzeur_nr.v2.releve import load_releve

HEADER = "=== RELÈVE NanoConnect ===\nNR: 1234\n\n=== DONNÉES BRUTES ===\n"


class HoraireTest(unittest.TestCase):
    """Relève du 01/05 au 20/05/2026."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "NR1234_010526_200526"
        self.folder.mkdir()
        w = lambda name, body: (self.folder / name).write_text(HEADER + body, encoding="utf-8")
        # Client 01, le 19/05 : cumul 5 (00h), 12 (01h), 12 (02h), 10 (03h, baisse) ; le 20/05 : 3 (00h)
        w("E01_010526_200526.txt", "A2 19 05 26 00 00 A3 19 05 26 00 05 19 05 26 00 0C "
                                   "19 05 26 00 0C 19 05 26 00 0A 20 05 26 00 03")
        # Client 02, le 19/05 : cumul 1 (00h), 4 (01h)
        w("E02_010526_200526.txt", "A2 19 05 26 00 00 A3 19 05 26 00 01 19 05 26 00 04")
        # Tension, le 19/05 : 12,5 V (00h), 13,1 V (01h), 11,9 V (02h)
        w("T_010526_200526.txt", "C2 19 05 26 00 00 C3 19 05 26 30 D4 19 05 26 33 2C 19 05 26 2E 7C")
        (self.folder / "forfait_NR1234.txt").write_text("Client 1:ECO\n", encoding="utf-8")
        self.releve = load_releve(self.folder)

    def tearDown(self):
        self._tmp.cleanup()

    # ------------------------------------------------------------ Intervalle
    def test_dates_lists(self):
        self.assertEqual(horaire.energy_dates(self.releve), [date(2026, 5, 19), date(2026, 5, 20)])
        self.assertEqual(horaire.voltage_dates(self.releve), [date(2026, 5, 19)])

    # Dates existantes : du 1er au 20/05 sauf du 10 au 12
    DATES = [date(2026, 5, d) for d in range(1, 21) if not 10 <= d <= 12]

    def test_default_interval_is_last_7_days(self):
        self.assertEqual(horaire.default_interval(self.DATES), (date(2026, 5, 14), date(2026, 5, 20)))
        # Trou dans les 7 derniers jours : début sur la première date existante
        self.assertEqual(horaire.default_interval(self.DATES[:9] + [date(2026, 5, 13)]),
                         (date(2026, 5, 7), date(2026, 5, 13)))

    def test_clamp_interval_to_7_days(self):
        # Début modifié : la fin suit ; fin modifiée : le début suit
        self.assertEqual(horaire.clamp_interval(self.DATES, date(2026, 5, 2), date(2026, 5, 20), "start"),
                         (date(2026, 5, 2), date(2026, 5, 8)))
        self.assertEqual(horaire.clamp_interval(self.DATES, date(2026, 5, 2), date(2026, 5, 20), "end"),
                         (date(2026, 5, 14), date(2026, 5, 20)))
        # La fin retombe sur une date existante (le 11 n'existe pas -> le 9)
        self.assertEqual(horaire.clamp_interval(self.DATES, date(2026, 5, 5), date(2026, 5, 20), "start"),
                         (date(2026, 5, 5), date(2026, 5, 9)))
        # Fin avant le début : ramenée sur le début
        self.assertEqual(horaire.clamp_interval(self.DATES, date(2026, 5, 9), date(2026, 5, 3), "start"),
                         (date(2026, 5, 9), date(2026, 5, 9)))
        self.assertEqual(horaire.clamp_interval(self.DATES, date(2026, 5, 9), date(2026, 5, 3), "end"),
                         (date(2026, 5, 3), date(2026, 5, 3)))

    def test_shift_interval(self):
        self.assertEqual(horaire.shift_interval(self.DATES, date(2026, 5, 14), date(2026, 5, 20), -7),
                         (date(2026, 5, 7), date(2026, 5, 13)))
        # Bloqué au début, même longueur
        self.assertEqual(horaire.shift_interval(self.DATES, date(2026, 5, 3), date(2026, 5, 9), -7),
                         (date(2026, 5, 1), date(2026, 5, 7)))
        # Bloqué à la fin
        self.assertEqual(horaire.shift_interval(self.DATES, date(2026, 5, 13), date(2026, 5, 19), 7),
                         (date(2026, 5, 14), date(2026, 5, 20)))
        # Début sur un trou : première date existante après
        self.assertEqual(horaire.shift_interval(self.DATES, date(2026, 5, 3), date(2026, 5, 5), 7),
                         (date(2026, 5, 13), date(2026, 5, 15)))

    # ------------------------------------------------------------ Courbes
    def _build(self, clients, mode=Mode.HOURLY):
        return horaire.build_hourly(self.releve, date(2026, 5, 19), date(2026, 5, 20), clients, mode)

    def test_hourly_consumption(self):
        d = self._build(["01"])
        self.assertEqual(len(d.hours), 48)
        s = d.series[0]
        self.assertEqual(s.label, "Client 01 - ECO")
        # 00h = cumul ; 01h = 12 − 5 ; 02h = 0 ; 03h : cumul en baisse -> vide ; 04h absente -> vide
        self.assertEqual(s.values[:5], [5, 7, 0, None, None])
        self.assertEqual(s.values[24], 3)          # 20/05 00h
        self.assertEqual(s.total, 15)
        self.assertEqual(s.peak, (1, 7))
        self.assertAlmostEqual(d.average_per_day(s), 7.5)

    def test_cumul_mode_keeps_raw_values(self):
        s = self._build(["01"], Mode.CUMUL).series[0]
        self.assertEqual(s.values[:5], [5, 12, 12, 10, None])
        self.assertEqual(s.total, 15)               # statistiques toujours en conso. par heure

    def test_total_needs_every_client(self):
        d = self._build(["01", "02", SUM])
        total = d.series[-1]
        self.assertEqual(total.label, "∑ Tous les clients")
        self.assertEqual(total.values[:3], [6, 10, None])   # 02h : pas de valeur pour le client 02

    def test_messages(self):
        self.assertEqual(self._build([]).message, "Cochez au moins un client.")
        self.assertEqual(self._build(["03"]).message,
                         "Aucune donnée d'énergie pour ces clients sur cet intervalle.")
        self.assertIsNone(self._build(["01"]).message)


    # ------------------------------------------------------------ Tension horaire
    def _voltage(self, start=date(2026, 5, 19), end=date(2026, 5, 20), releve=None):
        return horaire.build_voltage(releve or self.releve, start, end)

    def test_voltage(self):
        v = self._voltage()
        self.assertIsNone(v.message)
        self.assertEqual(len(v.hours), 48)
        self.assertEqual(v.labels[1], "19/05/2026 01h")
        self.assertEqual(v.values[:4], [12.5, 13.1, 11.9, None])
        self.assertEqual(v.max, (1, 13.1))
        self.assertEqual(v.min, (2, 11.9))
        self.assertAlmostEqual(v.average, 12.5)

    def test_voltage_interval_limited_to_7_days(self):
        v = self._voltage(date(2026, 5, 1), date(2026, 5, 20))
        self.assertEqual((v.start, v.end), (date(2026, 5, 1), date(2026, 5, 7)))

    def test_voltage_messages(self):
        self.assertEqual(self._voltage(date(2026, 5, 1), date(2026, 5, 2)).message,
                         "Aucune donnée de tension sur cet intervalle.")
        (self.folder / "T_010526_200526.txt").unlink()
        v = self._voltage(releve=load_releve(self.folder))
        self.assertEqual(v.message, "Aucun fichier de tension (T_) dans la relève")
        self.assertIsNone(v.max)

if __name__ == "__main__":
    unittest.main()

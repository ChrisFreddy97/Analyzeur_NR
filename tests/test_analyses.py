"""Tests des vues Technique et Commerciale V2 (données synthétiques).

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from analyzeur_nr.v2 import commerciale, technique
from analyzeur_nr.v2.details import GREEN, ORANGE, RED
from analyzeur_nr.v2.releve import load_releve

HEADER = "=== RELÈVE NanoConnect ===\nNR: 1234\n\n=== DONNÉES BRUTES ===\n"


class AnalysesTest(unittest.TestCase):
    """Relève du 01/05 au 08/05/2026 avec des données du 06/05 au 08/05."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "NR1234_010526_080526"
        self.folder.mkdir()
        w = lambda name, body: (self.folder / name).write_text(HEADER + body, encoding="utf-8")
        # Client 01 (ECO, base 50 Wh) : max 40 le 06/05, 50 le 07/05, 100 le 08/05
        w("E01_010526_080526.txt", "A2 06 05 26 00 00 A3 06 05 26 00 14 06 05 26 00 28 "
                                   "07 05 26 00 32 08 05 26 00 64")
        # Client 02 (FRIGO) : 0 le 07/05 (hors moyenne), 500 le 08/05
        w("E02_010526_080526.txt", "A2 07 05 26 00 00 A3 07 05 26 00 00 08 05 26 01 F4")
        # Tension : 12.6 V et 13.2 V le 07/05, 13.0 V le 08/05
        w("T_010526_080526.txt", "C2 07 05 26 00 00 C3 07 05 26 31 38 07 05 26 33 90 08 05 26 32 C8")
        # Délestages : 2 partiels le 07/05 (08:00 jour, 20:00 nuit), 1 total le 08/05, 1 NORMAL ignoré
        w("EvNR_010526_080526.txt", "D3 07 05 26 08 00 04 05 00 D3 07 05 26 14 00 04 05 00 "
                                    "D3 08 05 26 0A 00 02 05 00 D3 06 05 26 0A 00 00 05 00")
        # Client 01 : crédit nul le 07/05 et le 08/05, surcharge le 08/05, ACTIF ignoré ; client 02 ignoré
        w("EC_010526_080526.txt", "E2 07 05 26 00 00 "
                                  "E3 07 05 26 10 00 01 02 00 00 E3 08 05 26 09 00 01 02 00 00 "
                                  "E3 08 05 26 11 00 01 08 0B B8 E3 08 05 26 12 00 01 01 00 00 "
                                  "E3 08 05 26 12 00 02 08 00 00")
        # Crédit du client 01 : 10 puis 9 le 06/05, 8 le 07/05, 30 le 08/05
        w("C01_010526_080526.txt", "B2 06 05 26 00 00 B3 06 05 26 00 0A 06 05 26 00 09 "
                                   "07 05 26 00 08 08 05 26 00 1E")
        # Recharge du client 01 le 08/05 10:00 : +30 jours, forfait ECO, id 5
        w("R_010526_080526.txt", "F3 08 05 26 0A 00 01 00 05 01 1E 1E 01")
        (self.folder / "forfait_NR1234.txt").write_text("Client 1:ECO\nClient 2:FRIGO\n", encoding="utf-8")
        self.releve = load_releve(self.folder)

    def tearDown(self):
        self._tmp.cleanup()

    # ------------------------------------------------------------ Technique
    def test_tech_daily_rows(self):
        s = technique.build_tech_summary(self.releve, None)
        self.assertEqual(technique.table_rows(s), [
            ["08/05/2026", "600", "300.0", "13.0", "13.0", "13.0"],
            ["07/05/2026", "50", "50.0", "13.2", "12.9", "12.6"],
            ["06/05/2026", "40", "40.0", "0.0", "0.0", "0.0"],
        ])

    def test_tech_global_stats(self):
        s = technique.build_tech_summary(self.releve, None)
        self.assertEqual(s.max_daily_e, 600)
        self.assertAlmostEqual(s.avg_daily_e, 230.0)
        self.assertAlmostEqual(s.max_t, 13.2)
        self.assertAlmostEqual(s.min_t, 12.6)    # les jours sans tension ne comptent pas
        self.assertAlmostEqual(s.avg_t, 12.95)
        self.assertTrue(s.has_voltage and s.has_energy)

    def test_tech_period_filter(self):
        # 2 jours : du 07/05 00:00 à la fin de la relève
        s = technique.build_tech_summary(self.releve, 2)
        self.assertEqual([d.date for d in s.days], ["08/05/2026", "07/05/2026"])
        self.assertEqual(s.period.days, 2)

    def test_tech_delestages(self):
        s = technique.build_tech_summary(self.releve, None)
        p, t = s.partiel, s.total
        self.assertIsNone(s.delestage_message)
        self.assertEqual((p.occurrences, p.days, p.total_days, p.record), (2, 1, 3, "07/05 (2x)"))
        self.assertEqual(p.day_night_label(), "Jour: 1 (50%) | Nuit: 1 (50%)")
        self.assertAlmostEqual(p.percent, 100 / 3)
        self.assertAlmostEqual(p.frequency, 2 / 3)
        self.assertEqual((t.occurrences, t.days, t.record), (1, 1, "08/05 (1x)"))

    def test_tech_delestages_outside_period_ignored(self):
        s = technique.build_tech_summary(self.releve, 1)
        self.assertEqual(s.partiel.occurrences, 0)
        self.assertEqual(s.partiel.record, "--")
        self.assertEqual(s.total.occurrences, 1)

    def test_tech_missing_files(self):
        for name in ("T_010526_080526.txt", "EvNR_010526_080526.txt"):
            (self.folder / name).unlink()
        s = technique.build_tech_summary(load_releve(self.folder), None)
        self.assertEqual(s.voltage_message, "Fichier tension non disponible")
        self.assertEqual(s.delestage_message, "Fichier évènement NR non disponible")
        self.assertTrue(s.has_energy)

    def test_energy_chart_kits(self):
        names = lambda m: [k[0] for k in technique.visible_kits(m)]
        self.assertEqual(names(100), ["Kit 0", "Kit 1"])                     # au moins Kit 0 et Kit 1
        self.assertEqual(names(600), ["Kit 0", "Kit 1", "Kit 2", "Kit 3"])   # ≤ 600, puis le suivant
        self.assertEqual(names(5000), ["Kit 0", "Kit 1", "Kit 2", "Kit 3", "Kit 4"])
        self.assertAlmostEqual(technique.energy_axis_max(600), 720 * 1.1)
        self.assertAlmostEqual(technique.energy_axis_max(2000), 2000 * 1.1)

    # ------------------------------------------------------------ Commerciale
    def test_credit_chart_style(self):
        self.assertEqual([commerciale.credit_color(v) for v in (6, 7, 28, 29)],
                         [ORANGE, commerciale.BLUE, commerciale.BLUE, GREEN])
        self.assertEqual(commerciale.credit_axis_max(30), 32)    # 30 + 2 -> multiple de 4
        self.assertEqual(commerciale.credit_axis_max(0), 4)
        self.assertEqual(commerciale.credit_axis_max(50), 56)    # 55 -> 56

    def test_comm_consumption(self):
        s = commerciale.build_comm_summary(self.releve, "01", None)
        self.assertEqual((s.forfait, s.base_wh), ("ECO", 50))
        self.assertEqual(s.analyzed_days, ["06/05/2026", "07/05/2026", "08/05/2026"])
        self.assertEqual(s.period_label, "06/05 → 08/05")
        c = s.consumption
        self.assertEqual((c.max_e, c.normal, c.tolerance, c.out), (100, 1, 1, 1))
        self.assertEqual((c.with_conso, c.without_conso), (3, 0))
        self.assertAlmostEqual(c.avg_percent, 126.666, places=2)
        self.assertEqual([d.color for d in s.energy_days], [GREEN, ORANGE, RED])
        self.assertEqual((s.normal_limit, s.tolerance_limit), (42, 57))

    def test_comm_credit_last_value_per_day(self):
        s = commerciale.build_comm_summary(self.releve, "01", None)
        self.assertEqual([(p.date, p.value) for p in s.credit],
                         [("06/05/2026", 9), ("07/05/2026", 8), ("08/05/2026", 30)])

    def test_comm_events_and_recharges(self):
        s = commerciale.build_comm_summary(self.releve, "01", None)
        self.assertEqual([(e.name, e.days, e.total_days) for e in s.events],
                         [("Crédit Nul", 2, 3), ("Surcharge", 1, 3)])
        self.assertEqual(len(s.recharges), 1)
        r = s.recharges[0]
        self.assertEqual((r.date, r.time, r.id_recharge, r.days_added, r.forfait, r.color),
                         ("08/05/2026", "10:00", "5", 30, "ECO", GREEN))

    def test_comm_period_filter(self):
        s = commerciale.build_comm_summary(self.releve, "01", 1)
        self.assertEqual(s.analyzed_days, ["08/05/2026"])
        self.assertEqual(s.consumption.out, 1)
        self.assertEqual([e.name for e in s.events], ["Crédit Nul", "Surcharge"])

    def test_comm_client_without_credit(self):
        # Client 02 : énergie seulement, jours analysés = jours d'énergie
        s = commerciale.build_comm_summary(self.releve, "02", None)
        self.assertEqual(s.credit_message, "Fichier crédit client non disponible")
        self.assertEqual(s.analyzed_days, ["07/05/2026", "08/05/2026"])
        self.assertEqual((s.consumption.with_conso, s.consumption.without_conso), (1, 1))
        self.assertEqual([(e.name, e.days, e.total_days) for e in s.events], [("Surcharge", 1, 2)])

    def test_comm_client_without_data(self):
        s = commerciale.build_comm_summary(self.releve, "05", None)
        self.assertTrue(s.no_data)
        self.assertEqual(s.forfait, "--")
        self.assertEqual(s.base_wh, 250)


if __name__ == "__main__":
    unittest.main()

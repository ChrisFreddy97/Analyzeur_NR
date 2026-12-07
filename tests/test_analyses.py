"""Tests des vues Technique et Commerciale V2 (données synthétiques).

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta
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
        # Jours des extrêmes et clients
        self.assertEqual((s.max_daily_e_date, s.max_t_date, s.min_t_date),
                         ("08/05/2026", "07/05/2026", "07/05/2026"))
        self.assertEqual(s.client_count, 2)
        # Filtre 1 jour : seul le 08/05 (client 01 et 02 ont consommé)
        s1 = technique.build_tech_summary(self.releve, 1)
        self.assertEqual((len(s1.days), s1.client_count, s1.min_t_date), (1, 2, "08/05/2026"))

    def test_kit_distribution(self):
        # Énergie des jours : 40 (06/05), 50 (07/05), 600 (08/05) ; max 600 -> kits visibles 0 à 3
        s = technique.build_tech_summary(self.releve, None)
        kits = technique.kit_distribution(s.days)
        self.assertEqual([(k.name, k.days, k.cumulative_days) for k in kits], [
            ("Kit 0", 2, 2), ("Kit 1", 0, 2), ("Kit 2", 0, 2), ("Kit 3", 1, 3)])
        self.assertEqual([round(k.percent) for k in kits], [67, 67, 67, 100])
        self.assertEqual(kits[0].range_label, "≤ 250 Wh")

    def test_kit_distribution_follows_visible_kits(self):
        def kd(*energies):
            days = [technique.TechDay("", None, e, 0, 0, 0, 0, has_e=True) for e in energies]
            return technique.kit_distribution(days)
        # Max 100 Wh : Kit 0 et Kit 1 seulement (minimum du graphique)
        self.assertEqual([k.name for k in kd(50, 100)], ["Kit 0", "Kit 1"])
        # Limites : 250 Wh exactement est Kit 0, 251 Wh est Kit 1 ; max 300 -> Kit 0 et Kit 1
        self.assertEqual([k.days for k in kd(250, 251, 300)], [1, 2])
        # Au-delà de 1080 Wh : le Kit 4 est le dernier, sa part cumulée reste sous 100 %
        kits = kd(250, 1081)
        self.assertEqual([k.name for k in kits], ["Kit 0", "Kit 1", "Kit 2", "Kit 3", "Kit 4"])
        self.assertEqual((kits[-1].days, kits[-1].cumulative_days, round(kits[-1].percent)), (0, 1, 50))
        self.assertEqual(kd(), [])

    def _write_tension(self, body: str) -> technique.TechSummary:
        (self.folder / "T_010526_080526.txt").write_text(HEADER + body, encoding="utf-8")
        return technique.build_tech_summary(load_releve(self.folder), None)

    def test_high_voltage_12v(self):
        # Aucune mesure ≥ 14 V dans la relève de test
        s = technique.build_tech_summary(self.releve, None)
        self.assertEqual((s.montage, s.high_threshold), (12, 14.0))
        self.assertEqual(sum(d.high_t for d in s.days), 0)
        # 07/05 : 14.0 V (compté, ≥) et 14.5 V ; 08/05 : 13.99 V (pas compté)
        s = self._write_tension("C2 07 05 26 00 00 C3 07 05 26 36 B0 07 05 26 38 A4 08 05 26 36 A6")
        self.assertEqual(s.montage, 12)
        self.assertEqual([(d.date, d.high_t) for d in s.days],
                         [("08/05/2026", 0), ("07/05/2026", 2), ("06/05/2026", 0)])
        # Répartition : le 06/05 n'a pas de tension, il n'est pas compté ; 08/05 à 0, 07/05 à 2
        stats = {st.key: (st.days, st.total_days, round(st.percent)) for st in s.high_level_stats()}
        self.assertEqual(stats, {"none": (1, 2, 50), "warning": (0, 2, 0), "ok": (1, 2, 50),
                                 "excess": (0, 2, 0)})

    def test_high_voltage_24v(self):
        # 07/05 : 26.0 V et 28.0 V ; 08/05 : 28.5 V -> montage 24 V, seuil 28 V
        s = self._write_tension("C2 07 05 26 00 00 C3 07 05 26 65 90 07 05 26 6D 60 08 05 26 6F 54")
        self.assertEqual((s.montage, s.high_threshold), (24, 28.0))
        self.assertEqual([d.high_t for d in s.days], [1, 1, 0])
        self.assertEqual(technique.detect_montage(19.9), 12)
        self.assertEqual(technique.detect_montage(20.0), 24)
        self.assertIsNone(technique.detect_montage(0))

    def test_high_voltage_color_code(self):
        levels = [technique.high_level(n) for n in range(7)]
        self.assertEqual(levels, ["none", "warning", "ok", "ok", "ok", "excess", "excess"])
        self.assertEqual([technique.high_color(n) for n in (0, 1, 3, 5)], [technique.BLACK, ORANGE, GREEN, RED])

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

    def test_tech_nr_events(self):
        s = technique.build_tech_summary(self.releve, None)
        self.assertEqual([(e.name, e.count, e.days, e.total_days) for e in s.nr_events],
                         [("Délestage Partiel", 2, 1, 3), ("Délestage Total", 1, 1, 3)])
        # Tension batterie 0x0500 = 12.80 V ; 08:00 et 20:00 : deux épisodes
        p = s.nr_events[0]
        self.assertEqual(len(p.episodes), 2)
        self.assertEqual(p.per_day["07/05/2026"].values.described(), "Tension batterie : 12.80 V")
        self.assertEqual(s.nr_event_days, ["06/05/2026", "07/05/2026", "08/05/2026"])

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
        # Les 4 types toujours présents, dans l'ordre fixe
        self.assertEqual([(e.name, e.days, e.total_days, e.count) for e in s.events], [
            ("Crédit Nul", 2, 3, 2), ("Énergie Épuisée", 0, 3, 0), ("Surcharge", 1, 3, 1),
            ("Puissance Dépassée", 0, 3, 0)])
        self.assertEqual(len(s.events[0].episodes), 2)
        self.assertEqual(s.events[2].last, datetime(2026, 5, 8, 11, 0))
        self.assertIsNone(s.events[1].last)
        self.assertEqual(s.event_days, ["06/05/2026", "07/05/2026", "08/05/2026"])
        # Surcharge : courant relevé 3000 mA ; crédit nul : pas de valeur
        self.assertEqual(s.events[2].values.described(), "Courant : 3.00 A")
        self.assertEqual(s.events[0].values.n, 0)
        self.assertEqual(len(s.recharges), 1)
        r = s.recharges[0]
        self.assertEqual((r.date, r.time, r.id_recharge, r.days_added, r.forfait, r.color),
                         ("08/05/2026", "10:00", "5", 30, "ECO", GREEN))

    def test_comm_period_filter(self):
        s = commerciale.build_comm_summary(self.releve, "01", 1)
        self.assertEqual(s.analyzed_days, ["08/05/2026"])
        self.assertEqual(s.consumption.out, 1)
        self.assertEqual([e.name for e in s.events if e.count], ["Crédit Nul", "Surcharge"])
        self.assertEqual(s.event_days, ["08/05/2026"])

    def test_comm_client_without_credit(self):
        # Client 02 : énergie seulement, jours analysés = jours d'énergie
        s = commerciale.build_comm_summary(self.releve, "02", None)
        self.assertEqual(s.credit_message, "Fichier crédit client non disponible")
        self.assertEqual(s.analyzed_days, ["07/05/2026", "08/05/2026"])
        self.assertEqual((s.consumption.with_conso, s.consumption.without_conso), (1, 1))
        self.assertEqual([(e.name, e.days, e.total_days) for e in s.events if e.count], [("Surcharge", 1, 2)])

    def test_event_episodes(self):
        t = lambda d, h, m: datetime(2026, 5, d, h, m)  # noqa: E731
        ev = commerciale.build_event_summary(
            "Puissance Dépassée", [(t(8, 10, 19), 2.0), (t(8, 10, 0), 1.0), (t(8, 10, 5), 1.5),
                                   (t(8, 10, 40), None), (t(9, 9, 0), 0.5)], 10, "#000", "A")
        # 10:00, 10:05, 10:19 : écarts ≤ 15 min, un seul épisode ; 10:40 et le 09/05 à part
        self.assertEqual([(e.start, e.end, e.count) for e in ev.episodes], [
            (t(8, 10, 0), t(8, 10, 19), 3), (t(8, 10, 40), t(8, 10, 40), 1), (t(9, 9, 0), t(9, 9, 0), 1)])
        self.assertEqual((ev.count, ev.days, round(ev.percent)), (5, 2, 20))
        self.assertEqual(ev.longest.duration, timedelta(minutes=19))
        d = ev.per_day["08/05/2026"]
        self.assertEqual((d.count, d.first, d.last), (4, "10:00", "10:40"))
        # Valeurs relevées (None ignoré) : par épisode, par jour et sur la période
        self.assertEqual(ev.episodes[0].values.label(), "moy. 1.50 A (1.00 – 2.00 A)")
        self.assertEqual(ev.episodes[1].values.label(), "")
        self.assertEqual(ev.per_day["09/05/2026"].values.described(), "Courant : 0.50 A")
        self.assertEqual((ev.values.n, ev.values.low, ev.values.high), (4, 0.5, 2.0))
        self.assertEqual([commerciale.format_duration(timedelta(minutes=m)) for m in (0, 12, 327)],
                         ["ponctuel", "12 min", "5 h 27"])
        self.assertEqual(commerciale.event_calendar("30/04/2026", "02/05/2026"),
                         ["30/04/2026", "01/05/2026", "02/05/2026"])

    def test_comm_client_without_data(self):
        s = commerciale.build_comm_summary(self.releve, "05", None)
        self.assertTrue(s.no_data)
        self.assertEqual(s.forfait, "INCONNU")
        self.assertEqual(s.base_wh, 250)


if __name__ == "__main__":
    unittest.main()

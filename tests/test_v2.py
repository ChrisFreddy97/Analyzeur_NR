"""Tests du décodage et des tableaux V2 (données synthétiques).

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
from datetime import datetime
import unittest
from pathlib import Path

from analyzeur_nr.v2.evenements import EVENT_COLORS, STATE_COLORS
from analyzeur_nr.v2 import details
from analyzeur_nr.v2.decoder import (
    ClientEventRow, FileKind, MeasureRow, NrEventRow, RechargeRow, classify_file, parse_text,
)
from analyzeur_nr.v2.details import ALL, SUM, View
from analyzeur_nr.v2.releve import NotAV2Releve, load_releve

HEADER = "=== RELÈVE NanoConnect ===\nDate: 08/05/2026 10:00:00\nNR: 1234\nType: X\n\n=== DONNÉES BRUTES ===\n"
OLD_HEADER = "=== RELEVE NanoR ===\nNR: 1234\n\n=== DONNEES BRUTES ===\n"


class DecoderTest(unittest.TestCase):

    def test_classify_file(self):
        self.assertEqual(classify_file("E03_050526_080526.txt"), (FileKind.ENERGY, "03"))
        self.assertEqual(classify_file("C01_050526_080526.txt"), (FileKind.CREDIT, "01"))
        self.assertEqual(classify_file("T_050526_080526.txt"), (FileKind.TENSION, None))
        self.assertEqual(classify_file("EvNR_050526_080526.txt"), (FileKind.EVNR, None))
        self.assertEqual(classify_file("EC_050526_080526.txt"), (FileKind.EC, None))
        self.assertEqual(classify_file("R_050526_080526.txt"), (FileKind.RECHARGE, None))
        self.assertIsNone(classify_file("forfait_NR1234.txt"))
        self.assertIsNone(classify_file("voltage.txt"))

    def test_energy_hours_are_rebuilt(self):
        # Repère 05/05 09:32, puis 3 valeurs le 05/05, puis changement de jour (00:00)
        raw = ("A2 05 05 26 09 32 A3 05 05 26 04 CF 05 05 26 04 F6 FF FF "
               "05 05 26 05 00 06 05 26 00 2F")
        rows = parse_text(HEADER + raw, FileKind.ENERGY, "26")
        self.assertEqual([(r.date, r.time, r.value) for r in rows], [
            ("05/05/2026", "09:32", 0x04CF),
            ("05/05/2026", "10:32", 0x04F6),
            ("05/05/2026", "11:32", 0x0500),
            ("06/05/2026", "00:00", 0x002F),
        ])
        self.assertTrue(all(isinstance(r, MeasureRow) for r in rows))

    def test_old_header_without_accent(self):
        rows = parse_text(OLD_HEADER + "A2 05 05 26 09 00 A3 05 05 26 00 10", FileKind.ENERGY, "26")
        self.assertEqual(len(rows), 1)

    def test_block_without_marker_needs_expected_year(self):
        raw = "A2 05 05 26 09 00 A3 05 05 26 00 10 06 05 25 00 20"
        rows = parse_text(HEADER + raw, FileKind.ENERGY, "26")
        self.assertEqual(len(rows), 1)  # le bloc de 2025 est rejeté

    def test_credit_above_300_rejected(self):
        raw = "B2 15 09 26 00 00 B3 15 09 26 00 1C 16 09 26 01 F4 17 09 26 00 1A"
        rows = parse_text(HEADER + raw, FileKind.CREDIT, "26")
        self.assertEqual([(r.date, r.value) for r in rows], [("15/09/2026", 28), ("17/09/2026", 26)])

    def test_status_frames_are_ignored(self):
        raw = "B2 15 09 26 00 00 B3 15 09 26 00 1C B7 00 00 00 00 00 00 00 16 09 26 00 1B"
        rows = parse_text(HEADER + raw, FileKind.CREDIT, "26")
        self.assertEqual([r.value for r in rows], [28, 27])

    def test_nr_event(self):
        # D3 : date en hexadécimal (0x0F = 15), état 0x04 = partiel, batterie 0x0528 = 13.2 V
        raw = "D2 15 09 26 08 00 D3 0F 09 26 0A 1E 04 05 28"
        rows = parse_text(HEADER + raw, FileKind.EVNR, "26")
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertIsInstance(r, NrEventRow)
        self.assertEqual((r.date, r.time, r.etat, r.t_batt), ("15/09/2026", "10:30", "Délestage Partiel", "13.2V"))

    def test_client_event(self):
        raw = ("E2 15 09 26 08 00 "
               "E3 15 09 26 10 30 02 18 09 C4 "     # surcharge + puissance dépassée, 2500 mA
               "E3 16 09 26 21 05 03 04 00 96 "     # énergie épuisée, 150 Wh
               "E3 01 01 26 00 00 03 01 00 00")      # date à > 2 jours : ignorée
        rows = parse_text(HEADER + raw, FileKind.EC, "26")
        self.assertEqual(len(rows), 2)
        a, b = rows
        self.assertIsInstance(a, ClientEventRow)
        self.assertEqual((a.client, a.etat, a.courant), ("02", "Surcharge, Puissance Dépassée", "2.5A"))
        self.assertEqual((b.client, b.etat, b.courant), ("03", "Énergie Épuisée", "150 Wh"))

    def test_client_event_page(self):
        # Une page E3 = jusqu'à 7 enregistrements de 9 octets à la suite (l'application ne lit que le 1er)
        rec = "15 09 26 10 {m:02d} 0{c} 11 00 EE "
        raw = "E2 15 09 26 08 00 E3 " + "".join(rec.format(m=k, c=1 + k % 2) for k in range(7))
        raw += "E3 " + rec.format(m=30, c=1) + "FF FF E5 00 00 00"
        rows = parse_text(HEADER + raw, FileKind.EC, "26")
        self.assertEqual(len(rows), 8)
        self.assertEqual([(r.time, r.client) for r in rows[:3]], [("10:00", "01"), ("10:01", "02"), ("10:02", "01")])
        self.assertEqual(rows[-1].time, "10:30")

    def test_client_event_period(self):
        # Avec la période de la relève, un évènement 10 jours plus tard reste valable (le plus récent
        # d'une mémoire circulaire) ; une date hors période est rejetée
        raw = ("E3 15 09 26 10 30 01 11 00 EE 25 09 26 04 50 01 11 00 EE "
               "E3 01 01 26 00 00 03 01 00 00")
        period = (datetime(2026, 9, 1), datetime(2026, 9, 30, 23, 59))
        rows = parse_text(HEADER + raw, FileKind.EC, "26", period)
        self.assertEqual([r.date for r in rows], ["15/09/2026", "25/09/2026"])
        # Sans période : règle de l'application (> 2 jours d'écart avec le précédent : ignoré)
        rows = parse_text(HEADER + raw, FileKind.EC, "26")
        self.assertEqual([r.date for r in rows], ["15/09/2026"])

    def test_recharge(self):
        # F3 : 15/09/26 10:30, type 0x01 (recharge), id 0x0102 = 258, client 3, +30 j, durée 30, forfait 1
        raw = "F2 15 09 26 08 00 F3 0F 09 26 0A 1E 01 01 02 03 1E 1E 01"
        rows = parse_text(HEADER + raw, FileKind.RECHARGE, "26")
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertIsInstance(r, RechargeRow)
        self.assertEqual((r.date, r.time, r.type_code, r.id_recharge, r.client),
                         ("15/09/2026", "10:30", "RECHARGE", "258", "03"))
        self.assertEqual(r.details, "Cl.3 | +30 Cred.")
        self.assertEqual(r.infos, "Durée:30 | ECO")

    def test_no_data_marker(self):
        self.assertEqual(parse_text("pas de données", FileKind.ENERGY, "26"), [])


class ReleveTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "NR1234_050526_080526"
        self.folder.mkdir()
        w = lambda name, body: (self.folder / name).write_text(HEADER + body, encoding="utf-8")
        # Client 01 : 3 valeurs le 05/05 dès 22:00, puis le 06/05 et le 08/05
        w("E01_050526_080526.txt", "A2 05 05 26 22 00 A3 05 05 26 00 10 05 05 26 00 20 "
                                   "06 05 26 00 05 08 05 26 00 07")
        # Client 02 : mêmes horodatages que le client 01 pour la somme
        w("E02_050526_080526.txt", "A2 05 05 26 22 00 A3 05 05 26 00 01 05 05 26 00 02")
        w("T_050526_080526.txt", "C2 08 05 26 10 00 C3 08 05 26 33 0F")  # 13071 mV
        w("EvNR_050526_080526.txt", "D3 05 05 26 0A 00 02 05 00 D3 08 05 26 0B 00 04 05 10")
        w("EC_050526_080526.txt", "E3 08 05 26 10 00 01 01 00 00 E3 08 05 26 11 00 02 08 0B B8")
        w("R_050526_080526.txt", "F3 08 05 26 0A 00 01 00 05 02 07 07 02")
        (self.folder / "forfait_NR1234.txt").write_text("Client 1:ECO\nClient 2:FRIGO\n", encoding="utf-8")
        (self.folder / "voltage.txt").write_text("13.055 V|08/05/2026 10:00:00", encoding="utf-8")
        self.releve = load_releve(self.folder)

    def tearDown(self):
        self._tmp.cleanup()

    def test_folder_info(self):
        r = self.releve
        self.assertEqual((r.nr, r.total_days), ("1234", 4))
        self.assertEqual(r.forfaits, {"01": "ECO", "02": "FRIGO"})
        self.assertEqual(r.voltage_inst, "13.055 V")
        self.assertEqual(r.client_label("02"), "Client 02 - FRIGO")
        self.assertEqual(r.client_label("03"), "Client 03")

    def test_rejects_non_releve_folder(self):
        other = Path(self._tmp.name) / "photos"
        other.mkdir()
        with self.assertRaises(NotAV2Releve):
            load_releve(other)

    def test_energy_client_table_newest_first(self):
        t = details.build_table(self.releve, View.ENERGY, "01", days=None)
        self.assertEqual(t.columns, ["Date", "Heure", "Val (Wh)"])
        self.assertEqual(t.rows, [
            ["08/05/2026", "00:00", "7"],
            ["06/05/2026", "00:00", "5"],
            ["05/05/2026", "23:00", "32"],
            ["05/05/2026", "22:00", "16"],
        ])

    def test_energy_sum(self):
        t = details.build_table(self.releve, View.ENERGY, SUM, days=None)
        self.assertEqual(t.rows[-2:], [["05/05/2026", "23:00", "34"], ["05/05/2026", "22:00", "17"]])

    def test_period_filter(self):
        # 1 jour : fin (08/05 23:59:59) − 24 h -> seules les données du 08/05 restent
        t = details.build_table(self.releve, View.ENERGY, "01", days=1)
        self.assertEqual([r[0] for r in t.rows], ["08/05/2026"])
        p = details.displayed_period(self.releve, 7)
        self.assertEqual((p.days, p.label()), (4, "Période : 05/05/2026 au 08/05/2026"))

    def test_period_buttons_follow_releve_length(self):
        def enabled(start_day: int, end_day: int, month_end: int = 5) -> list[str]:
            self.releve.start = self.releve.start.replace(month=5, day=start_day)
            self.releve.end = self.releve.end.replace(month=month_end, day=end_day)
            return [label for label, d in details.PERIOD_FILTERS if details.period_enabled(self.releve, d)]

        # Relève de 4 jours : 7 j (qui la couvre) et Tout
        self.assertEqual(enabled(5, 8), ["7 j", "Tout"])
        self.assertEqual(details.valid_period(self.releve, 30), 7)
        self.assertIsNone(details.valid_period(self.releve, None))
        # 7 jours : 14, 30, 60 et 90 j grisés
        self.assertEqual(enabled(2, 8), ["7 j", "Tout"])
        # 30 jours : 30 j la couvre, 60 et 90 j grisés
        self.assertEqual(enabled(1, 30), ["7 j", "14 j", "30 j", "Tout"])
        # 32 jours (01/05 au 01/06) : 60 j pour la voir en entier, 90 j grisé
        self.assertEqual(enabled(1, 1, month_end=6), ["7 j", "14 j", "30 j", "60 j", "Tout"])

    def test_tension(self):
        t = details.build_table(self.releve, View.TENSION, days=None)
        self.assertEqual(t.rows, [["08/05/2026", "10:00", "13.1"]])

    def test_missing_credit_file(self):
        t = details.build_table(self.releve, View.CREDIT, "01", days=None)
        self.assertEqual(t.rows, [])
        self.assertEqual(t.empty_message, "Pas de fichier de crédit pour le client 01")

    def test_nr_events_and_state_filter(self):
        t = details.build_table(self.releve, View.EVNR, days=None)
        self.assertEqual([r[2] for r in t.rows], ["Délestage Partiel", "Délestage Total"])
        # Une couleur par type d'évènement (palette commune)
        self.assertEqual((t.colors[(0, 2)], t.colors[(1, 2)]),
                         (EVENT_COLORS["Délestage Partiel"], EVENT_COLORS["Délestage Total"]))
        t = details.build_table(self.releve, View.EVNR, days=None, state="Délestage Total")
        self.assertEqual(len(t.rows), 1)

    def test_client_events_filters(self):
        t = details.build_table(self.releve, View.EC, days=None)
        self.assertEqual([r[2:] for r in t.rows], [["Cl. 02", "Surcharge", "3.0A"], ["Cl. 01", "ACTIF", "0.0A"]])
        self.assertEqual((t.colors[(0, 3)], t.colors[(1, 3)]), (EVENT_COLORS["Surcharge"], STATE_COLORS["ACTIF"]))
        # « ACTIF » ne doit pas retenir « INACTIF » et inversement
        self.assertEqual(len(details.build_table(self.releve, View.EC, days=None, state="INACTIF").rows), 0)
        self.assertEqual(len(details.build_table(self.releve, View.EC, days=None, client_filter="02").rows), 1)

    def test_recharges(self):
        t = details.build_table(self.releve, View.RECHARGE, days=None)
        self.assertEqual(t.rows, [["08/05/2026", "10:00", "RECHARGE", "5", "Cl.2 | +7 Cred.", "Durée:7 | ECLAIRAGE"]])
        self.assertEqual(len(details.build_table(self.releve, View.RECHARGE, days=None, client_filter="01").rows), 0)


if __name__ == "__main__":
    unittest.main()

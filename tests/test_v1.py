"""Relèves V1 : chargement, conversion en relève V2 et analyses V2 (données fabriquées)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from analyzeur_nr.v1.conversion import load_v1_as_v2
from analyzeur_nr.v1.releve import NotAV1Releve, is_v1_name, load_releve_v1
from analyzeur_nr.v2 import details, horaire
from analyzeur_nr.v2.constants import forfait_name, is_unknown_forfait
from analyzeur_nr.v2.commerciale import build_comm_summary
from analyzeur_nr.v2.decoder import ClientEventRow, NrEventRow, RechargeRow
from analyzeur_nr.v2.details import View
from analyzeur_nr.v2.technique import build_tech_summary

FILES = {
    "ENERGIE/ENERGIE1.txt": [
        "E;2025-05-08 10:00:00;10;20;0;0;0;0",
        "E;2025-05-08 20:00:00;30;25;0;0;0;0",
        "E;2025-05-09 10:00:00;40;0;0;0;0;0",
        "E;2025-05-07 10:00:00;213.92;213.92;0.5;0;0;0",     # décimales : arrondies au Wh
    ],
    "ENERGIE/ENERGIE2.txt": ["E;2025-05-01 12:00:00;5;5;0;0;0;0"],
    "TENS/TENS1.txt": [
        "T;2025-05-08 10:00:00;12.5;12.0;13.0",
        "T;2025-05-08 19:30:00;11.8;11.6;12.0",
        "T;2025-05-09 10:00:00;12.9;12.4;14.1",
    ],
    "EVENT/EVENT1.txt": [
        "E;2025-05-08 19:00:00;Delestage partiel;740;11.30;1",
        "E;2025-05-09 03:00:00;Delestage total;740;10.90;1",
        "E;2025-05-09 11:00:01;SuspendP;742;14.00;1",
        "E;2025-05-09 12:00:00;SuspendE;741;48;1",
        "E;2025-05-08 18:00:00;CreditNul;741;0;1",
    ],
    "SOLDE/SOLDE1.txt": [
        "S;2025-05-08 00:00:00;5;10;0;0;0;0",
        "S;2025-05-09 00:00:00;4;9;0;0;0;0",
    ],
    "RECHARGE/RECHARGE1.txt": [
        "R;2025-05-08 20:00:00;1234;Achat;Réussi;1;55;30;1",
        "R;2025-05-01 09:00:00;1234;Achat;Réussi;2;56;3;14",
        "R;2025-05-02 09:00:00;9999;Achat;Echec;3;57;7;1",
        # Client 01 : recharge réussie plus ancienne (FRIGO) puis plus récente (ECO) -> ECO
        "R;2025-04-20 09:00:00;1111;Achat;Réussi;1;50;30;14",
        # Client 02 : un échec plus récent ne remplace pas la dernière recharge réussie
        "R;2025-05-05 09:00:00;2222;Achat;Echec;2;58;7;4",
    ],
    "forfait_NR74.txt": ["Client 4:CONGEL", "Client 5:Inconnu", "Client 1:PRENIUM"],
    "FONC/FONC1.txt": ["F;2025-05-08 02:00:00;Reboot;Quotidien;0;12.5"],
    # Horloge du contrôleur déréglée : dates en 2000 ou 2010, fausses, à ignorer
    "ENERGIE/ENERGIE3.txt": ["E;2000-01-01 00:00:00;99;99;0;0;0;0", "E;2010-01-01 05:00:00;99;0;0;0;0;0",
                             "E;2016-12-31 23:00:00;99;0;0;0;0;0"],
    "TENS/TENS2.txt": ["T;2000-01-01 01:00:00;12.0;11.0;13.0"],
    "EVENT/EVENT2.txt": ["E;2010-03-01 19:00:00;Delestage total;740;10.00;1"],
}


class V1Test(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "NR74"
        for rel, lines in FILES.items():
            f = self.folder / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.r = load_v1_as_v2(self.folder)

    def tearDown(self):
        self._tmp.cleanup()

    def test_folder_name(self):
        self.assertTrue(is_v1_name("NR12"))
        for bad in ("NR12_010526_080526", "nr12", "NR", "NR12 copie"):
            self.assertFalse(is_v1_name(bad), bad)
        wrong = Path(self._tmp.name) / "NR74_010525_090525"
        self.folder.rename(wrong)
        with self.assertRaises(NotAV1Releve) as ctx:
            load_releve_v1(wrong)
        self.assertIn("NR suivi du numéro", str(ctx.exception))
        empty = Path(self._tmp.name) / "NR75"
        empty.mkdir()
        with self.assertRaises(NotAV1Releve):
            load_releve_v1(empty)

    def test_conversion(self):
        r = self.r
        self.assertEqual((r.version, r.nr), ("V1", "74"))
        self.assertEqual((f"{r.start:%d/%m/%Y}", f"{r.end:%d/%m/%Y}", r.total_days), ("01/05/2025", "09/05/2025", 9))
        self.assertEqual([(x.date, x.time, x.value) for x in r.rows("E01")],
                         [("01/05/2025", "12:00", 5), ("07/05/2025", "10:00", 214), ("08/05/2025", "10:00", 10), ("08/05/2025", "20:00", 30),
                          ("09/05/2025", "10:00", 40)])
        self.assertEqual([x.value for x in r.rows("C02")], [10, 9])
        # Tension : instantanée, min, max (mV)
        self.assertEqual([(x.value, x.low, x.high) for x in r.rows("T")],
                         [(12500, 12000, 13000), (11800, 11600, 12000), (12900, 12400, 14100)])
        nr = r.rows("EvNR")
        self.assertTrue(all(isinstance(x, NrEventRow) for x in nr))
        self.assertEqual([(x.etat, x.voltage, x.t_batt) for x in nr],
                         [("Délestage Partiel", 11.3, "11.3V"), ("Délestage Total", 10.9, "10.9V")])
        ec = r.rows("EC")
        self.assertTrue(all(isinstance(x, ClientEventRow) for x in ec))
        self.assertEqual([(x.client, x.etat, x.courant, x.value, x.unit) for x in ec], [
            ("01", "Crédit Nul", "", None, ""),
            ("02", "Puissance Dépassée", "14.0A", 14.0, "A"),
            ("01", "Énergie Épuisée", "48 Wh", 48.0, "Wh"),
        ])
        rech = r.rows("R")
        self.assertTrue(all(isinstance(x, RechargeRow) for x in rech))
        self.assertEqual([(x.client, x.is_recharge, x.details, x.infos) for x in rech][1:4], [
            ("02", True, "Cl.2 | +3 Cred.", "Code:1234 | FRIGO"),
            ("03", False, "Cl.3 | +7 Cred.", "Code:9999 | ECO"),
            ("02", False, "Cl.2 | +7 Cred.", "Code:2222 | MULTIMEDIA"),
        ])

    def test_false_dates_ignored(self):
        r = self.r
        self.assertEqual(f"{r.start:%d/%m/%Y}", "01/05/2025")          # pas le 01/01/2000
        all_rows = [x for rows in r.data.values() for x in rows]
        self.assertFalse([x for x in all_rows if x.ts.year < 2017])
        self.assertEqual(r.ignored_rows, 5)                              # tout ce qui est avant 2017

    def test_energy_rounded(self):
        e7 = [x.value for x in self.r.rows("E01") if x.date == "07/05/2025"]
        self.assertEqual(e7, [214])
        self.assertIsInstance(e7[0], int)
        self.assertEqual([x.value for x in self.r.rows("E03") if x.date == "07/05/2025"], [1])   # 0.5 -> 1
        t = build_tech_summary(self.r, None)
        d7 = next(d for d in t.days if d.date == "07/05/2025")
        self.assertEqual(d7.sum_max_e, 429)

    def test_client_forfaits(self):
        # Règle de l'application : recharge réussie la plus récente (toutes dates), sinon la plus
        # récente même en échec, sinon fichier forfait_NR (sauf « Inconnu »)
        r = self.r
        self.assertEqual({c: r.forfaits.get(c) for c in ("01", "02", "03", "04", "05", "06")},
                         {"01": "ECO", "02": "FRIGO", "03": "ECO", "04": "CONGEL", "05": None, "06": None})
        self.assertEqual(r.forfait_sources["01"], "Dernière recharge du 08/05/2025")
        self.assertEqual(r.forfait_sources["03"], "Dernière recharge (non réussie) du 02/05/2025")
        self.assertEqual(r.forfait_sources["04"], "Fichier forfait du NR")
        self.assertEqual((r.client_label("02"), r.client_label("05")), ("Client 02 - FRIGO", "Client 05"))
        c = build_comm_summary(r, "04", None)
        self.assertEqual((c.forfait, c.base_wh, c.forfait_source), ("CONGEL", 1250, "Fichier forfait du NR"))
        self.assertTrue(r.has_file("R") and r.has_file("EC") and not r.has_file("E03_absent"))

    def test_unknown_forfait(self):
        # Code absent de la table ou pas de forfait : « INCONNU », en rouge dans les recharges
        self.assertEqual(forfait_name(99), "INCONNU")
        self.assertTrue(all(is_unknown_forfait(x) for x in ("", "--", "Inconnu", "INCONNU")))
        self.assertEqual(build_comm_summary(self.r, "05", None).forfait, "INCONNU")
        f = self.folder / "RECHARGE" / "RECHARGE2.txt"
        f.write_text("R;2025-05-09 09:00:00;3333;Achat;Réussi;6;59;7;99\n", encoding="utf-8")
        r = load_v1_as_v2(self.folder)
        self.assertEqual(build_comm_summary(r, "06", None).recharges[0].forfait, "INCONNU")
        tbl = details.build_table(r, View.RECHARGE, "06", None, details.ALL, details.ALL)
        self.assertEqual((tbl.rows[0][5], tbl.colors[(0, 5)]), ("Code:3333 | INCONNU", details.RED))

    def test_v2_analyses_on_v1(self):
        t = build_tech_summary(self.r, 7)
        self.assertEqual([(d.date, d.sum_max_e) for d in t.days if d.has_e][:2],
                         [("09/05/2025", 40), ("08/05/2025", 55)])
        self.assertEqual((t.partiel.occurrences, t.total.occurrences), (1, 1))
        # Par jour : min des min, max des max, moyenne des valeurs instantanées
        d8 = next(d for d in t.days if d.date == "08/05/2025")
        self.assertEqual((d8.min_t, round(d8.avg_t, 2), d8.max_t), (11.6, 12.15, 13.0))
        tens = details.build_table(self.r, View.TENSION, "01", None, details.ALL, details.ALL)
        self.assertEqual(tens.columns, ["Date", "Heure", "Val (V)", "Min (V)", "Max (V)"])
        self.assertEqual(tens.rows[0], ["09/05/2025", "10:00", "12.90", "12.40", "14.10"])
        c = build_comm_summary(self.r, "01", 7)
        self.assertEqual((c.forfait, c.base_wh), ("ECO", 50))
        self.assertEqual({e.name: e.count for e in c.events}["Énergie Épuisée"], 1)
        self.assertEqual([x.days_added for x in c.recharges], [30])
        self.assertEqual((c.habit.total, c.habit.counts, c.habit.main, c.habit.avg_interval), (1, (0, 0, 1), 2, None))
        tbl = details.build_table(self.r, View.EC, "01", None, details.ALL, details.ALL)
        self.assertEqual(len(tbl.rows), 3)
        self.assertTrue(horaire.energy_dates(self.r))

    def test_period_filters(self):
        self.assertEqual(details.period_filters(self.r), details.PERIOD_FILTERS_V1)
        self.assertNotIn(None, [d for _, d in details.PERIOD_FILTERS_V1])
        self.assertEqual(max(d for _, d in details.PERIOD_FILTERS_V1), 365)   # 1 an au plus
        self.assertFalse(details.period_enabled(self.r, None))                 # pas de « Tout »
        self.assertTrue(details.period_enabled(self.r, 14))                    # couvre les 9 jours
        self.assertFalse(details.period_enabled(self.r, 30))


if __name__ == "__main__":
    unittest.main()

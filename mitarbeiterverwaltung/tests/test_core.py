import os
import sys
import tempfile
import unittest
from datetime import date, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from mva import dateien
from mva.berechnung import Rechner, abrechnung
from mva.db import DB
from mva.feiertage import feiertage, ostersonntag


class Feiertage(unittest.TestCase):
    def test_ostern(self):
        self.assertEqual(ostersonntag(2024), date(2024, 3, 31))
        self.assertEqual(ostersonntag(2025), date(2025, 4, 20))
        self.assertEqual(ostersonntag(2026), date(2026, 4, 5))

    def test_bewegliche(self):
        f = feiertage(2025, "NW")
        self.assertEqual(f[date(2025, 4, 18)], "Karfreitag")
        self.assertEqual(f[date(2025, 5, 29)], "Christi Himmelfahrt")
        self.assertEqual(f[date(2025, 6, 9)], "Pfingstmontag")
        self.assertEqual(f[date(2025, 6, 19)], "Fronleichnam")
        self.assertNotIn(date(2025, 10, 31), f)
        self.assertEqual(feiertage(2025, "SN")[date(2025, 11, 19)], "Buß- und Bettag")
        self.assertIn(date(2025, 10, 31), feiertage(2025, "SN"))


class Berechnung(unittest.TestCase):
    def setUp(self):
        self.r = Rechner({"bundesland": "NW"})

    def test_nachtschicht_werktag(self):
        # Mo 22:00 - Di 06:00, 8 h, davon alle in Nacht, 10 EUR
        s = self.r.schicht(date(2025, 3, 3), time(22), time(6), 0, 10.0)
        self.assertAlmostEqual(s["std"], 8)
        self.assertAlmostEqual(s["nacht_std"], 8)
        self.assertAlmostEqual(s["z_nacht"], 8 * 10 * 0.25)
        self.assertAlmostEqual(s["z_tag"], 0)

    def test_sonntag_nacht_addiert(self):
        # Sa 22:00 - So 06:00: Samstag 2 h Nacht, Sonntag 6 h Nacht+Sonntag
        s = self.r.schicht(date(2025, 3, 1), time(22), time(6), 0, 10.0)
        self.assertAlmostEqual(s["sonntag_std"], 6)
        self.assertAlmostEqual(s["z_nacht"], 8 * 10 * 0.25)
        self.assertAlmostEqual(s["z_tag"], 6 * 10 * 0.5)

    def test_folgetag_bis_4(self):
        # So 22:00 - Mo 06:00: Montag 0-4 Uhr zählt noch als Sonntag
        s = self.r.schicht(date(2025, 3, 2), time(22), time(6), 0, 10.0)
        self.assertAlmostEqual(s["sonntag_std"], 2 + 4)
        r2 = Rechner({"folgetag_bis_4": False})
        s2 = r2.schicht(date(2025, 3, 2), time(22), time(6), 0, 10.0)
        self.assertAlmostEqual(s2["sonntag_std"], 2)

    def test_feiertag_und_hoch(self):
        s = self.r.schicht(date(2025, 12, 25), time(0), time(8), 0, 10.0)
        self.assertAlmostEqual(s["z_tag"], 8 * 10 * 1.5)
        s = self.r.schicht(date(2025, 10, 3), time(0), time(8), 0, 10.0)
        self.assertAlmostEqual(s["z_tag"], 8 * 10 * 1.25)
        self.assertIn("Einheit", s["hinweis"])

    def test_heiligabend_silvester(self):
        s = self.r.schicht(date(2025, 12, 24), time(12), time(18), 0, 10.0)
        self.assertAlmostEqual(s["feiertag_std"], 4)
        self.assertAlmostEqual(s["z_tag"], 4 * 10 * 1.5)
        s = self.r.schicht(date(2025, 12, 31), time(20), time(2), 0, 10.0)
        # 31.12. 20-24 Silvester 125 %, 1.1. 0-2 Neujahr 125 %
        self.assertAlmostEqual(s["z_tag"], 6 * 10 * 1.25)

    def test_pause_anteilig(self):
        s = Rechner({"pause_modus": "anteilig"}).schicht(date(2025, 3, 3), time(22), time(6), 60, 10.0)
        self.assertAlmostEqual(s["std"], 7)
        self.assertAlmostEqual(s["grund"], 70)
        self.assertAlmostEqual(s["nacht_std"], 7)

    def test_stundenzettel_21_bis_6(self):
        # Vorlage: 21-6 Uhr, 1 h Pause -> 8 Std., Nachtzuschlag 22-6 = 8 Std.
        s = self.r.schicht(date(2025, 3, 3), time(21), time(6), 60, 10.0)
        self.assertAlmostEqual(s["std"], 8)
        self.assertAlmostEqual(s["nacht_std"], 8)
        self.assertEqual(s["nacht_zeit"], "22:00–06:00")

    def test_pause_sonntag_zuerst_ohne_nacht(self):
        # So 21-06 mit 1 h Pause: Pause aus 21-22 (kein Nachtzuschlag) -> 8 Nacht-Std.
        s = self.r.schicht(date(2025, 3, 2), time(21), time(6), 60, 10.0)
        self.assertAlmostEqual(s["nacht_std"], 8)

    def test_nachtzeit_mehrere_abschnitte(self):
        s = self.r.schicht(date(2025, 3, 3), time(4), time(23), 0, 10.0)
        self.assertEqual(s["nacht_zeit"], "04:00–06:00; 22:00–23:00")

    def test_abwesenheit_ohne_feiertage(self):
        tage = self.r.abwesenheitstage(date(2025, 4, 14), date(2025, 4, 22))  # Karfreitag+Ostermo
        self.assertEqual(len(tage), 5)  # Mo-Do 14.-17., Di 22.


class Persistenz(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = DB(os.path.join(self.tmp, "t.db"))
        self.a = self.db.add_mitarbeiter("Anna", lohn=12.0, ab=date(2025, 1, 1))
        self.db.add_lohn(self.a, date(2025, 6, 1), 14.0)

    def test_abrechnung(self):
        self.db.add_zeit(self.a, date(2025, 5, 5), time(22), time(6), 0)
        self.db.add_zeit(self.a, date(2025, 6, 5), time(22), time(6), 0)
        self.db.add_abwesenheit(self.a, "Urlaub", date(2025, 6, 9), date(2025, 6, 13))
        r = Rechner()
        hist = [(h["ab"], h["stundenlohn"]) for h in self.db.lohn_historie(self.a)]
        ma = {"soll_std_tag": 8}
        mai = abrechnung(r, ma, hist, self.db.zeiten(date(2025, 5, 1), date(2025, 5, 31)), [], 2025, 5)
        self.assertAlmostEqual(mai["grund"], 8 * 12)
        jun = abrechnung(r, ma, hist, self.db.zeiten(date(2025, 6, 1), date(2025, 6, 30)),
                         self.db.abwesenheiten(), 2025, 6)
        self.assertAlmostEqual(jun["grund"], 8 * 14)
        self.assertEqual(jun["urlaub_tage"], 4)  # 9.6. Pfingstmontag frei
        self.assertAlmostEqual(jun["urlaub_eur"], 4 * 8 * 14)
        # Juni 2025 NW: 21 Werktage - Pfingstmontag - Fronleichnam = 19, 4 Urlaub -> 15 * 8 Soll
        self.assertAlmostEqual(jun["soll_std"], 15 * 8)
        self.assertAlmostEqual(jun["ueber_std"], 8 - 15 * 8)
        self.assertAlmostEqual(mai["verpflegung"], 0)  # 8 h Dienst, nicht mehr als 8
        self.db.add_zeit(self.a, date(2025, 5, 6), time(21), time(6), 60)
        mai = abrechnung(r, ma, hist, self.db.zeiten(date(2025, 5, 1), date(2025, 5, 31)), [], 2025, 5)
        self.assertAlmostEqual(mai["verpflegung"], 14)
        self.assertAlmostEqual(mai["gesamt"], mai["brutto"] + 14)

    def test_roundtrip_formate(self):
        self.db.add_zeit(self.a, date(2025, 5, 5), time(22), time(6), 30, "Test; mit Semikolon")
        e = self.db.zeiten(date(2025, 5, 1), date(2025, 5, 31))
        self.assertEqual(len(dateien.KOPF_ZEITEN), len(dateien.zeilen_stundenliste(
            e, {self.a: "Anna"}, Rechner(), {self.a: []})[0]))
        zeilen = dateien.zeilen_stundenliste(e, {self.a: "Anna"}, Rechner(), {self.a: []})
        for ext in (".csv", ".xls", ".xlsx"):
            p = os.path.join(self.tmp, "liste" + ext)
            dateien.schreibe_tabelle(p, dateien.KOPF_ZEITEN, zeilen)
            daten, fehler = dateien.lese_stundenliste(p)
            self.assertEqual(fehler, [], ext)
            self.assertEqual(len(daten), 1, ext)
            d = daten[0]
            self.assertEqual((d["name"], d["datum"], d["beginn"], d["ende"], d["pause"], d["notiz"]),
                             ("Anna", date(2025, 5, 5), time(22), time(6), 30, "Test; mit Semikolon"), ext)

    def test_import_fehler(self):
        p = os.path.join(self.tmp, "x.csv")
        with open(p, "w", encoding="cp1252") as f:
            f.write("Datum;Beginn;Ende\n05.05.2025;22:00;06:00\nquatsch;22:00;06:00\n")
        daten, fehler = dateien.lese_stundenliste(p)
        self.assertEqual(len(daten), 1)
        self.assertEqual(len(fehler), 1)


if __name__ == "__main__":
    unittest.main()


class Zettel(unittest.TestCase):
    def test_stundenzettel(self):
        from mva import stundenzettel
        db = DB(os.path.join(tempfile.mkdtemp(), "z.db"))
        a = db.add_mitarbeiter("Anna Schmidt", lohn=12.0, ab=date(2026, 1, 1))
        for d in (2, 3, 4):
            db.add_zeit(a, date(2026, 3, d), time(21), time(6), 60, "", "Stade")
        e = abrechnung(Rechner(), {"soll_std_tag": 8}, [(date(2026, 1, 1), 12.0)],
                       db.zeiten(date(2026, 3, 1), date(2026, 3, 31)), [], 2026, 3)
        self.assertEqual(e["details"][0]["ort"], "Stade")
        b = stundenzettel.blatt({"name": "Anna Schmidt", "strasse": "Hauptstr. 1", "plzort": "21640 Stade"},
                                e, 2026, 3, 8)
        p = tempfile.mkdtemp()
        for ext in (".xlsx", ".xls"):
            stundenzettel.schreibe(os.path.join(p, "z" + ext), [("Anna Schmidt", b), ("Anna Schmidt", b)])
        from openpyxl import load_workbook
        ws = load_workbook(os.path.join(p, "z.xlsx")).worksheets[1]
        self.assertEqual(ws["C2"].value, "Schmidt")
        self.assertEqual((ws["I2"].value, ws["I3"].value), ("Hauptstr. 1", "21640 Stade"))
        self.assertEqual(ws["C5"].value, "Stade")
        self.assertEqual(ws["L5"].value, 8.0)
        self.assertEqual(ws["M5"].value, "22:00–06:00")
        self.assertEqual(ws["K5"].value, 14.0)
        self.assertEqual(ws["K27"].value, 42.0)
        import xlrd
        self.assertEqual(xlrd.open_workbook(os.path.join(p, "z.xls")).sheet_by_index(0).cell_value(4, 2), "Stade")

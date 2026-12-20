"""SQLite-Speicherung (eine Datei, kein Server nötig)."""
import json
import os
import sqlite3
import sys
from datetime import date

from .berechnung import DEFAULTS
from .util import parse_datum, parse_zeit, fmt_zeit

TYPEN = ("Urlaub", "Krank", "Unbezahlt")


def datenordner():
    basis = os.environ.get("MVA_DATA")
    if not basis:
        if sys.platform.startswith("win"):
            basis = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                                 "Mitarbeiterverwaltung")
        else:
            basis = os.path.join(os.path.expanduser("~"), ".mitarbeiterverwaltung")
    os.makedirs(basis, exist_ok=True)
    return basis


SCHEMA = """
CREATE TABLE IF NOT EXISTS mitarbeiter(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  soll_std_tag REAL NOT NULL DEFAULT 8, urlaub_anspruch REAL NOT NULL DEFAULT 30,
  aktiv INTEGER NOT NULL DEFAULT 1, notiz TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS lohn(
  id INTEGER PRIMARY KEY, ma_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
  ab TEXT NOT NULL, stundenlohn REAL NOT NULL);
CREATE TABLE IF NOT EXISTS zeiten(
  id INTEGER PRIMARY KEY, ma_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
  datum TEXT NOT NULL, beginn TEXT NOT NULL, ende TEXT NOT NULL,
  pause INTEGER NOT NULL DEFAULT 0, notiz TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_zeiten ON zeiten(ma_id, datum);
CREATE TABLE IF NOT EXISTS abwesenheit(
  id INTEGER PRIMARY KEY, ma_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
  typ TEXT NOT NULL, von TEXT NOT NULL, bis TEXT NOT NULL, notiz TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS urlaub_konto(
  ma_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
  jahr INTEGER NOT NULL, anspruch REAL, uebertrag REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(ma_id, jahr));
CREATE TABLE IF NOT EXISTS einstellungen(key TEXT PRIMARY KEY, value TEXT);
"""


class DB:
    def __init__(self, pfad=None):
        self.pfad = pfad or os.path.join(datenordner(), "daten.db")
        self.con = sqlite3.connect(self.pfad)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(SCHEMA)
        spalten = [r["name"] for r in self.con.execute("PRAGMA table_info(mitarbeiter)")]
        for neu in ("strasse", "plzort"):
            if neu not in spalten:
                self.con.execute(f"ALTER TABLE mitarbeiter ADD COLUMN {neu} TEXT DEFAULT ''")
        if "einsatzort" not in [r["name"] for r in self.con.execute("PRAGMA table_info(zeiten)")]:
            self.con.execute("ALTER TABLE zeiten ADD COLUMN einsatzort TEXT DEFAULT ''")
        self.con.commit()

    def close(self):
        self.con.close()

    def _rows(self, sql, *a):
        return [dict(r) for r in self.con.execute(sql, a)]

    def _exec(self, sql, *a):
        cur = self.con.execute(sql, a)
        self.con.commit()
        return cur.lastrowid

    # -- Einstellungen ----------------------------------------------------
    def einstellungen(self):
        s = dict(DEFAULTS)
        for r in self.con.execute("SELECT key,value FROM einstellungen"):
            if r["key"] in s:
                s[r["key"]] = json.loads(r["value"])
        return s

    def set_einstellungen(self, werte):
        for k, v in werte.items():
            self.con.execute("INSERT OR REPLACE INTO einstellungen VALUES(?,?)", (k, json.dumps(v)))
        self.con.commit()

    # -- Mitarbeiter ------------------------------------------------------
    def mitarbeiter(self):
        return self._rows("SELECT * FROM mitarbeiter ORDER BY aktiv DESC, name COLLATE NOCASE")

    def mitarbeiter_nach_name(self):
        return {m["name"].lower(): m for m in self.mitarbeiter()}

    def add_mitarbeiter(self, name, soll=8.0, anspruch=30.0, aktiv=True, notiz="", lohn=0.0, ab=None,
                        strasse="", plzort=""):
        i = self._exec("INSERT INTO mitarbeiter(name,soll_std_tag,urlaub_anspruch,aktiv,notiz,strasse,plzort) "
                       "VALUES(?,?,?,?,?,?,?)", name, soll, anspruch, int(aktiv), notiz, strasse, plzort)
        self.add_lohn(i, ab or date(date.today().year, 1, 1), lohn)
        return i

    def update_mitarbeiter(self, i, name, soll, anspruch, aktiv, notiz, strasse="", plzort=""):
        self._exec("UPDATE mitarbeiter SET name=?,soll_std_tag=?,urlaub_anspruch=?,aktiv=?,notiz=?,"
                   "strasse=?,plzort=? WHERE id=?", name, soll, anspruch, int(aktiv), notiz, strasse, plzort, i)

    def del_mitarbeiter(self, i):
        self._exec("DELETE FROM mitarbeiter WHERE id=?", i)

    # -- Lohn -------------------------------------------------------------
    def lohn_historie(self, ma_id):
        return [dict(r, ab=parse_datum(r["ab"])) for r in self.con.execute(
            "SELECT * FROM lohn WHERE ma_id=? ORDER BY ab", (ma_id,))]

    def add_lohn(self, ma_id, ab, stundenlohn):
        self._exec("DELETE FROM lohn WHERE ma_id=? AND ab=?", ma_id, ab.isoformat())
        self._exec("INSERT INTO lohn(ma_id,ab,stundenlohn) VALUES(?,?,?)",
                   ma_id, ab.isoformat(), stundenlohn)

    def del_lohn(self, i):
        self._exec("DELETE FROM lohn WHERE id=?", i)

    # -- Zeiten -----------------------------------------------------------
    @staticmethod
    def _zeit_row(r):
        return dict(r, datum=parse_datum(r["datum"]), beginn=parse_zeit(r["beginn"]),
                    ende=parse_zeit(r["ende"]))

    def zeiten(self, von, bis, ma_id=None):
        sql = "SELECT * FROM zeiten WHERE datum BETWEEN ? AND ?"
        args = [von.isoformat(), bis.isoformat()]
        if ma_id:
            sql += " AND ma_id=?"
            args.append(ma_id)
        sql += " ORDER BY datum, beginn, ma_id"
        return [self._zeit_row(r) for r in self.con.execute(sql, args)]

    def zeit(self, i):
        return self._zeit_row(self.con.execute("SELECT * FROM zeiten WHERE id=?", (i,)).fetchone())

    def zeit_vorhanden(self, ma_id, datum, beginn, ende):
        return self.con.execute(
            "SELECT 1 FROM zeiten WHERE ma_id=? AND datum=? AND beginn=? AND ende=?",
            (ma_id, datum.isoformat(), fmt_zeit(beginn), fmt_zeit(ende))).fetchone() is not None

    def add_zeit(self, ma_id, datum, beginn, ende, pause=0, notiz="", einsatzort=""):
        return self._exec("INSERT INTO zeiten(ma_id,datum,beginn,ende,pause,notiz,einsatzort) "
                          "VALUES(?,?,?,?,?,?,?)", ma_id, datum.isoformat(), fmt_zeit(beginn),
                          fmt_zeit(ende), int(pause), notiz, einsatzort)

    def update_zeit(self, i, ma_id, datum, beginn, ende, pause, notiz, einsatzort=""):
        self._exec("UPDATE zeiten SET ma_id=?,datum=?,beginn=?,ende=?,pause=?,notiz=?,einsatzort=? "
                   "WHERE id=?", ma_id, datum.isoformat(), fmt_zeit(beginn), fmt_zeit(ende), int(pause),
                   notiz, einsatzort, i)

    def del_zeit(self, i):
        self._exec("DELETE FROM zeiten WHERE id=?", i)

    # -- Abwesenheiten ----------------------------------------------------
    @staticmethod
    def _abw_row(r):
        return dict(r, von=parse_datum(r["von"]), bis=parse_datum(r["bis"]))

    def abwesenheiten(self, ma_id=None, jahr=None):
        sql, args = "SELECT * FROM abwesenheit WHERE 1=1", []
        if ma_id:
            sql += " AND ma_id=?"
            args.append(ma_id)
        if jahr:
            sql += " AND von<=? AND bis>=?"
            args += [date(jahr, 12, 31).isoformat(), date(jahr, 1, 1).isoformat()]
        sql += " ORDER BY von, ma_id"
        return [self._abw_row(r) for r in self.con.execute(sql, args)]

    def abwesenheit(self, i):
        return self._abw_row(self.con.execute("SELECT * FROM abwesenheit WHERE id=?", (i,)).fetchone())

    def add_abwesenheit(self, ma_id, typ, von, bis, notiz=""):
        return self._exec("INSERT INTO abwesenheit(ma_id,typ,von,bis,notiz) VALUES(?,?,?,?,?)",
                          ma_id, typ, von.isoformat(), bis.isoformat(), notiz)

    def update_abwesenheit(self, i, ma_id, typ, von, bis, notiz):
        self._exec("UPDATE abwesenheit SET ma_id=?,typ=?,von=?,bis=?,notiz=? WHERE id=?",
                   ma_id, typ, von.isoformat(), bis.isoformat(), notiz, i)

    def del_abwesenheit(self, i):
        self._exec("DELETE FROM abwesenheit WHERE id=?", i)

    # -- Urlaubskonto -----------------------------------------------------
    def konto(self, ma_id, jahr):
        r = self.con.execute("SELECT anspruch,uebertrag FROM urlaub_konto WHERE ma_id=? AND jahr=?",
                             (ma_id, jahr)).fetchone()
        m = self.con.execute("SELECT urlaub_anspruch FROM mitarbeiter WHERE id=?", (ma_id,)).fetchone()
        anspruch = r["anspruch"] if r and r["anspruch"] is not None else m["urlaub_anspruch"]
        return anspruch, (r["uebertrag"] if r else 0.0)

    def set_konto(self, ma_id, jahr, anspruch, uebertrag):
        self._exec("INSERT OR REPLACE INTO urlaub_konto VALUES(?,?,?,?)", ma_id, jahr, anspruch, uebertrag)

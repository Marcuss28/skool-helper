"""Grafische Oberfläche (tkinter/ttk)."""
import os
import shutil
import sys
import tkinter as tk
from datetime import date, time, timedelta
from tkinter import filedialog, messagebox, ttk

from . import __version__, dateien, stundenzettel
from .berechnung import Rechner, abrechnung, lohn_am
from .db import DB, TYPEN
from .feiertage import BUNDESLAENDER, feiertage, ist_hoher_feiertag
from .util import (MONATE, WOCHENTAGE, fmt_datum, fmt_eur, fmt_tage, fmt_vz, fmt_zahl,
                   fmt_zeit, monat_grenzen, parse_datum, parse_zahl, parse_zeit)

DATEITYPEN = [("Excel 97-2003 (*.xls)", "*.xls"), ("CSV (*.csv)", "*.csv"),
              ("Excel (*.xlsx)", "*.xlsx")]


# -- Bausteine ---------------------------------------------------------------
class Tabelle(ttk.Frame):
    """Treeview mit Scrollbar und Zebra-Streifen."""

    def __init__(self, master, spalten, hoehe=12):
        super().__init__(master)
        self.tv = ttk.Treeview(self, columns=[s[0] for s in spalten], show="headings",
                               selectmode="browse", height=hoehe)
        for sid, titel, breite, anker in spalten:
            self.tv.heading(sid, text=titel)
            self.tv.column(sid, width=breite, anchor=anker, stretch=True)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tv.tag_configure("odd", background="#f2f5fa")
        self.tv.tag_configure("summe", background="#dde6f3", font=("TkDefaultFont", 9, "bold"))
        self.tv.tag_configure("warn", foreground="#b00020")
        self.tv.tag_configure("inaktiv", foreground="#888888")

    def fuellen(self, zeilen):
        sel = self.auswahl()
        self.tv.delete(*self.tv.get_children())
        for n, (iid, werte, *tags) in enumerate(zeilen):
            t = list(tags[0]) if tags else []
            if n % 2:
                t.append("odd")
            self.tv.insert("", "end", iid=str(iid), values=werte, tags=t)
        if sel and self.tv.exists(sel):
            self.tv.selection_set(sel)

    def auswahl(self):
        s = self.tv.selection()
        return s[0] if s else None


class FormDialog(tk.Toplevel):
    """Generischer Eingabedialog. felder: dict(key,label,typ,optionen,optional)."""

    def __init__(self, parent, titel, felder, werte=None, hinweis=None):
        super().__init__(parent)
        self.title(titel)
        self.transient(parent)
        self.resizable(False, False)
        self.felder, self.var, self.ergebnis = felder, {}, None
        werte = werte or {}
        rahmen = ttk.Frame(self, padding=14)
        rahmen.pack(fill="both", expand=True)
        if hinweis:
            ttk.Label(rahmen, text=hinweis, foreground="#555", wraplength=380,
                      justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        first = None
        for i, f in enumerate(felder, start=1):
            typ = f.get("typ", "text")
            ttk.Label(rahmen, text=f["label"]).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            wert = werte.get(f["key"], f.get("default", ""))
            if typ == "check":
                v = tk.BooleanVar(value=bool(wert))
                w = ttk.Checkbutton(rahmen, variable=v)
            elif typ == "wahl":
                opt = f["optionen"]
                v = tk.StringVar()
                w = ttk.Combobox(rahmen, textvariable=v, state="readonly", width=28,
                                 values=[o[0] for o in opt])
                for o in opt:
                    if o[1] == wert:
                        v.set(o[0])
                if not v.get() and opt:
                    v.set(opt[0][0])
            else:
                if typ == "datum" and hasattr(wert, "year"):
                    wert = fmt_datum(wert)
                elif typ == "zeit" and hasattr(wert, "hour"):
                    wert = fmt_zeit(wert)
                elif typ == "zahl" and isinstance(wert, (int, float)):
                    wert = fmt_zahl(wert)
                v = tk.StringVar(value=str(wert))
                w = ttk.Entry(rahmen, textvariable=v, width=31)
            w.grid(row=i, column=1, sticky="we", pady=3)
            self.var[f["key"]] = v
            first = first or w
        knoepfe = ttk.Frame(rahmen)
        knoepfe.grid(row=len(felder) + 1, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(knoepfe, text="Abbrechen", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(knoepfe, text="OK", command=self._ok, default="active").pack(side="right")
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + max((parent.winfo_height() - self.winfo_height()) // 3, 0)
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        if first:
            first.focus_set()

    def _ok(self):
        erg = {}
        for f in self.felder:
            typ, roh = f.get("typ", "text"), self.var[f["key"]].get()
            try:
                if typ == "check":
                    erg[f["key"]] = bool(roh)
                elif typ == "wahl":
                    erg[f["key"]] = next(o[1] for o in f["optionen"] if o[0] == roh)
                elif str(roh).strip() == "":
                    if not f.get("optional"):
                        raise ValueError("darf nicht leer sein")
                    erg[f["key"]] = None
                elif typ == "datum":
                    erg[f["key"]] = parse_datum(roh)
                elif typ == "zeit":
                    erg[f["key"]] = parse_zeit(roh)
                elif typ == "zahl":
                    erg[f["key"]] = parse_zahl(roh)
                else:
                    erg[f["key"]] = str(roh).strip()
            except (ValueError, StopIteration) as e:
                messagebox.showerror("Eingabe prüfen", f"{f['label']}: {e}", parent=self)
                return
        self.ergebnis = erg
        self.destroy()

    @classmethod
    def frage(cls, parent, titel, felder, werte=None, hinweis=None):
        d = cls(parent, titel, felder, werte, hinweis)
        parent.wait_window(d)
        return d.ergebnis


def knopfleiste(master, eintraege):
    f = ttk.Frame(master)
    for text, cmd in eintraege:
        ttk.Button(f, text=text, command=cmd).pack(side="left", padx=(0, 6))
    return f


class MonatsLeiste(ttk.Frame):
    """◀ Monat Jahr ▶ – ruft callback bei Änderung."""

    def __init__(self, master, callback):
        super().__init__(master)
        heute = date.today()
        self.jahr, self.monat, self.cb = heute.year, heute.month, callback
        ttk.Button(self, text="◀", width=3, command=lambda: self.schritt(-1)).pack(side="left")
        self.lbl = ttk.Label(self, width=16, anchor="center", font=("TkDefaultFont", 10, "bold"))
        self.lbl.pack(side="left", padx=4)
        ttk.Button(self, text="▶", width=3, command=lambda: self.schritt(1)).pack(side="left")
        ttk.Button(self, text="Heute", command=self.heute).pack(side="left", padx=(8, 0))
        self._zeige()

    def _zeige(self):
        self.lbl.config(text=f"{MONATE[self.monat - 1]} {self.jahr}")

    def schritt(self, d):
        m = self.monat - 1 + d
        self.jahr += m // 12
        self.monat = m % 12 + 1
        self._zeige()
        self.cb()

    def heute(self):
        h = date.today()
        self.jahr, self.monat = h.year, h.month
        self._zeige()
        self.cb()


def frage_speichern(parent, titel, typen=DATEITYPEN, standard=".xls"):
    pfad = filedialog.asksaveasfilename(parent=parent, title=titel, filetypes=typen,
                                        defaultextension=standard)
    if pfad and os.path.splitext(pfad)[1].lower() not in dateien.ENDUNGEN:
        pfad += standard
    return pfad


# -- Tabs --------------------------------------------------------------------
class Tab(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.nb, padding=10)
        self.app, self.db = app, app.db
        self.aufbauen()

    def aufbauen(self):
        pass

    def refresh(self):
        pass

    def ma_wahl(self, mit_alle=False):
        opt = [("Alle Mitarbeiter", None)] if mit_alle else []
        for m in self.db.mitarbeiter():
            opt.append((m["name"] + ("" if m["aktiv"] else " (inaktiv)"), m["id"]))
        return opt


class MitarbeiterTab(Tab):
    def aufbauen(self):
        ttk.Label(self, text="Mitarbeiter", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        self.tab = Tabelle(self, [("name", "Name", 200, "w"), ("lohn", "Aktueller Stundenlohn", 150, "e"),
                                  ("soll", "Soll-Std./Tag", 100, "e"), ("urlaub", "Urlaubsanspruch (Tage)", 150, "e"),
                                  ("aktiv", "Status", 80, "center"), ("notiz", "Notiz", 250, "w")], 8)
        self.tab.pack(fill="x", pady=6)
        self.tab.tv.bind("<<TreeviewSelect>>", lambda e: self.zeige_lohn())
        self.tab.tv.bind("<Double-1>", lambda e: self.bearbeiten())
        knopfleiste(self, [("Neu…", self.neu), ("Bearbeiten…", self.bearbeiten),
                           ("Löschen", self.loeschen)]).pack(anchor="w")
        ttk.Label(self, text="Stundenlohn-Verlauf des gewählten Mitarbeiters",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(16, 0))
        self.lohn = Tabelle(self, [("ab", "Gültig ab", 140, "w"), ("lohn", "Stundenlohn", 140, "e")], 5)
        self.lohn.pack(fill="x", pady=6)
        knopfleiste(self, [("Lohn eintragen…", self.lohn_neu), ("Eintrag löschen", self.lohn_loeschen)]
                    ).pack(anchor="w")
        ttk.Label(self, foreground="#555", wraplength=900, justify="left",
                  text="Bei einer Lohnänderung einen neuen Eintrag mit dem Datum „gültig ab“ anlegen – "
                       "frühere Abrechnungen behalten ihren damaligen Lohn.").pack(anchor="w", pady=(10, 0))

    def refresh(self):
        zeilen = []
        for m in self.db.mitarbeiter():
            h = self.db.lohn_historie(m["id"])
            aktuell = lohn_am([(x["ab"], x["stundenlohn"]) for x in h], date.today())
            zeilen.append((m["id"], (m["name"], fmt_eur(aktuell), fmt_zahl(m["soll_std_tag"]),
                                     fmt_tage(m["urlaub_anspruch"]), "aktiv" if m["aktiv"] else "inaktiv",
                                     m["notiz"] or ""), [] if m["aktiv"] else ["inaktiv"]))
        self.tab.fuellen(zeilen)
        self.zeige_lohn()

    def zeige_lohn(self):
        s = self.tab.auswahl()
        zeilen = []
        if s:
            for h in reversed(self.db.lohn_historie(int(s))):
                zeilen.append((h["id"], (fmt_datum(h["ab"]), fmt_eur(h["stundenlohn"]))))
        self.lohn.fuellen(zeilen)

    FELDER = [dict(key="name", label="Name"),
              dict(key="soll", label="Soll-Stunden pro Tag", typ="zahl", default=8.0),
              dict(key="anspruch", label="Urlaubsanspruch (Tage/Jahr)", typ="zahl", default=30.0),
              dict(key="strasse", label="Straße, Hausnr.", optional=True),
              dict(key="plzort", label="PLZ / Ort", optional=True),
              dict(key="aktiv", label="Aktiv", typ="check", default=True),
              dict(key="notiz", label="Notiz", optional=True)]

    def neu(self):
        f = [dict(key="lohn", label="Stundenlohn (€)", typ="zahl"),
             dict(key="ab", label="Lohn gültig ab", typ="datum", default=date(date.today().year, 1, 1))]
        r = FormDialog.frage(self, "Neuer Mitarbeiter", self.FELDER[:1] + f + self.FELDER[1:],
                             hinweis="Soll-Stunden/Tag bestimmen die Vergütung von Urlaubs- und Krankheitstagen.")
        if r:
            try:
                self.db.add_mitarbeiter(r["name"], r["soll"], r["anspruch"], r["aktiv"], r["notiz"] or "",
                                        r["lohn"], r["ab"], r["strasse"] or "", r["plzort"] or "")
            except Exception as e:
                messagebox.showerror("Fehler", f"Speichern nicht möglich (Name schon vorhanden?)\n{e}")
            self.app.refresh_all()

    def bearbeiten(self):
        s = self.tab.auswahl()
        if not s:
            return
        m = next(x for x in self.db.mitarbeiter() if x["id"] == int(s))
        r = FormDialog.frage(self, "Mitarbeiter bearbeiten", self.FELDER,
                             dict(name=m["name"], soll=m["soll_std_tag"], anspruch=m["urlaub_anspruch"],
                                  aktiv=bool(m["aktiv"]), notiz=m["notiz"] or "",
                                  strasse=m.get("strasse") or "", plzort=m.get("plzort") or ""))
        if r:
            try:
                self.db.update_mitarbeiter(m["id"], r["name"], r["soll"], r["anspruch"], r["aktiv"],
                                           r["notiz"] or "", r["strasse"] or "", r["plzort"] or "")
            except Exception as e:
                messagebox.showerror("Fehler", f"Speichern nicht möglich (Name schon vorhanden?)\n{e}")
            self.app.refresh_all()

    def loeschen(self):
        s = self.tab.auswahl()
        if s and messagebox.askyesno("Löschen", "Mitarbeiter inkl. aller Zeiten, Abwesenheiten und "
                                     "Löhne unwiderruflich löschen?\n(Tipp: stattdessen auf „inaktiv“ setzen.)",
                                     icon="warning"):
            self.db.del_mitarbeiter(int(s))
            self.app.refresh_all()

    def lohn_neu(self):
        s = self.tab.auswahl()
        if not s:
            messagebox.showinfo("Hinweis", "Bitte zuerst einen Mitarbeiter wählen.")
            return
        r = FormDialog.frage(self, "Stundenlohn eintragen",
                             [dict(key="lohn", label="Stundenlohn (€)", typ="zahl"),
                              dict(key="ab", label="Gültig ab", typ="datum", default=date.today())])
        if r:
            self.db.add_lohn(int(s), r["ab"], r["lohn"])
            self.app.refresh_all()

    def lohn_loeschen(self):
        s, h = self.tab.auswahl(), self.lohn.auswahl()
        if s and h:
            if len(self.db.lohn_historie(int(s))) <= 1:
                messagebox.showinfo("Hinweis", "Der letzte Lohn-Eintrag kann nicht gelöscht werden.")
                return
            self.db.del_lohn(int(h))
            self.app.refresh_all()


class ZeitenTab(Tab):
    def aufbauen(self):
        kopf = ttk.Frame(self)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Zeiterfassung", font=("TkDefaultFont", 12, "bold")).pack(side="left", padx=(0, 20))
        self.monat = MonatsLeiste(kopf, self.refresh)
        self.monat.pack(side="left")
        ttk.Label(kopf, text="Mitarbeiter:").pack(side="left", padx=(20, 4))
        self.cb = ttk.Combobox(kopf, state="readonly", width=26)
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self.tab = Tabelle(self, [
            ("datum", "Datum", 90, "w"), ("tag", "Tag", 38, "center"), ("ma", "Mitarbeiter", 110, "w"),
            ("ort", "Einsatzort", 100, "w"), ("von", "Beginn", 55, "center"), ("bis", "Ende", 55, "center"),
            ("pause", "Pause", 50, "e"), ("std", "Std.", 50, "e"), ("nachtzeit", "Nachtzeit", 100, "center"),
            ("nacht", "Nacht-Std.", 80, "e"), ("sofe", "So/Fe-Std.", 75, "e"),
            ("lohn", "Lohn inkl. Zuschl.", 110, "e"), ("hinweis", "Zuschlag-Hinweis", 120, "w"),
            ("notiz", "Bemerkung", 80, "w")], 16)
        self.tab.pack(fill="both", expand=True, pady=8)
        self.tab.tv.bind("<Double-1>", lambda e: self.bearbeiten())
        self.tab.tv.bind("<Delete>", lambda e: self.loeschen())
        unten = ttk.Frame(self)
        unten.pack(fill="x")
        knopfleiste(unten, [("Neu…", self.neu), ("Serie anlegen…", self.serie), ("Bearbeiten…", self.bearbeiten),
                            ("Löschen", self.loeschen)]).pack(side="left")
        knopfleiste(unten, [("Import…", self.importieren), ("Export…", self.exportieren)]).pack(side="right")
        self.summe = ttk.Label(self, font=("TkDefaultFont", 9, "bold"))
        self.summe.pack(anchor="w", pady=(8, 0))

    def ma_id(self):
        i = self.cb.current()
        return self.opt[i][1] if 0 <= i < len(self.opt) else None

    def refresh(self):
        alt = self.ma_id()
        self.opt = self.ma_wahl(True)
        self.cb["values"] = [o[0] for o in self.opt]
        idx = next((i for i, o in enumerate(self.opt) if o[1] == alt), 0)
        self.cb.current(idx)
        self.eintraege = self.lade()
        rechner, namen, hist = self.app.rechner(), self.app.namen(), self.app.historien()
        zeilen, s_std, s_nacht, s_lohn = [], 0.0, 0.0, 0.0
        for e in self.eintraege:
            r = rechner.schicht(e["datum"], e["beginn"], e["ende"], e["pause"],
                                lohn_am(hist.get(e["ma_id"], []), e["datum"]))
            lohn = r["grund"] + r["z_nacht"] + r["z_tag"]
            s_std += r["std"]
            s_nacht += r["nacht_std"]
            s_lohn += lohn
            zeilen.append((e["id"], (fmt_datum(e["datum"]), WOCHENTAGE[e["datum"].weekday()], namen[e["ma_id"]],
                                     e.get("einsatzort") or "", fmt_zeit(e["beginn"]), fmt_zeit(e["ende"]),
                                     e["pause"], fmt_zahl(r["std"]), r["nacht_zeit"] or "–",
                                     fmt_zahl(r["nacht_std"]), fmt_zahl(r["sonntag_std"] + r["feiertag_std"]),
                                     fmt_eur(lohn), r["hinweis"], e["notiz"] or "")))
        self.tab.fuellen(zeilen)
        self.summe.config(text=f"{len(zeilen)} Einträge   ·   {fmt_zahl(s_std)} Std. "
                               f"(davon Nacht {fmt_zahl(s_nacht)})   ·   Lohn inkl. Zuschläge {fmt_eur(s_lohn)}")

    def lade(self):
        von, bis = monat_grenzen(self.monat.jahr, self.monat.monat)
        # Schichten, die am Monatsletzten beginnen, gehören zum Beginn-Monat
        return self.db.zeiten(von, bis, self.ma_id())

    def felder(self):
        return [dict(key="ma", label="Mitarbeiter", typ="wahl", optionen=self.ma_wahl()),
                dict(key="datum", label="Datum (Schichtbeginn)", typ="datum"),
                dict(key="ort", label="Einsatzort", optional=True),
                dict(key="beginn", label="Dienstbeginn (HH:MM)", typ="zeit"),
                dict(key="ende", label="Dienstende (HH:MM)", typ="zeit"),
                dict(key="pause", label="Pause (Minuten)", typ="zahl"),
                dict(key="notiz", label="Bemerkung", optional=True)]

    def standard(self):
        h = date.today()
        d = h if (h.year, h.month) == (self.monat.jahr, self.monat.monat) else date(self.monat.jahr, self.monat.monat, 1)
        w = dict(datum=d, beginn="22:00", ende="06:00", pause=30, ma=self.ma_id())
        w.update(self.app.letzte)
        return w

    def pruefe(self, r):
        s = Rechner.schichtgrenzen(r["datum"], r["beginn"], r["ende"])
        minuten = int((s[1] - s[0]).total_seconds() // 60)
        if r["pause"] < 0 or r["pause"] >= minuten:
            messagebox.showerror("Eingabe prüfen", "Die Pause muss kürzer als die Schicht sein.")
            return False
        return True

    def neu(self):
        if not self.db.mitarbeiter():
            messagebox.showinfo("Hinweis", "Bitte zuerst einen Mitarbeiter anlegen.")
            return
        r = FormDialog.frage(self, "Arbeitszeit erfassen", self.felder(), self.standard(),
                             hinweis="Endet die Schicht vor/gleich dem Beginn, läuft sie über Mitternacht.")
        if r and self.pruefe(r):
            self.db.add_zeit(r["ma"], r["datum"], r["beginn"], r["ende"], int(r["pause"]), r["notiz"] or "",
                             r["ort"] or "")
            self.app.letzte = dict(ort=r["ort"] or "", beginn=fmt_zeit(r["beginn"]), ende=fmt_zeit(r["ende"]),
                                   pause=int(r["pause"]), ma=r["ma"], datum=r["datum"] + timedelta(days=1))
            self.app.refresh_all()

    def serie(self):
        if not self.db.mitarbeiter():
            messagebox.showinfo("Hinweis", "Bitte zuerst einen Mitarbeiter anlegen.")
            return
        felder = self.felder()
        felder[1] = dict(key="datum", label="Von (Datum)", typ="datum")
        felder.insert(2, dict(key="bis", label="Bis (Datum)", typ="datum"))
        felder.insert(-1, dict(key="nur_arbeitstage", label="Nur Arbeitstage laut Einstellungen",
                               typ="check", default=True))
        felder.insert(-1, dict(key="ohne_feiertage", label="Feiertage auslassen", typ="check", default=False))
        w = self.standard()
        w["bis"] = w["datum"] + timedelta(days=6)
        r = FormDialog.frage(self, "Schichtserie anlegen", felder, w,
                             hinweis="Legt für jeden Tag im Zeitraum dieselbe Schicht an. Bereits vorhandene "
                                     "identische Schichten werden übersprungen.")
        if not r or not self.pruefe(r):
            return
        if r["bis"] < r["datum"] or (r["bis"] - r["datum"]).days > 366:
            messagebox.showerror("Eingabe prüfen", "Zeitraum ungültig (max. 1 Jahr).")
            return
        rechner, n, d = self.app.rechner(), 0, r["datum"]
        while d <= r["bis"]:
            ok = (not r["nur_arbeitstage"] or d.weekday() in rechner.arbeitstage) and \
                 (not r["ohne_feiertage"] or not rechner.feiertag_name(d))
            if ok and not self.db.zeit_vorhanden(r["ma"], d, r["beginn"], r["ende"]):
                self.db.add_zeit(r["ma"], d, r["beginn"], r["ende"], int(r["pause"]), r["notiz"] or "",
                                 r["ort"] or "")
                n += 1
            d += timedelta(days=1)
        messagebox.showinfo("Serie angelegt", f"{n} Schichten angelegt.")
        self.app.refresh_all()

    def bearbeiten(self):
        s = self.tab.auswahl()
        if not s:
            return
        e = self.db.zeit(int(s))
        r = FormDialog.frage(self, "Arbeitszeit bearbeiten", self.felder(),
                             dict(ma=e["ma_id"], datum=e["datum"], beginn=e["beginn"], ende=e["ende"],
                                  pause=e["pause"], notiz=e["notiz"] or "", ort=e.get("einsatzort") or ""))
        if r and self.pruefe(r):
            self.db.update_zeit(e["id"], r["ma"], r["datum"], r["beginn"], r["ende"], int(r["pause"]),
                                r["notiz"] or "", r["ort"] or "")
            self.app.refresh_all()

    def loeschen(self):
        s = self.tab.auswahl()
        if s and messagebox.askyesno("Löschen", "Eintrag löschen?"):
            self.db.del_zeit(int(s))
            self.app.refresh_all()

    def exportieren(self):
        if not self.eintraege:
            messagebox.showinfo("Export", "Keine Einträge im gewählten Monat.")
            return
        pfad = frage_speichern(self, "Stundenliste exportieren")
        if not pfad:
            return
        try:
            zeilen = dateien.zeilen_stundenliste(self.eintraege, self.app.namen(), self.app.rechner(),
                                                 self.app.historien())
            dateien.schreibe_tabelle(pfad, dateien.KOPF_ZEITEN, zeilen, "Stundenliste")
            messagebox.showinfo("Export", f"{len(zeilen)} Zeilen exportiert:\n{pfad}")
        except Exception as e:
            messagebox.showerror("Export fehlgeschlagen", str(e))

    def importieren(self):
        pfad = filedialog.askopenfilename(parent=self, title="Stundenliste importieren", filetypes=[
            ("Stundenlisten", "*.xls *.xlsx *.csv"), ("Alle Dateien", "*.*")])
        if not pfad:
            return
        try:
            daten, fehler = dateien.lese_stundenliste(pfad)
        except Exception as e:
            messagebox.showerror("Import fehlgeschlagen", str(e))
            return
        vorh = self.db.mitarbeiter_nach_name()
        standard = self.ma_id()
        unbekannt = sorted({d["name"] for d in daten if d["name"] and d["name"].lower() not in vorh})
        if any(d["name"] is None for d in daten) and not standard:
            messagebox.showerror("Import", "Die Datei enthält Zeilen ohne Mitarbeiter-Namen.\n"
                                 "Bitte oben einen Mitarbeiter auswählen – diesem werden sie zugeordnet.")
            return
        if unbekannt:
            a = messagebox.askyesnocancel(
                "Unbekannte Mitarbeiter",
                "Diese Namen gibt es noch nicht:\n  " + "\n  ".join(unbekannt) +
                "\n\nJa = neu anlegen (Stundenlohn danach eintragen)\nNein = diese Zeilen überspringen")
            if a is None:
                return
            if a:
                for n in unbekannt:
                    self.db.add_mitarbeiter(n)
                vorh = self.db.mitarbeiter_nach_name()
        neu = doppelt = uebersprungen = 0
        for d in daten:
            ma = standard if d["name"] is None else (vorh.get(d["name"].lower()) or {}).get("id")
            if ma is None:
                uebersprungen += 1
                continue
            if self.db.zeit_vorhanden(ma, d["datum"], d["beginn"], d["ende"]):
                doppelt += 1
                continue
            self.db.add_zeit(ma, d["datum"], d["beginn"], d["ende"], d["pause"], d["notiz"], d["ort"])
            neu += 1
        text = f"{neu} Einträge importiert.\n{doppelt} bereits vorhanden (übersprungen)."
        if uebersprungen:
            text += f"\n{uebersprungen} Zeilen ohne bekannten Mitarbeiter übersprungen."
        if fehler:
            text += f"\n\n{len(fehler)} fehlerhafte Zeilen:\n" + "\n".join(fehler[:12])
            if len(fehler) > 12:
                text += "\n…"
        messagebox.showwarning("Import", text) if fehler else messagebox.showinfo("Import", text)
        self.app.refresh_all()


class AbwesenheitTab(Tab):
    def aufbauen(self):
        kopf = ttk.Frame(self)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Urlaub & Krankheit", font=("TkDefaultFont", 12, "bold")).pack(side="left", padx=(0, 20))
        ttk.Label(kopf, text="Jahr:").pack(side="left")
        self.jahr = tk.IntVar(value=date.today().year)
        ttk.Spinbox(kopf, from_=2000, to=2100, width=6, textvariable=self.jahr,
                    command=self.refresh).pack(side="left", padx=4)
        self.jahr.trace_add("write", lambda *a: self._spaeter())
        ttk.Label(kopf, text="Mitarbeiter:").pack(side="left", padx=(20, 4))
        self.cb = ttk.Combobox(kopf, state="readonly", width=26)
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self.tab = Tabelle(self, [("ma", "Mitarbeiter", 160, "w"), ("typ", "Art", 80, "w"),
                                  ("von", "Von", 95, "w"), ("bis", "Bis", 95, "w"),
                                  ("tage", "Arbeitstage im Jahr", 130, "e"), ("notiz", "Bemerkung", 300, "w")], 9)
        self.tab.pack(fill="x", pady=8)
        self.tab.tv.bind("<Double-1>", lambda e: self.bearbeiten())
        self.tab.tv.bind("<Delete>", lambda e: self.loeschen())
        knopfleiste(self, [("Neu…", self.neu), ("Bearbeiten…", self.bearbeiten), ("Löschen", self.loeschen)]
                    ).pack(anchor="w")
        ttk.Label(self, text="Urlaubskonto", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(16, 0))
        self.konto = Tabelle(self, [("ma", "Mitarbeiter", 180, "w"), ("anspruch", "Anspruch", 90, "e"),
                                    ("uebertrag", "Übertrag Vorjahr", 120, "e"), ("genommen", "Genommen", 90, "e"),
                                    ("rest", "Resturlaub", 90, "e"), ("krank", "Krankheitstage", 110, "e"),
                                    ("unbez", "Unbezahlt", 80, "e")], 6)
        self.konto.pack(fill="x", pady=6)
        self.konto.tv.bind("<Double-1>", lambda e: self.konto_setzen())
        knopfleiste(self, [("Anspruch/Übertrag setzen…", self.konto_setzen)]).pack(anchor="w")
        ttk.Label(self, foreground="#555", text="Gezählt werden nur Arbeitstage (laut Einstellungen) ohne "
                  "gesetzliche Feiertage.").pack(anchor="w", pady=(8, 0))
        self._timer = None

    def _spaeter(self):
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(400, self.refresh)

    def jahr_wert(self):
        try:
            return int(self.jahr.get())
        except (tk.TclError, ValueError):
            return date.today().year

    def ma_id(self):
        i = self.cb.current()
        return self.opt[i][1] if 0 <= i < len(self.opt) else None

    def refresh(self):
        alt = self.ma_id()
        self.opt = self.ma_wahl(True)
        self.cb["values"] = [o[0] for o in self.opt]
        self.cb.current(next((i for i, o in enumerate(self.opt) if o[1] == alt), 0))
        jahr, rechner, namen = self.jahr_wert(), self.app.rechner(), self.app.namen()
        zeilen = []
        for a in self.db.abwesenheiten(self.ma_id(), jahr):
            n = len(rechner.abwesenheitstage(a["von"], a["bis"], jahr))
            zeilen.append((a["id"], (namen[a["ma_id"]], a["typ"], fmt_datum(a["von"]), fmt_datum(a["bis"]),
                                     n, a["notiz"] or "")))
        self.tab.fuellen(zeilen)
        k = []
        alle = self.db.abwesenheiten(None, jahr)
        for m in self.db.mitarbeiter():
            tage = {t: set() for t in TYPEN}
            for a in alle:
                if a["ma_id"] == m["id"]:
                    tage[a["typ"]].update(rechner.abwesenheitstage(a["von"], a["bis"], jahr))
            anspruch, uebertrag = self.db.konto(m["id"], jahr)
            rest = anspruch + uebertrag - len(tage["Urlaub"])
            k.append((m["id"], (m["name"], fmt_tage(anspruch), fmt_tage(uebertrag), len(tage["Urlaub"]),
                                fmt_tage(rest), len(tage["Krank"]), len(tage["Unbezahlt"])),
                      ["warn"] if rest < 0 else []))
        self.konto.fuellen(k)

    def felder(self):
        return [dict(key="ma", label="Mitarbeiter", typ="wahl", optionen=self.ma_wahl()),
                dict(key="typ", label="Art", typ="wahl", optionen=[(t, t) for t in TYPEN]),
                dict(key="von", label="Von (Datum)", typ="datum"),
                dict(key="bis", label="Bis (Datum)", typ="datum"),
                dict(key="notiz", label="Bemerkung", optional=True)]

    def _speichern(self, r, eigene_id=None):
        if r["bis"] < r["von"]:
            messagebox.showerror("Eingabe prüfen", "„Bis“ liegt vor „Von“.")
            return False
        for a in self.db.abwesenheiten(r["ma"]):
            if a["id"] != eigene_id and a["von"] <= r["bis"] and a["bis"] >= r["von"]:
                if not messagebox.askyesno("Überschneidung", f"Überschneidet sich mit {a['typ']} "
                                           f"{fmt_datum(a['von'])}–{fmt_datum(a['bis'])}.\nTrotzdem speichern?"):
                    return False
                break
        return True

    def neu(self):
        if not self.db.mitarbeiter():
            messagebox.showinfo("Hinweis", "Bitte zuerst einen Mitarbeiter anlegen.")
            return
        r = FormDialog.frage(self, "Abwesenheit eintragen", self.felder(),
                             dict(ma=self.ma_id(), typ="Urlaub", von=date.today(), bis=date.today()))
        if r and self._speichern(r):
            self.db.add_abwesenheit(r["ma"], r["typ"], r["von"], r["bis"], r["notiz"] or "")
            self.app.refresh_all()
            self.warne_urlaub(r["ma"], r["von"].year)

    def bearbeiten(self):
        s = self.tab.auswahl()
        if not s:
            return
        a = self.db.abwesenheit(int(s))
        r = FormDialog.frage(self, "Abwesenheit bearbeiten", self.felder(),
                             dict(ma=a["ma_id"], typ=a["typ"], von=a["von"], bis=a["bis"], notiz=a["notiz"] or ""))
        if r and self._speichern(r, a["id"]):
            self.db.update_abwesenheit(a["id"], r["ma"], r["typ"], r["von"], r["bis"], r["notiz"] or "")
            self.app.refresh_all()
            self.warne_urlaub(r["ma"], r["von"].year)

    def warne_urlaub(self, ma, jahr):
        rechner = self.app.rechner()
        tage = set()
        for a in self.db.abwesenheiten(ma, jahr):
            if a["typ"] == "Urlaub":
                tage.update(rechner.abwesenheitstage(a["von"], a["bis"], jahr))
        anspruch, uebertrag = self.db.konto(ma, jahr)
        if len(tage) > anspruch + uebertrag:
            messagebox.showwarning("Urlaubskonto", f"Achtung: {self.app.namen()[ma]} hat {jahr} mehr Urlaub "
                                   f"eingetragen ({len(tage)} Tage) als Anspruch inkl. Übertrag "
                                   f"({fmt_tage(anspruch + uebertrag)} Tage).")

    def loeschen(self):
        s = self.tab.auswahl()
        if s and messagebox.askyesno("Löschen", "Eintrag löschen?"):
            self.db.del_abwesenheit(int(s))
            self.app.refresh_all()

    def konto_setzen(self):
        s = self.konto.auswahl()
        if not s:
            messagebox.showinfo("Hinweis", "Bitte im Urlaubskonto einen Mitarbeiter wählen.")
            return
        jahr = self.jahr_wert()
        anspruch, uebertrag = self.db.konto(int(s), jahr)
        r = FormDialog.frage(self, f"Urlaubskonto {jahr}", [
            dict(key="anspruch", label="Anspruch (Tage)", typ="zahl"),
            dict(key="uebertrag", label="Übertrag Vorjahr (Tage)", typ="zahl")],
            dict(anspruch=anspruch, uebertrag=uebertrag))
        if r:
            self.db.set_konto(int(s), jahr, r["anspruch"], r["uebertrag"])
            self.app.refresh_all()


class FeiertageTab(Tab):
    def aufbauen(self):
        kopf = ttk.Frame(self)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Feiertage", font=("TkDefaultFont", 12, "bold")).pack(side="left", padx=(0, 20))
        ttk.Label(kopf, text="Jahr:").pack(side="left")
        self.jahr = tk.IntVar(value=date.today().year)
        ttk.Spinbox(kopf, from_=2000, to=2100, width=6, textvariable=self.jahr,
                    command=self.refresh).pack(side="left", padx=4)
        self.jahr.trace_add("write", lambda *a: self.after(300, self.refresh))
        self.land = ttk.Label(kopf, foreground="#555")
        self.land.pack(side="left", padx=20)
        self.tab = Tabelle(self, [("datum", "Datum", 100, "w"), ("tag", "Wochentag", 90, "w"),
                                  ("name", "Feiertag", 260, "w"), ("zuschlag", "Zuschlag", 220, "w")], 18)
        self.tab.pack(fill="both", expand=True, pady=8)
        ttk.Label(self, foreground="#555", wraplength=900, justify="left",
                  text="Bewegliche Feiertage (Karfreitag, Ostermontag, Himmelfahrt, Pfingstmontag, Fronleichnam, "
                       "Buß- und Bettag) werden aus dem Osterdatum berechnet. Das Bundesland ist unter "
                       "„Einstellungen“ wählbar.").pack(anchor="w")

    def refresh(self):
        try:
            jahr = int(self.jahr.get())
        except (tk.TclError, ValueError):
            return
        r = self.app.rechner()
        self.land.config(text="Bundesland: " + BUNDESLAENDER.get(r.land, r.land))
        zeilen = []
        eintraege = [(d, n, f"{fmt_zahl(r._satz_feiertag(d), 0)} %") for d, n in feiertage(jahr, r.land).items()]
        eintraege.append((date(jahr, 12, 24), "Heiligabend (ab 14 Uhr)", f"{fmt_zahl(r.s['z_heiligabend'], 0)} %"))
        eintraege.append((date(jahr, 12, 31), "Silvester (ab 14 Uhr)", f"{fmt_zahl(r.s['z_silvester'], 0)} %"))
        for n, (d, name, z) in enumerate(sorted(eintraege)):
            zeilen.append((n, (fmt_datum(d), WOCHENTAGE[d.weekday()] + (" (Sonntag)" if d.weekday() == 6 else ""),
                               name, z)))
        self.tab.fuellen(zeilen)


class AbrechnungTab(Tab):
    SPALTEN = [("ma", "Mitarbeiter", 105, "w"), ("std", "Std.", 55, "e"), ("ueber", "Über-Std.", 75, "e"),
               ("nacht", "Nacht-Std.", 80, "e"), ("so", "So-Std.", 60, "e"), ("fe", "Fe-Std.", 60, "e"),
               ("grund", "Grundlohn", 80, "e"), ("znacht", "Nachtzuschl.", 90, "e"),
               ("ztag", "So-/Fe-Zuschl.", 100, "e"), ("urlaub", "Urlaub", 100, "e"),
               ("krank", "Krank", 100, "e"), ("brutto", "Brutto", 80, "e"),
               ("verpf", "Verpfleg.", 75, "e"), ("gesamt", "Gesamt", 85, "e")]

    def aufbauen(self):
        kopf = ttk.Frame(self)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Lohnabrechnung", font=("TkDefaultFont", 12, "bold")).pack(side="left", padx=(0, 20))
        self.monat = MonatsLeiste(kopf, self.refresh)
        self.monat.pack(side="left")
        self.tab = Tabelle(self, self.SPALTEN, 10)
        self.tab.pack(fill="both", expand=True, pady=8)
        self.tab.tv.bind("<Double-1>", lambda e: self.detail())
        knopfleiste(self, [("Details zur Auswahl…", self.detail), ("Export…", self.exportieren),
                           ("Stundenzettel…", self.zettel)]).pack(anchor="w")
        ttk.Label(self, foreground="#555", wraplength=950, justify="left",
                  text="Urlaub/Krank werden mit Soll-Std./Tag × Stundenlohn vergütet (abschaltbar in den "
                       "Einstellungen). Zuschläge: Nacht + höchster Sonn-/Feiertagssatz je Minute. "
                       "Über-Std. = Ist-Stunden minus Soll (Arbeitstage ohne Feiertage, Urlaub, Krankheit × Soll-Std./Tag). Verpflegung = Pauschale je Schicht (Einstellungen), separat ausgewiesen. Beträge ohne Steuer/Sozialabgaben – Orientierungswerte, keine Lohnabrechnung "
                       "im rechtlichen Sinn.").pack(anchor="w", pady=(8, 0))
        self.erg = {}

    def berechne(self):
        r = self.app.rechner()
        von, bis = monat_grenzen(self.monat.jahr, self.monat.monat)
        self.erg = {}
        for m in self.db.mitarbeiter():
            hist = [(h["ab"], h["stundenlohn"]) for h in self.db.lohn_historie(m["id"])]
            erg = abrechnung(r, m, hist, self.db.zeiten(von, bis, m["id"]), self.db.abwesenheiten(m["id"]),
                             self.monat.jahr, self.monat.monat)
            if m["aktiv"] or erg["std"] or erg["urlaub_tage"] or erg["krank_tage"]:
                self.erg[m["id"]] = (m, erg)
        return self.erg

    def zeilen(self):
        z, summe = [], {}
        for mid, (m, e) in self.erg.items():
            z.append((mid, m["name"], e))
            for k, v in e.items():
                if isinstance(v, (int, float)):
                    summe[k] = summe.get(k, 0) + v
        return z, summe

    @staticmethod
    def werte(name, e):
        return (name, fmt_zahl(e["std"]), fmt_vz(e["ueber_std"]) if "soll_std" in e else "",
                fmt_zahl(e["nacht_std"]), fmt_zahl(e["sonntag_std"]),
                fmt_zahl(e["feiertag_std"]), fmt_eur(e["grund"]), fmt_eur(e["z_nacht"]), fmt_eur(e["z_tag"]),
                f"{e['urlaub_tage']} T. / {fmt_eur(e['urlaub_eur'])}" if e["urlaub_tage"] else "–",
                f"{e['krank_tage']} T. / {fmt_eur(e['krank_eur'])}" if e["krank_tage"] else "–",
                fmt_eur(e["brutto"]), fmt_eur(e["verpflegung"]), fmt_eur(e["gesamt"]))

    def refresh(self):
        self.berechne()
        z, summe = self.zeilen()
        rows = [(mid, self.werte(n, e)) for mid, n, e in z]
        if z:
            rows.append(("summe", self.werte("Summe", summe), ["summe"]))
        self.tab.fuellen(rows)

    def detail(self):
        s = self.tab.auswahl()
        if not s or s == "summe" or int(s) not in self.erg:
            return
        m, e = self.erg[int(s)]
        w = tk.Toplevel(self)
        w.title(f"{m['name']} – {MONATE[self.monat.monat - 1]} {self.monat.jahr}")
        w.geometry("980x420")
        t = Tabelle(w, [("datum", "Datum", 100, "w"), ("zeit", "Zeit", 110, "center"), ("std", "Std.", 60, "e"),
                        ("nacht", "Nacht", 60, "e"), ("sofe", "So/Fe", 60, "e"), ("grund", "Grundlohn", 90, "e"),
                        ("zn", "Nachtzuschl.", 95, "e"), ("zt", "So/Fe-Zuschl.", 100, "e"),
                        ("v", "Verpfl.", 70, "e"), ("h", "Hinweis", 200, "w")], 14)
        t.pack(fill="both", expand=True, padx=10, pady=10)
        t.fuellen([(i, (f"{WOCHENTAGE[d['datum'].weekday()]} {fmt_datum(d['datum'])}",
                        f"{fmt_zeit(d['beginn'])}–{fmt_zeit(d['ende_zeit'])}", fmt_zahl(d["std"]),
                        fmt_zahl(d["nacht_std"]), fmt_zahl(d["sonntag_std"] + d["feiertag_std"]),
                        fmt_eur(d["grund"]), fmt_eur(d["z_nacht"]), fmt_eur(d["z_tag"]),
                        fmt_eur(d["verpflegung"]) if d["verpflegung"] else "–", d["hinweis"]))
                   for i, d in enumerate(e["details"])])

    def zettel(self):
        """Stundenzettel (Layout der Vorlage) für den gewählten oder alle Mitarbeiter."""
        self.berechne()
        s = self.tab.auswahl()
        if s and s != "summe" and int(s) in self.erg:
            ids = [int(s)]
        else:
            ids = [i for i, (m, e) in self.erg.items() if e["details"]]
        if not ids:
            messagebox.showinfo("Stundenzettel", "Keine Schichten im gewählten Monat.")
            return
        pfad = frage_speichern(self, "Stundenzettel speichern", [("Excel (*.xlsx)", "*.xlsx"),
                               ("Excel 97-2003 (*.xls)", "*.xls")], ".xlsx")
        if not pfad:
            return
        try:
            blaetter = [(self.erg[i][0]["name"], stundenzettel.blatt(
                self.erg[i][0], self.erg[i][1], self.monat.jahr, self.monat.monat,
                self.erg[i][0]["soll_std_tag"])) for i in ids]
            stundenzettel.schreibe(pfad, blaetter)
            messagebox.showinfo("Stundenzettel", f"{len(ids)} Stundenzettel gespeichert:\n{pfad}")
        except Exception as e:
            messagebox.showerror("Export fehlgeschlagen", str(e))

    def exportieren(self):
        self.berechne()
        z, summe = self.zeilen()
        if not z:
            messagebox.showinfo("Export", "Keine Daten im gewählten Monat.")
            return
        pfad = frage_speichern(self, "Abrechnung exportieren")
        if not pfad:
            return
        kopf = ["Mitarbeiter", "Std. gesamt", "Soll-Std.", "Überstunden (+/-)", "Nacht-Std.", "Sonntags-Std.", "Feiertags-Std.", "Grundlohn (€)",
                "Nachtzuschlag (€)", "Sonn-/Feiertagszuschlag (€)", "Urlaubstage", "Urlaub (€)",
                "Krankheitstage", "Krank (€)", "Brutto (€)", "Verpflegung (€)", "Gesamt (€)"]

        def zeile(n, e):
            return [n, *(round(e.get(k, 0), 2) for k in ("std", "soll_std", "ueber_std", "nacht_std", "sonntag_std", "feiertag_std", "grund",
                                                  "z_nacht", "z_tag")),
                    e["urlaub_tage"], round(e["urlaub_eur"], 2), e["krank_tage"], round(e["krank_eur"], 2),
                    round(e["brutto"], 2), round(e["verpflegung"], 2), round(e["gesamt"], 2)]
        rows = [zeile(n, e) for _, n, e in z] + [zeile("Summe", summe)]
        try:
            dateien.schreibe_tabelle(pfad, kopf, rows, f"{self.monat.monat:02d}-{self.monat.jahr}")
            messagebox.showinfo("Export", f"Abrechnung exportiert:\n{pfad}")
        except Exception as e:
            messagebox.showerror("Export fehlgeschlagen", str(e))


class EinstellungenTab(Tab):
    ZAHLEN = [("z_nacht", "Nachtzuschlag (%)"), ("z_sonntag", "Sonntagszuschlag (%)"),
              ("z_feiertag", "Feiertagszuschlag (%)"), ("z_feiertag_hoch", "Feiertag 25./26.12., 1. Mai (%)"),
              ("z_heiligabend", "Heiligabend ab 14 Uhr (%)"), ("z_silvester", "Silvester ab 14 Uhr (%)"),
              ("verpflegung_betrag", "Verpflegungspauschale je Schicht (€, 0 = aus)"),
              ("verpflegung_ab", "… bei Dienstdauer über (Std., Beginn bis Ende)")]

    def aufbauen(self):
        ttk.Label(self, text="Einstellungen", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        self.var = {}
        r = 1
        ttk.Label(self, text="Bundesland (Feiertage)").grid(row=r, column=0, sticky="w", pady=3)
        self.land = ttk.Combobox(self, state="readonly", width=28, values=[f"{k} – {v}" for k, v in BUNDESLAENDER.items()])
        self.land.grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(self, text="Pause abziehen").grid(row=r, column=0, sticky="w", pady=3)
        self.pause = ttk.Combobox(self, state="readonly", width=40, values=[
            "zuerst aus Zeit ohne Nachtzuschlag (wie Stundenzettel)", "anteilig über die ganze Schicht"])
        self.pause.grid(row=r, column=1, sticky="w")
        r += 1
        for key, label in (("nacht_von", "Nachtzeit von (HH:MM)"), ("nacht_bis", "Nachtzeit bis (HH:MM)")):
            ttk.Label(self, text=label).grid(row=r, column=0, sticky="w", pady=3)
            self.var[key] = tk.StringVar()
            ttk.Entry(self, textvariable=self.var[key], width=10).grid(row=r, column=1, sticky="w")
            r += 1
        for key, label in self.ZAHLEN:
            ttk.Label(self, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 20))
            self.var[key] = tk.StringVar()
            ttk.Entry(self, textvariable=self.var[key], width=10).grid(row=r, column=1, sticky="w")
            r += 1
        for key, label in (("folgetag_bis_4", "Sonn-/Feiertagszuschlag gilt auch 0–4 Uhr des Folgetags (§ 3b EStG)"),
                           ("urlaub_bezahlt", "Urlaubstage vergüten (Soll-Std. × Stundenlohn)"),
                           ("krank_bezahlt", "Krankheitstage vergüten (Entgeltfortzahlung)")):
            self.var[key] = tk.BooleanVar()
            ttk.Checkbutton(self, text=label, variable=self.var[key]).grid(row=r, column=0, columnspan=3,
                                                                           sticky="w", pady=2)
            r += 1
        ttk.Label(self, text="Arbeitstage (für Urlaub/Krank-Zählung)").grid(row=r, column=0, sticky="w", pady=(10, 3))
        tage = ttk.Frame(self)
        tage.grid(row=r, column=1, columnspan=2, sticky="w", pady=(10, 3))
        self.tage = []
        for i, t in enumerate(WOCHENTAGE):
            v = tk.BooleanVar()
            ttk.Checkbutton(tage, text=t, variable=v).pack(side="left", padx=3)
            self.tage.append(v)
        r += 1
        ttk.Button(self, text="Speichern", command=self.speichern).grid(row=r, column=0, sticky="w", pady=16)
        ttk.Label(self, foreground="#555", wraplength=620, justify="left",
                  text="Nachtzeit voreingestellt auf 22–6 Uhr (wie im Stundenzettel; § 3b EStG: 20–6 Uhr). Sätze entsprechen den "
                       "steuerfreien Höchstsätzen (Nacht 25 %, Sonntag 50 %, Feiertag 125 %, 150 % an Weihnachten/1. Mai). Ob und in welcher Höhe Zuschläge tatsächlich "
                       "zu zahlen sind, richtet sich nach Arbeits- bzw. Tarifvertrag – hier frei einstellbar. "
                       "Nacht- und Tageszuschlag werden addiert."
                  ).grid(row=r + 1, column=0, columnspan=3, sticky="w")

    def refresh(self):
        s = self.db.einstellungen()
        self.land.set(f"{s['bundesland']} – {BUNDESLAENDER[s['bundesland']]}")
        self.pause.current(1 if s["pause_modus"] == "anteilig" else 0)
        for k, v in self.var.items():
            if isinstance(v, tk.BooleanVar):
                v.set(bool(s[k]))
            else:
                v.set(fmt_zahl(s[k], 1).replace(",0", "") if isinstance(s[k], float) else s[k])
        akt = {int(x) for x in str(s["arbeitstage"]).split(",") if x != ""}
        for i, v in enumerate(self.tage):
            v.set(i in akt)

    def speichern(self):
        try:
            neu = {"bundesland": self.land.get().split(" – ")[0],
                   "pause_modus": "anteilig" if self.pause.current() == 1 else "normal"}
            for key in ("nacht_von", "nacht_bis"):
                t = parse_zeit(self.var[key].get())
                neu[key] = fmt_zeit(t)
            for key, label in self.ZAHLEN:
                neu[key] = parse_zahl(self.var[key].get())
                if neu[key] < 0:
                    raise ValueError(f"{label}: darf nicht negativ sein")
            for key in ("folgetag_bis_4", "urlaub_bezahlt", "krank_bezahlt"):
                neu[key] = bool(self.var[key].get())
            neu["arbeitstage"] = ",".join(str(i) for i, v in enumerate(self.tage) if v.get())
        except ValueError as e:
            messagebox.showerror("Eingabe prüfen", str(e))
            return
        self.db.set_einstellungen(neu)
        self.app.reset_rechner()
        self.app.refresh_all()
        messagebox.showinfo("Einstellungen", "Gespeichert.")


# -- Hauptfenster ------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, db=None):
        super().__init__()
        self.db = db or DB()
        self.title(f"Mitarbeiterverwaltung {__version__}")
        self.geometry("1280x740")
        self.minsize(980, 600)
        self._rechner = None
        self.letzte = {}
        stil = ttk.Style(self)
        stil.theme_use("vista" if "vista" in stil.theme_names() else "clam")
        stil.configure("Treeview", rowheight=24)
        stil.configure("Treeview.Heading", font=("TkDefaultFont", 9, "bold"))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tabs = []
        for titel, klasse in (("Mitarbeiter", MitarbeiterTab), ("Zeiterfassung", ZeitenTab),
                              ("Urlaub & Krankheit", AbwesenheitTab), ("Feiertage", FeiertageTab),
                              ("Abrechnung", AbrechnungTab), ("Einstellungen", EinstellungenTab)):
            t = klasse(self)
            self.nb.add(t, text=f"  {titel}  ")
            self.tabs.append(t)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.nb.nametowidget(self.nb.select()).refresh())
        menue = tk.Menu(self)
        datei = tk.Menu(menue, tearoff=0)
        datei.add_command(label="Datensicherung erstellen…", command=self.backup)
        datei.add_command(label="Datenordner öffnen", command=self.ordner)
        datei.add_separator()
        datei.add_command(label="Beenden", command=self.destroy)
        menue.add_cascade(label="Datei", menu=datei)
        hilfe = tk.Menu(menue, tearoff=0)
        hilfe.add_command(label="Über", command=lambda: messagebox.showinfo(
            "Über", f"Mitarbeiterverwaltung {__version__}\n\nDaten: {self.db.pfad}"))
        menue.add_cascade(label="Hilfe", menu=hilfe)
        self.config(menu=menue)
        self.refresh_all()
        if not self.db.mitarbeiter():
            self.nb.select(0)

    def rechner(self):
        if self._rechner is None:
            self._rechner = Rechner(self.db.einstellungen())
        return self._rechner

    def reset_rechner(self):
        self._rechner = None

    def namen(self):
        return {m["id"]: m["name"] for m in self.db.mitarbeiter()}

    def historien(self):
        return {m["id"]: [(h["ab"], h["stundenlohn"]) for h in self.db.lohn_historie(m["id"])]
                for m in self.db.mitarbeiter()}

    def refresh_all(self):
        for t in self.tabs:
            t.refresh()

    def backup(self):
        ziel = filedialog.asksaveasfilename(parent=self, title="Datensicherung", defaultextension=".db",
                                            initialfile=f"Mitarbeiterverwaltung_{date.today().isoformat()}.db",
                                            filetypes=[("Datenbank", "*.db")])
        if ziel:
            self.db.con.commit()
            shutil.copyfile(self.db.pfad, ziel)
            messagebox.showinfo("Datensicherung", f"Gesichert nach:\n{ziel}")

    def ordner(self):
        pfad = os.path.dirname(self.db.pfad)
        if sys.platform.startswith("win"):
            os.startfile(pfad)
        else:
            messagebox.showinfo("Datenordner", pfad)


def main():
    app = App()
    app.mainloop()

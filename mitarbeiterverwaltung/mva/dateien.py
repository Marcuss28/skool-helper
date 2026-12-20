"""Import/Export von Tabellen als CSV (;), XLS und XLSX."""
import csv
import os
from datetime import datetime, time

from .util import parse_datum, parse_zeit, parse_zahl, fmt_datum, fmt_zeit

KOPF_ZEITEN = ["Mitarbeiter", "Datum", "Einsatzort", "Dienstbeginn", "Dienstende", "Pause (Min)",
               "Stunden", "Nachtzuschlag-Zeit", "Nachtstunden", "Bemerkung"]
ENDUNGEN = (".xls", ".xlsx", ".csv")

ALIASE = {
    "name": ("mitarbeiter", "name", "mitarbeitername", "person"),
    "datum": ("datum", "tag", "date"),
    "ort": ("einsatzort", "ort"),
    "beginn": ("dienstbeginn", "beginn", "start", "von", "anfang", "arbeitsbeginn"),
    "ende": ("dienstende", "ende", "bis", "end", "arbeitsende"),
    "pause": ("pause (min)", "pause", "pausen", "pause min", "pause in min"),
    "notiz": ("bemerkung", "notiz", "kommentar", "bemerkungen"),
}


# -- Schreiben ---------------------------------------------------------------
def schreibe_tabelle(pfad, kopf, zeilen, blatt="Daten"):
    """Schreibt Kopf + Zeilen; Format nach Dateiendung (.xls/.xlsx/.csv)."""
    ext = os.path.splitext(pfad)[1].lower()
    if ext == ".csv":
        with open(pfad, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(kopf)
            for z in zeilen:
                w.writerow([str(round(c, 4)).replace(".", ",") if isinstance(c, float) else c
                            for c in z])
    elif ext == ".xls":
        import xlwt
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet(blatt)
        fett = xlwt.easyxf("font: bold on")
        breiten = [len(str(k)) for k in kopf]
        for c, k in enumerate(kopf):
            ws.write(0, c, k, fett)
        for r, z in enumerate(zeilen, start=1):
            for c, v in enumerate(z):
                ws.write(r, c, v)
                breiten[c] = max(breiten[c], len(str(v)))
        for c, b in enumerate(breiten):
            ws.col(c).width = min(b + 2, 40) * 256
        wb.save(pfad)
    elif ext == ".xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter
        wb = Workbook()
        ws = wb.active
        ws.title = blatt
        ws.append(list(kopf))
        for c in ws[1]:
            c.font = Font(bold=True)
        for z in zeilen:
            ws.append(list(z))
        for c in range(len(kopf)):
            ws.column_dimensions[get_column_letter(c + 1)].width = min(
                max(len(str(kopf[c])), *(len(str(z[c])) for z in zeilen)) + 2 if zeilen else 14, 40)
        wb.save(pfad)
    else:
        raise ValueError("Unbekanntes Dateiformat – bitte .xls, .xlsx oder .csv verwenden.")


# -- Lesen -------------------------------------------------------------------
def lese_tabelle(pfad):
    """Liefert alle Zeilen des ersten Blatts als Liste von Listen."""
    ext = os.path.splitext(pfad)[1].lower()
    if ext == ".csv":
        with open(pfad, "rb") as f:
            roh = f.read()
        try:
            text = roh.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = roh.decode("cp1252")
        erste = text.splitlines()[0] if text.strip() else ""
        trenner = max(";,\t", key=erste.count)
        return [z for z in csv.reader(text.splitlines(), delimiter=trenner)]
    if ext == ".xls":
        import xlrd
        wb = xlrd.open_workbook(pfad)
        ws = wb.sheet_by_index(0)
        zeilen = []
        for r in range(ws.nrows):
            zeile = []
            for c in range(ws.ncols):
                zelle = ws.cell(r, c)
                if zelle.ctype == xlrd.XL_CELL_DATE:
                    zeile.append(xlrd.xldate_as_datetime(zelle.value, wb.datemode))
                elif zelle.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    zeile.append("")
                else:
                    zeile.append(zelle.value)
            zeilen.append(zeile)
        return zeilen
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(pfad, data_only=True, read_only=True)
        return [["" if v is None else v for v in row] for row in wb.worksheets[0].iter_rows(values_only=True)]
    raise ValueError("Unbekanntes Dateiformat – bitte .xls, .xlsx oder .csv verwenden.")


def _leer(v):
    return v is None or str(v).strip() == ""


def _pause_min(v):
    """Pause als Minutenzahl; auch Uhrzeit-Format (01:00 = 60 Min) wie im Stundenzettel."""
    if _leer(v):
        return 0
    if isinstance(v, (datetime, time)):
        t = v.time() if isinstance(v, datetime) else v
        return t.hour * 60 + t.minute
    if isinstance(v, str) and ":" in v:
        t = parse_zeit(v)
        return t.hour * 60 + t.minute
    return int(round(parse_zahl(v)))


def _spalten(zeile):
    kopf = [" ".join(str(c).lower().split()) for c in zeile]
    spalte = {}
    for feld, namen in ALIASE.items():
        for n in namen:  # exakter Treffer, sonst Kopf beginnt mit Alias („Dienstbeginn (Uhrzeit)“)
            i = next((i for i, k in enumerate(kopf) if k == n and i not in spalte.values()), None)
            if i is None:
                i = next((i for i, k in enumerate(kopf) if k.startswith(n + " ")
                          and i not in spalte.values()), None)
            if i is not None:
                spalte[feld] = i
                break
    return spalte


def lese_stundenliste(pfad):
    """Liest eine Stundenliste.

    Rückgabe: (datensätze, fehler). Datensatz: name (oder None), datum, beginn,
    ende, pause (int), notiz, zeile. Fehler: Liste von Texten.
    """
    zeilen = lese_tabelle(pfad)
    if not zeilen:
        raise ValueError("Die Datei ist leer.")
    # Kopfzeile suchen (Stundenzettel haben Titelzeilen darüber)
    kopfnr, spalte = 0, _spalten(zeilen[0])
    for nr, z in enumerate(zeilen[:25]):
        sp = _spalten(z)
        if all(f in sp for f in ("datum", "beginn", "ende")):
            kopfnr, spalte = nr, sp
            break
    fehlt = [f for f in ("datum", "beginn", "ende") if f not in spalte]
    if fehlt:
        raise ValueError("Pflichtspalten fehlen: " + ", ".join(fehlt) +
                         ".\nErwartet: " + "; ".join(KOPF_ZEITEN))
    daten, fehler = [], []
    for nr, z in enumerate(zeilen[kopfnr + 1:], start=kopfnr + 2):
        if all(_leer(c) for c in z):
            continue
        if all(_leer(z[spalte[f]] if spalte[f] < len(z) else "") for f in ("datum", "beginn", "ende")):
            continue  # z. B. Summen-/Unterschriftszeilen

        def zelle(feld, z=z):
            i = spalte.get(feld)
            return z[i] if i is not None and i < len(z) else ""
        try:
            pause = _pause_min(zelle("pause"))
            daten.append({
                "name": None if _leer(zelle("name")) else str(zelle("name")).strip(),
                "datum": parse_datum(zelle("datum")),
                "beginn": parse_zeit(zelle("beginn")),
                "ende": parse_zeit(zelle("ende")),
                "pause": pause,
                "notiz": "" if _leer(zelle("notiz")) else str(zelle("notiz")).strip(),
                "ort": "" if _leer(zelle("ort")) else str(zelle("ort")).strip(),
                "zeile": nr,
            })
        except ValueError as e:
            fehler.append(f"Zeile {nr}: {e}")
    return daten, fehler


def zeilen_stundenliste(eintraege, namen, rechner, historien):
    """Exportzeilen für KOPF_ZEITEN. eintraege = Zeilen aus db.zeiten()."""
    from .berechnung import lohn_am
    out = []
    for e in eintraege:
        r = rechner.schicht(e["datum"], e["beginn"], e["ende"], e["pause"],
                            lohn_am(historien.get(e["ma_id"], []), e["datum"]))
        out.append([namen[e["ma_id"]], fmt_datum(e["datum"]), e.get("einsatzort") or "",
                    fmt_zeit(e["beginn"]), fmt_zeit(e["ende"]), e["pause"], round(r["std"], 2),
                    r["nacht_zeit"], round(r["nacht_std"], 2), e["notiz"] or ""])
    return out

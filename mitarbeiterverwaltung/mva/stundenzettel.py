"""Stundenzettel im Layout „Verpflegung / Überstunden und Reisekostenabrechnung“ (xlsx/xls)."""
import os
from datetime import time

from .util import MONATE

KOPF = ["lfd.\nNr.", "Datum", "Einsatzort\n(Straße, Hausnr., PLZ)", "Abfahrt von Wohnort\n(Uhrzeit)",
        "Dienstbeginn\n(Uhrzeit)", "Dienstende\n(Uhrzeit)", "Ankunft an Wohnort\n(Uhrzeit)", "Pause",
        "KM von Wohnung\nbis Einsatzort", "Überstunden\n+ = mehr\n- = weniger\ngeleistet",
        "Verpflegung\n(14 € bei mehr als 8 Std.)", "Nachtzulage\n(Anzahl der Stunden)", "Nachtzeit\n(von–bis)"]
BREITEN = [6, 12, 26, 14, 15, 14, 14, 8, 13, 13, 16, 16, 18]
MIN_ZEILEN = 22

# Stile: Schlüssel -> Eigenschaften (von beiden Renderern verstanden)
STILE = {
    "titel": dict(bold=True, size=12),
    "label": dict(bold=True),
    "wert": dict(),
    "kopf": dict(bold=True, wrap=True, center=True, rand=True, fill="D9D9D9"),
    "text": dict(rand=True),
    "mitte": dict(rand=True, center=True),
    "datum": dict(rand=True, center=True, fmt="DD.MM.YYYY"),
    "zeit": dict(rand=True, center=True, fmt="HH:MM"),
    "zahl": dict(rand=True, fmt="0.00"),
    "eur": dict(rand=True, fmt='#,##0.00 "€"'),
    "sum_label": dict(bold=True, rand=True),
    "sum_zahl": dict(bold=True, rand=True, fmt="0.00"),
    "sum_eur": dict(bold=True, rand=True, fmt='#,##0.00 "€"'),
    "hinweis": dict(italic=True),
}


def blatt(ma, erg, jahr, monat, soll_tag):
    """Baut die Zellbeschreibung eines Blatts. erg = Ergebnis von abrechnung()."""
    zellen, merges, hoehen = {}, [], {}

    def z(r, c, wert, stil="wert"):
        zellen[(r, c)] = (wert, stil)

    teile = ma["name"].rsplit(" ", 1)
    vorname, nachname = (teile[0], teile[1]) if len(teile) == 2 else ("", teile[0])
    z(0, 0, f"Verpflegung / Überstunden und Reisekostenabrechnung  für Monat / Jahr: {MONATE[monat - 1]} {jahr}", "titel")
    merges.append((0, 0, 0, 11))
    z(1, 1, "Name:", "label"); z(1, 2, nachname)
    z(1, 7, "Straße:", "label"); z(1, 8, ma.get("strasse") or "")
    z(2, 1, "Vorname:", "label"); z(2, 2, vorname)
    z(2, 7, "PLZ / Ort:", "label"); z(2, 8, ma.get("plzort") or "")
    for c, k in enumerate(KOPF):
        z(3, c, k, "kopf")
    hoehen[3] = 62
    zeilen = erg["details"]
    for n in range(max(len(zeilen), MIN_ZEILEN)):
        r = 4 + n
        d = zeilen[n] if n < len(zeilen) else None
        z(r, 0, n + 1, "mitte")
        z(r, 1, d["datum"] if d else "", "datum")
        z(r, 2, (d.get("ort") or "") if d else "", "text")
        z(r, 3, "", "zeit")
        z(r, 4, d["beginn"] if d else "", "zeit")
        z(r, 5, d["ende_zeit"] if d else "", "zeit")
        z(r, 6, "", "zeit")
        z(r, 7, time(d["pause"] // 60, d["pause"] % 60) if d else "", "zeit")
        z(r, 8, "", "zahl")
        z(r, 9, round(d["std"] - soll_tag, 2) if d else "", "zahl")
        z(r, 10, d["verpflegung"] if d else "", "eur")
        z(r, 11, round(d["nacht_std"], 2) if d else "", "zahl")
        z(r, 12, (d["nacht_zeit"] or "") if d else "", "mitte")
    ende = 4 + max(len(zeilen), MIN_ZEILEN)
    z(ende, 0, "Summen:", "sum_label")
    merges.append((ende, 0, ende, 8))
    z(ende, 9, round(sum(d["std"] - soll_tag for d in zeilen), 2), "sum_zahl")
    z(ende, 10, erg["verpflegung"], "sum_eur")
    z(ende, 11, round(erg["nacht_std"], 2), "sum_zahl")
    z(ende + 1, 0, "Vergütung:", "sum_label")
    merges.append((ende + 1, 0, ende + 1, 8))
    z(ende + 1, 9, "", "sum_zahl")
    z(ende + 1, 10, erg["verpflegung"], "sum_eur")
    z(ende + 1, 11, round(erg["z_nacht"], 2), "sum_eur")
    z(ende + 2, 0, "Überstunden = Dienstdauer ohne Pause minus Soll-Stunden je Tag. Nachtzulage: Stunden im "
                   "Nachtzeitraum, Vergütung = Nachtzuschlag in €.", "hinweis")
    z(ende + 4, 0, "Ort, Datum: ______________________    Unterschrift des Mitarbeiters: ______________________")
    return dict(zellen=zellen, merges=merges, breiten=BREITEN, hoehen=hoehen)


def schreibe(pfad, blaetter):
    """blaetter: [(titel, blatt-dict)] – Format nach Endung (.xlsx / .xls)."""
    ext = os.path.splitext(pfad)[1].lower()
    titel = _eindeutige_titel([t for t, _ in blaetter])
    if ext == ".xlsx":
        _xlsx(pfad, list(zip(titel, [b for _, b in blaetter])))
    elif ext == ".xls":
        _xls(pfad, list(zip(titel, [b for _, b in blaetter])))
    else:
        raise ValueError("Stundenzettel gibt es als .xlsx oder .xls.")


def _eindeutige_titel(namen):
    out, benutzt = [], set()
    for n in namen:
        t = "".join(ch for ch in n if ch not in '[]:*?/\\')[:28] or "Blatt"
        basis, i = t, 2
        while t.lower() in benutzt:
            t = f"{basis} {i}"
            i += 1
        benutzt.add(t.lower())
        out.append(t)
    return out


def _xlsx(pfad, blaetter):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    dünn = Side(style="thin")
    for titel, b in blaetter:
        ws = wb.create_sheet(titel)
        for (r, c), (wert, stil) in b["zellen"].items():
            st = STILE[stil]
            zelle = ws.cell(row=r + 1, column=c + 1, value=None if wert == "" else wert)
            zelle.font = Font(bold=st.get("bold", False), italic=st.get("italic", False), size=st.get("size", 11))
            zelle.alignment = Alignment(wrap_text=st.get("wrap", False), vertical="center",
                                        horizontal="center" if st.get("center") else None)
            if st.get("rand"):
                zelle.border = Border(left=dünn, right=dünn, top=dünn, bottom=dünn)
            if st.get("fill"):
                zelle.fill = PatternFill("solid", fgColor=st["fill"])
            if st.get("fmt"):
                zelle.number_format = st["fmt"]
        for (r1, c1, r2, c2) in b["merges"]:
            ws.merge_cells(start_row=r1 + 1, start_column=c1 + 1, end_row=r2 + 1, end_column=c2 + 1)
        for i, w in enumerate(b["breiten"]):
            ws.column_dimensions[get_column_letter(i + 1)].width = w
        for r, h in b["hoehen"].items():
            ws.row_dimensions[r + 1].height = h
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(pfad)


def _xls(pfad, blaetter):
    import xlwt
    wb = xlwt.Workbook(encoding="utf-8")
    cache = {}

    def stil(key):
        if key not in cache:
            st = STILE[key]
            teile = [f"font: height {int(st.get('size', 10) * 20)}"
                     + (", bold on" if st.get("bold") else "") + (", italic on" if st.get("italic") else "")]
            ali = "align: vert center" + (", wrap on" if st.get("wrap") else "") + \
                  (", horiz center" if st.get("center") else "")
            teile.append(ali)
            if st.get("rand"):
                teile.append("borders: left thin, right thin, top thin, bottom thin")
            if st.get("fill"):
                teile.append("pattern: pattern solid, fore_colour gray25")
            cache[key] = xlwt.easyxf("; ".join(teile), num_format_str=st.get("fmt", "General"))
        return cache[key]

    for titel, b in blaetter:
        ws = wb.add_sheet(titel)
        merged = {(m[0], m[1]): m for m in b["merges"]}
        verdeckt = {(r, c) for (r1, c1, r2, c2) in b["merges"] for r in range(r1, r2 + 1)
                    for c in range(c1, c2 + 1)} - set(merged)
        for (r, c), (wert, key) in sorted(b["zellen"].items()):
            if (r, c) in verdeckt:
                continue
            if (r, c) in merged:
                _, _, r2, c2 = merged[(r, c)]
                ws.write_merge(r, r2, c, c2, wert, stil(key))
            else:
                ws.write(r, c, wert, stil(key))
        for i, w in enumerate(b["breiten"]):
            ws.col(i).width = int(w * 256)
        for r, h in b["hoehen"].items():
            ws.row(r).height_mismatch = True
            ws.row(r).height = int(h * 20)
        ws.portrait = False
    wb.save(pfad)

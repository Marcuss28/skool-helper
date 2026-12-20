"""Kleine Hilfsfunktionen für Datum, Zeit und Zahlenformate (deutsch)."""
import re
from datetime import date, datetime, time, timedelta

WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]


def parse_datum(wert):
    """Akzeptiert TT.MM.JJJJ, TT.MM.JJ, JJJJ-MM-TT sowie Excel-Werte."""
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, (int, float)):  # Excel-Seriennummer
        return date(1899, 12, 30) + timedelta(days=int(wert))
    s = str(wert).strip()
    for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Ungültiges Datum „{s}“ (erwartet TT.MM.JJJJ)")


def parse_zeit(wert):
    """Akzeptiert HH:MM, H:MM, HH.MM, HHMM, HH sowie Excel-Werte."""
    if isinstance(wert, datetime):
        return wert.time().replace(second=0, microsecond=0)
    if isinstance(wert, time):
        return wert.replace(second=0, microsecond=0)
    if isinstance(wert, (int, float)) and not isinstance(wert, bool):
        if 0 <= wert < 1.0000001:  # Excel-Zeit als Tagesbruchteil
            minuten = round((wert % 1) * 1440)
            return time((minuten // 60) % 24, minuten % 60)
    s = str(wert).strip()
    m = (re.fullmatch(r"(\d{1,2})[:.](\d{2})(?::\d{2})?", s)
         or re.fullmatch(r"(\d{2})(\d{2})", s)
         or re.fullmatch(r"(\d{1,2})()", s))
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if h <= 23 and mi <= 59:
            return time(h, mi)
    raise ValueError(f"Ungültige Uhrzeit „{s}“ (erwartet HH:MM)")


def parse_zahl(wert):
    """Zahl mit deutschem oder englischem Dezimaltrenner."""
    if isinstance(wert, (int, float)):
        return float(wert)
    s = str(wert).strip().replace("€", "").replace(" ", "")
    if s == "":
        raise ValueError("Zahl fehlt")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"Ungültige Zahl „{wert}“")


def fmt_datum(d):
    return d.strftime("%d.%m.%Y")


def fmt_zeit(t):
    return t.strftime("%H:%M")


def fmt_zahl(x, stellen=2):
    return f"{x:.{stellen}f}".replace(".", ",")


def fmt_vz(x):
    """Zahl mit Vorzeichen (+1,50 / -2,00)."""
    return f"{x:+.2f}".replace(".", ",")


def fmt_eur(x):
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + " €"


def fmt_tage(x):
    return f"{x:.1f}".replace(".", ",").replace(",0", "")


def monat_grenzen(jahr, monat):
    erster = date(jahr, monat, 1)
    nach = date(jahr + (monat == 12), monat % 12 + 1, 1)
    return erster, nach - timedelta(days=1)

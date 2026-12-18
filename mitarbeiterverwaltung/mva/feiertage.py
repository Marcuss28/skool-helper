"""Gesetzliche Feiertage Deutschlands inkl. beweglicher Feiertage (Ostern-abhängig)."""
from datetime import date, timedelta

BUNDESLAENDER = {
    "BW": "Baden-Württemberg", "BY": "Bayern", "BE": "Berlin",
    "BB": "Brandenburg", "HB": "Bremen", "HH": "Hamburg", "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen", "RP": "Rheinland-Pfalz", "SL": "Saarland",
    "SN": "Sachsen", "ST": "Sachsen-Anhalt", "SH": "Schleswig-Holstein",
    "TH": "Thüringen",
}

# Feiertage mit 150 % (§ 3b EStG: 25./26.12. und 1. Mai)
HOHE_FEIERTAGE = {(12, 25), (12, 26), (5, 1)}


def ostersonntag(jahr):
    """Gaußsche Osterformel (gregorianischer Kalender)."""
    a = jahr % 19
    b, c = divmod(jahr, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat, tag = divmod(h + l - 7 * m + 114, 31)
    return date(jahr, monat, tag + 1)


def feiertage(jahr, land="NW"):
    """Liefert {datum: name} der gesetzlichen Feiertage des Bundeslands."""
    o = ostersonntag(jahr)
    t = {
        date(jahr, 1, 1): "Neujahr",
        o - timedelta(days=2): "Karfreitag",
        o + timedelta(days=1): "Ostermontag",
        date(jahr, 5, 1): "Tag der Arbeit",
        o + timedelta(days=39): "Christi Himmelfahrt",
        o + timedelta(days=50): "Pfingstmontag",
        date(jahr, 10, 3): "Tag der Deutschen Einheit",
        date(jahr, 12, 25): "1. Weihnachtstag",
        date(jahr, 12, 26): "2. Weihnachtstag",
    }
    if land in ("BW", "BY", "ST"):
        t[date(jahr, 1, 6)] = "Heilige Drei Könige"
    if land in ("BE", "MV"):
        t[date(jahr, 3, 8)] = "Internationaler Frauentag"
    if land == "BB":
        t[o] = "Ostersonntag"
        t[o + timedelta(days=49)] = "Pfingstsonntag"
    if land in ("BW", "BY", "HE", "NW", "RP", "SL"):
        t[o + timedelta(days=60)] = "Fronleichnam"
    if land == "SL":
        t[date(jahr, 8, 15)] = "Mariä Himmelfahrt"
    if land == "TH":
        t[date(jahr, 9, 20)] = "Weltkindertag"
    if land in ("BB", "MV", "SN", "ST", "TH", "HB", "HH", "NI", "SH"):
        t[date(jahr, 10, 31)] = "Reformationstag"
    if land in ("BW", "BY", "NW", "RP", "SL"):
        t[date(jahr, 11, 1)] = "Allerheiligen"
    if land == "SN":  # Mittwoch vor dem 23. November
        d = date(jahr, 11, 22)
        while d.weekday() != 2:
            d -= timedelta(days=1)
        t[d] = "Buß- und Bettag"
    return t


def ist_hoher_feiertag(d):
    return (d.month, d.day) in HOHE_FEIERTAGE

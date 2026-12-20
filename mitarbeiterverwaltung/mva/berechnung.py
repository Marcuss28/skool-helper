"""Lohn- und Zuschlagsberechnung (minutengenau, auch über Mitternacht)."""
from datetime import date, datetime, time, timedelta

from .feiertage import feiertage, ist_hoher_feiertag

DEFAULTS = {
    "bundesland": "NW",
    "nacht_von": "22:00",
    "nacht_bis": "06:00",
    "z_nacht": 25.0,          # % Nachtzuschlag
    "z_sonntag": 50.0,        # % Sonntagszuschlag
    "z_feiertag": 125.0,      # % gesetzlicher Feiertag
    "z_feiertag_hoch": 150.0, # % 25./26.12., 1. Mai
    "z_heiligabend": 150.0,   # % 24.12. ab 14 Uhr
    "z_silvester": 125.0,     # % 31.12. ab 14 Uhr
    "pause_modus": "normal",  # normal = Pause zuerst aus Zeit ohne Zuschlag, anteilig = gleichmäßig
    "verpflegung_betrag": 14.0,  # € je Schicht, 0 = aus
    "verpflegung_ab": 8.0,       # bei Dienstdauer (Beginn bis Ende) von mehr als x Std.
    "folgetag_bis_4": True,   # Sonn-/Feiertag gilt auch 0-4 Uhr des Folgetags
    "arbeitstage": "0,1,2,3,4",
    "urlaub_bezahlt": True,
    "krank_bezahlt": True,
}


def _hm(s):
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


class Rechner:
    """Berechnet Stunden, Grundlohn und Zuschläge einer Schicht.

    Regeln:
      * Nachtzuschlag je Minute im Nachtfenster (Standard 20-6 Uhr).
      * Tageszuschlag je Minute = höchster zutreffender Satz aus Sonntag,
        Feiertag, 24.12./31.12. ab 14 Uhr (keine Addition untereinander).
      * Nacht- und Tageszuschlag werden addiert (z. B. Sonntagnacht 25+50 %).
      * Optional gelten Sonn-/Feiertage bis 4 Uhr des Folgetags (§ 3b EStG).
      * Pause (Einstellung): „normal“ = zuerst aus der Zeit ohne Nachtzuschlag
        abgezogen (wie im Stundenzettel), „anteilig“ = gleichmäßig verteilt.
    """

    def __init__(self, einstellungen=None):
        self.s = dict(DEFAULTS)
        self.s.update(einstellungen or {})
        self.land = self.s["bundesland"]
        self.nv = _hm(self.s["nacht_von"])
        self.nb = _hm(self.s["nacht_bis"])
        self.arbeitstage = {int(x) for x in str(self.s["arbeitstage"]).split(",") if x != ""}
        self._ft = {}
        self._min = {}

    # -- Kalender ---------------------------------------------------------
    def feiertage(self, jahr):
        if jahr not in self._ft:
            self._ft[jahr] = feiertage(jahr, self.land)
        return self._ft[jahr]

    def feiertag_name(self, d):
        return self.feiertage(d.year).get(d)

    def ist_nacht(self, minute_des_tages):
        m = minute_des_tages
        if self.nv > self.nb:
            return m >= self.nv or m < self.nb
        return self.nv <= m < self.nb

    def _satz_feiertag(self, d):
        return self.s["z_feiertag_hoch"] if ist_hoher_feiertag(d) else self.s["z_feiertag"]

    def tageszuschlag(self, dt):
        """(Prozent, Art, Bezeichnung) für die Minute dt; Art: sonntag/feiertag/''."""
        d = dt.date()
        beste = (0.0, "", "")

        def pruefe(p, art, name):
            nonlocal beste
            if p > beste[0]:
                beste = (p, art, name)

        name = self.feiertag_name(d)
        if name:
            pruefe(self._satz_feiertag(d), "feiertag", name)
        if d.weekday() == 6:
            pruefe(self.s["z_sonntag"], "sonntag", "Sonntag")
        if d.month == 12 and d.day == 24 and dt.hour >= 14:
            pruefe(self.s["z_heiligabend"], "feiertag", "Heiligabend")
        if d.month == 12 and d.day == 31 and dt.hour >= 14:
            pruefe(self.s["z_silvester"], "feiertag", "Silvester")
        if self.s["folgetag_bis_4"] and dt.hour < 4:
            v = d - timedelta(days=1)
            vn = self.feiertag_name(v)
            if vn:
                pruefe(self._satz_feiertag(v), "feiertag", vn + " (Folgetag)")
            if v.weekday() == 6:
                pruefe(self.s["z_sonntag"], "sonntag", "Sonntag (Folgetag)")
        return beste

    def _minute(self, dt):
        if dt not in self._min:
            nacht = self.ist_nacht(dt.hour * 60 + dt.minute)
            self._min[dt] = (nacht,) + self.tageszuschlag(dt)
        return self._min[dt]

    # -- Schicht ----------------------------------------------------------
    @staticmethod
    def schichtgrenzen(datum, beginn, ende):
        start = datetime.combine(datum, beginn)
        stop = datetime.combine(datum, ende)
        if stop <= start:
            stop += timedelta(days=1)
        return start, stop

    def schicht(self, datum, beginn, ende, pause_min, stundenlohn):
        start, stop = self.schichtgrenzen(datum, beginn, ende)
        gesamt = int((stop - start).total_seconds() // 60)
        pause_min = min(max(pause_min, 0), gesamt)
        minuten = [self._minute(start + timedelta(minutes=i)) for i in range(gesamt)]
        if self.s["pause_modus"] == "anteilig":
            gewicht = [(gesamt - pause_min) / gesamt if gesamt else 0.0] * gesamt
        else:  # Pause zuerst aus Minuten ohne Nachtzuschlag
            gewicht = [1.0] * gesamt
            wert = lambda i: (minuten[i][0], minuten[i][1])  # erst ohne Nacht, dann geringster Tageszuschlag
            for i in sorted(range(gesamt), key=wert)[:pause_min]:
                gewicht[i] = 0.0
        nacht_min = so_min = ft_min = 0.0
        z_nacht = z_tag = 0.0
        hinweise, nacht_zeiten, lauf = [], [], None
        satz = stundenlohn / 60.0
        for i, (nacht, p, art, name) in enumerate(minuten):
            w = gewicht[i]
            if nacht:
                lauf = i if lauf is None else lauf
            elif lauf is not None:
                nacht_zeiten.append((lauf, i))
                lauf = None
            if nacht:
                nacht_min += w
                z_nacht += satz * w * self.s["z_nacht"] / 100.0
            if art:
                z_tag += satz * w * p / 100.0
                if art == "sonntag":
                    so_min += w
                else:
                    ft_min += w
                if name not in hinweise:
                    hinweise.append(name)
        if lauf is not None:
            nacht_zeiten.append((lauf, gesamt))
        if nacht_min:
            hinweise.insert(0, "Nacht")
        std = sum(gewicht) / 60.0
        nacht_zeit = "; ".join(
            f"{(start + timedelta(minutes=a)):%H:%M}–{(start + timedelta(minutes=b)):%H:%M}"
            for a, b in nacht_zeiten)
        return {
            "std": std, "nacht_std": nacht_min / 60.0,
            "sonntag_std": so_min / 60.0, "feiertag_std": ft_min / 60.0,
            "grund": std * stundenlohn, "z_nacht": z_nacht, "z_tag": z_tag,
            "dauer_std": gesamt / 60.0, "ende": stop, "hinweis": ", ".join(hinweise), "nacht_zeit": nacht_zeit,
        }

    # -- Abwesenheiten ----------------------------------------------------
    def abwesenheitstage(self, von, bis, jahr=None, monat=None):
        """Arbeitstage (laut Einstellung, ohne Feiertage) im Zeitraum."""
        tage = []
        d = von
        while d <= bis:
            if ((jahr is None or d.year == jahr) and (monat is None or d.month == monat)
                    and d.weekday() in self.arbeitstage and not self.feiertag_name(d)):
                tage.append(d)
            d += timedelta(days=1)
        return tage


def lohn_am(historie, datum):
    """historie: [(gueltig_ab: date, stundenlohn)] – Lohn am Stichtag."""
    lohn = None
    for ab, wert in sorted(historie):
        if ab <= datum:
            lohn = wert
    if lohn is None:
        lohn = sorted(historie)[0][1] if historie else 0.0
    return lohn


def abrechnung(rechner, ma, historie, zeiten, abwesenheiten, jahr, monat):
    """Monatsabrechnung eines Mitarbeiters.

    zeiten: [{datum, beginn, ende, pause}], abwesenheiten: [{typ, von, bis}]
    """
    erg = dict(std=0.0, nacht_std=0.0, sonntag_std=0.0, feiertag_std=0.0,
               grund=0.0, z_nacht=0.0, z_tag=0.0, verpflegung=0.0, verpflegung_tage=0,
               urlaub_tage=0, urlaub_eur=0.0, krank_tage=0, krank_eur=0.0,
               unbezahlt_tage=0, details=[])
    for z in sorted(zeiten, key=lambda z: (z["datum"], z["beginn"])):
        if (z["datum"].year, z["datum"].month) != (jahr, monat):
            continue
        r = rechner.schicht(z["datum"], z["beginn"], z["ende"], z["pause"],
                            lohn_am(historie, z["datum"]))
        r["datum"], r["beginn"], r["ende_zeit"] = z["datum"], z["beginn"], z["ende"]
        r["pause"], r["ort"] = z["pause"], z.get("einsatzort") or ""
        r["verpflegung"] = (rechner.s["verpflegung_betrag"]
                            if r["dauer_std"] > rechner.s["verpflegung_ab"] else 0.0)
        erg["verpflegung"] += r["verpflegung"]
        erg["verpflegung_tage"] += r["verpflegung"] > 0
        erg["details"].append(r)
        for k in ("std", "nacht_std", "sonntag_std", "feiertag_std", "grund", "z_nacht", "z_tag"):
            erg[k] += r[k]
    gezaehlt = {"Urlaub": set(), "Krank": set(), "Unbezahlt": set()}
    for a in abwesenheiten:
        if a["typ"] in gezaehlt:
            gezaehlt[a["typ"]].update(rechner.abwesenheitstage(a["von"], a["bis"], jahr, monat))
    tagesstd = ma.get("soll_std_tag", 8.0)
    for typ, key, bezahlt in (("Urlaub", "urlaub", rechner.s["urlaub_bezahlt"]),
                              ("Krank", "krank", rechner.s["krank_bezahlt"])):
        tage = gezaehlt[typ]
        erg[key + "_tage"] = len(tage)
        if bezahlt:
            erg[key + "_eur"] = sum(tagesstd * lohn_am(historie, d) for d in tage)
    erg["unbezahlt_tage"] = len(gezaehlt["Unbezahlt"])
    # Soll-Stunden: Arbeitstage des Monats (ohne Feiertage) abzüglich Urlaub/Krank/unbezahlt
    erster, letzter = date(jahr, monat, 1), date(jahr + (monat == 12), monat % 12 + 1, 1) - timedelta(days=1)
    sollTage = set(rechner.abwesenheitstage(erster, letzter, jahr, monat))
    frei = gezaehlt["Urlaub"] | gezaehlt["Krank"] | gezaehlt["Unbezahlt"]
    erg["soll_std"] = len(sollTage - frei) * tagesstd
    erg["ueber_std"] = erg["std"] - erg["soll_std"]
    erg["brutto"] = (erg["grund"] + erg["z_nacht"] + erg["z_tag"]
                     + erg["urlaub_eur"] + erg["krank_eur"])
    erg["gesamt"] = erg["brutto"] + erg["verpflegung"]  # Verpflegung: steuerfreie Pauschale
    return erg

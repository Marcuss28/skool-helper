# Mitarbeiterverwaltung

Windows-Programm (Python/tkinter) für kleine Betriebe mit Nachtarbeit.

## Funktionen
- **Mitarbeiter** mit Stundenlohn-Verlauf (Lohn „gültig ab“), Soll-Std./Tag, Urlaubsanspruch
- **Zeiterfassung** inkl. Schichten über Mitternacht, Pausen, Schichtserien
- **Urlaub & Krankheit** mit Urlaubskonto (Anspruch, Übertrag, Rest), Überschneidungs- und Kontowarnung
- **Feiertage** je Bundesland, bewegliche Feiertage aus dem Osterdatum berechnet
- **Zuschläge** minutengenau: Nacht (22–6 Uhr, einstellbar), Sonntag, Feiertag, 25./26.12./1. Mai, Heiligabend/Silvester ab 14 Uhr,
  optional Sonn-/Feiertag bis 4 Uhr des Folgetags; Nacht + Sonn-/Feiertag werden addiert. Alle Sätze einstellbar.
- **Abrechnung** pro Monat (Grundlohn, Zuschläge, Urlaub/Krank), Detailansicht je Mitarbeiter
- **Import/Export** von Stundenlisten und Abrechnung als `.xls`, `.xlsx` und `.csv` (Trennzeichen `;`)

## Stundenliste (Import-Format)
Spalten: `Mitarbeiter; Datum; Einsatzort; Dienstbeginn; Dienstende; Pause (Min); Stunden; Nachtzuschlag-Zeit; Nachtstunden; Bemerkung`
(Pflicht: Datum, Beginn, Ende; „Stunden“ wird ignoriert; Endzeit ≤ Beginn = über Mitternacht;
Datum = Schichtbeginn). Am einfachsten: einmal exportieren und als Vorlage nutzen.
Schon vorhandene identische Schichten werden beim Import übersprungen.

## EXE erhalten
- **Lokal unter Windows:** `build.bat` doppelklicken → Ordner `dist\Mitarbeiterverwaltung\` (darin `Mitarbeiterverwaltung.exe`, den ganzen Ordner behalten)
  (Python 3.10+ nötig). Ohne EXE: `starten.bat`.
- **Über GitHub:** Workflow „Mitarbeiterverwaltung (Windows-EXE)“ unter *Actions* starten und das Artifact laden.

Daten liegen in `%APPDATA%\Mitarbeiterverwaltung\daten.db` (Sicherung über Menü *Datei*).

## Hinweis
Alle Beträge sind Brutto-Orientierungswerte ohne Steuer/Sozialabgaben. Pausen werden anteilig über die Schicht verteilt.
Tests: `python -m unittest discover -s tests`

## Stundenzettel
Tab *Abrechnung* → **Stundenzettel…** erzeugt das Formular „Verpflegung / Überstunden und Reisekostenabrechnung“
(`.xlsx` oder `.xls`) für den gewählten Mitarbeiter, ohne Auswahl für alle (ein Blatt je Mitarbeiter): Datum, Einsatzort,
Dienstbeginn/-ende, Pause, Überstunden, Verpflegung, Nachtzulage (Std.) und Nachtzeit. Straße und PLZ/Ort kommen aus den Mitarbeiterdaten; Fahrzeiten/KM bleiben zum
Handausfüllen leer.

## Virenscanner (z. B. Bitdefender)
Die EXE ist als Ordner (`--onedir`) gebaut, nicht als selbstentpackende Einzeldatei – das löst weit weniger
Fehlalarme aus. Hilft das nicht: Ordner in den Bitdefender-Ausnahmen eintragen (Schutz → Antivirus →
Einstellungen → Ausnahmen verwalten) oder ohne EXE per `starten.bat` (Python) starten.

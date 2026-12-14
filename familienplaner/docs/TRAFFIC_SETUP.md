# Verkehrs-App

Unter **Apps → Verkehr** zeigt der Familienplaner für gespeicherte Strecken (Arbeit, Schule, Oma …)
die aktuelle Fahrzeit, die Ankunftszeit und Staus entlang der Strecke. Die Anzeige wird alle 5 Minuten
aktualisiert, solange die App geöffnet ist.

## Ohne Einrichtung

Ohne API-Schlüssel berechnet der Familienplaner Strecke und **übliche Fahrzeit ohne Verkehrslage** über
OpenStreetMap (öffentlicher OSRM-Server). Adressen werden wie bei den Aktivitäten über Nominatim gesucht.

## Live-Verkehr mit TomTom (kostenlos)

1. Auf <https://developer.tomtom.com> registrieren (kostenlos, keine Kreditkarte).
2. Im **Dashboard → API Keys** den vorhandenen Schlüssel kopieren oder einen neuen anlegen.
3. Im Familienplaner **Einstellungen → Verkehr** öffnen (Admin-PIN), Schlüssel eintragen, **Speichern**.
   Alternativ in `/etc/familienplaner/config.yaml` unter `traffic: tomtom_api_key:` eintragen.

Der kostenlose Tarif erlaubt 2.500 Abfragen pro Tag. Eine Strecke kostet eine Abfrage je Aktualisierung,
Ergebnisse werden 2 Minuten zwischengespeichert. Drei Strecken bei 12 Stunden geöffneter App brauchen etwa
430 Abfragen pro Tag.

## Bedienung

- **+ Strecke speichern:** Name, Symbol, Start (leer = Wohnort aus den Einstellungen) und Ziel.
  Strecken lassen sich ohne Admin-PIN anlegen und ändern, wie Termine.
- **Andere Strecke:** einmalige Abfrage, die sich anschließend speichern lässt.
- Die Karte zeigt die schnellste Route (grün mit Live-Verkehr, blau ohne), Staus farbig
  (gelb leicht, orange mittel, rot stark, dunkelrot gesperrt) und Alternativen gestrichelt (antippen zum Wechseln).
- **Kartenoptionen** unter der Karte (werden pro Gerät gemerkt):
  - Kartenart: **Straße** (OpenStreetMap), **Gelände** (OpenTopoMap), **TomTom** und **Nacht** (nur mit Schlüssel;
    ohne eigene Wahl passt sich TomTom dem hellen/dunklen Farbschema an)
  - **Verkehrsfluss** (Straßen eingefärbt nach aktueller Geschwindigkeit) und **Störungen** (Unfälle, Baustellen,
    Sperrungen), beide nur mit TomTom-Schlüssel
  - **Alternativen** ein-/ausblenden, **Ganze Strecke** zoomt zurück auf die Route
- TomTom-Kacheln laufen über den Pi, der Schlüssel gelangt nicht in den Browser. Der kostenlose Tarif enthält
  50.000 Kartenkacheln pro Tag.

## Adressvorschläge

Alle Adress- und Ortsfelder (Verkehr, Aktivitätensuche, Wohnort, Ort im Termin) schlagen ab 3 Zeichen
passende Adressen vor, bevorzugt in der Nähe des Wohnorts und in Deutschland, Österreich und der Schweiz.
Die Vorschläge kommen von Photon (komoot, OpenStreetMap-Daten). Ein gewählter Vorschlag wird mit seinen
Koordinaten gespeichert, spätere Abfragen brauchen dafür keinen weiteren Dienst.
- **Navigation** (nur am Handy/Laptop) öffnet die Strecke in Google Maps.

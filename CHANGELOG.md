# Änderungsprotokoll

*[🇬🇧 English version](CHANGELOG.en.md)*

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.

## Unveröffentlicht

### Behoben

- Der Diagnose-Download funktioniert jetzt auch, wenn die Einrichtung fehlschlägt (statt mit einem Fehler abzubrechen); er enthält dann den Zustand des Eintrags.
- Ein Stör-Byte `0x0D` oder der Rest eines fremden Telegramms (z. B. von einem zweiten Client an der Bridge) lässt eine gültige Antwort nicht mehr verloren gehen; der Parser synchronisiert sich neu.
- Antwortet das Gerät gar nicht (ausgeschaltet, falsche Baudrate), bricht die Abfrage nach drei erfolglosen Befehlen ab (etwa 9 s statt etwa 60 s).
- Der Sensor „Fehlgeschlagene Abfragen“ wird auch während eines andauernden Ausfalls aktualisiert (vorher erst nach der Erholung).
- Der Reparaturhinweis „Keine Daten“ erscheint auch, wenn der Ausfall schon beim Start oder bei einem Neuladen besteht, und wird beim Entfernen der Integration gelöscht.
- Neukonfiguration: Ein selbst vergebener Name des Eintrags bleibt erhalten; nur ein automatisch erzeugter Titel folgt der neuen Verbindung (auch beim Wechsel von TCP zu USB).
- Unerwartete Fehler beim Prüfen der Verbindung werden ins Log geschrieben.
- README: Hinweis, dass die Entity-IDs bei Serial over TCP den Host enthalten.
- **Achtung:** Der Binärsensor „Regeneration aktiv“ ist nur noch während der Regenerationsschritte 1–10 an. Bisher war er bei jedem Schritt außer „Säulen in Betrieb“ an, also auch bei den T-Schritten (z. B. „T-Power On“), die etwa alle drei Stunden unabhängig von einer Regeneration laufen. Automationen auf „Regeneration läuft“ lösen dadurch nicht mehr mehrmals täglich aus.
- **Achtung:** Der Sensor „Regenerationen seit Service“ hat jetzt die State-Class `total_increasing` (vorher `total`), damit der Service-Reset keine negative Differenz in der Langzeitstatistik erzeugt. Home Assistant kann dazu einen Hinweis in den Reparaturen anzeigen; die Statistik lässt sich dort korrigieren.
- Nach einem längeren Ausfall (drei fehlgeschlagene Abfragen in Folge) werden die alten Werte verworfen. Antwortet das Gerät danach nur teilweise, zeigen die übrigen Sensoren nicht mehr stundenalte Werte als aktuell, sondern sind nicht verfügbar.
- Optionen: Ein Regenerations-Abfrageintervall, das länger als das Abfrageintervall ist, wird abgelehnt (es wurde bisher stillschweigend ignoriert).
- Das Gerät zeigt jetzt die Firmwareversion (Leistungselektronik) an.
- Beim Schließen der Verbindung wartet die Integration nicht mehr unbegrenzt auf die Gegenstelle.
- README: Hinweis, dass IPv6-Adressen nicht unterstützt werden; Übersetzungen und Dokumentation vereinheitlicht.
- Neu konfigurieren: Bleibt das Ziel (Port bzw. Host) gleich, gibt die laufende Verbindung es für die Prüfung kurz frei. Bisher scheiterte die Prüfung mit „Verbindung fehlgeschlagen“, wenn eine Bridge nur eine Verbindung erlaubt oder der serielle Port bereits belegt war.
- Der Hostname bei „Serial over TCP“ wird kleingeschrieben gespeichert; derselbe Host in anderer Schreibweise gilt nun als bereits konfiguriert (kein doppelter Eintrag mehr). Die Fehlermeldung bei ungültigem Host nennt die Einschränkungen (kein IPv6, kein Port, kein Pfad).

## 1.4.1 – 2026-11-30

### Behoben

- Neukonfiguration nur der Baudrate bei gleichem Port brach mit „bereits konfiguriert“ ab, statt zu speichern. Abgebrochen wird nur noch, wenn ein anderer Eintrag den Port bereits verwendet.
- Schlägt die Einrichtung nach dem Verbindungsaufbau fehl, wird die Verbindung nun geschlossen.
- Der Diagnose-Download schwärzt Host und Port jetzt auch in der Fehlermeldung der letzten Ausnahme.

## 1.4.0 – 2026-11-08

### Neu

- Option „Verbindung dauerhaft offen halten“. Standardmäßig bleibt alles wie bisher: Die Verbindung wird nach jeder Abfrage geschlossen. Bei Fehlern wird sie auch mit der Option geschlossen und neu aufgebaut.

## 1.3.0 – 2026-10-24

### Neu

- Sensor „Regenerierende Säule“ (Keine / Säule 1 / Säule 2) aus Bit 7 des Regenerationsschritts. Bit 7 wechselt bei jeder Regeneration und ist an der Anlage über fünf Regenerationen bestätigt (die Restkapazität der Säule springt nach der Regeneration zurück). Bei den T-Schritten (`T-Power On …`) hat das Bit eine andere Bedeutung und wird nicht ausgewertet.

## 1.2.0 – 2026-10-24

### Neu

- Optionale Diagnosesensoren „Kalenderwoche des Geräts“ (`0x27`) und „Verbrauch 24 h (Höchstwert?)“ (`0x09`), beide standardmäßig deaktiviert; die Bedeutung ist aus der Anzeige von SoftControl abgeleitet.
- Die Pause zwischen zwei Befehlen beträgt 0,2 statt 0,5 s (wie bei SoftControl); eine volle Abfrage dauert damit etwa 3,5 statt 8,5 s.

## 1.1.0 – 2026-10-15

### Achtung beim Update

- **Home Assistant 2026.10 oder neuer** ist erforderlich (Portauswahl von Home Assistant).
- Die Verbindung wird jetzt als ein Wert gespeichert (`serial_port`, bei TCP als `socket://host:port`); die Unique-ID ist die Verbindung selbst. Bestehende Einträge werden automatisch migriert. Die Baudrate gehört jetzt zur Verbindung und wird über **Neu konfigurieren** geändert; die Optionen enthalten nur noch die Abfrageintervalle.
- Die Integration hängt von `usb` ab (wird automatisch geladen).

### Neu

- Einrichtung und Neukonfiguration beginnen mit einem Menü **USB / seriell** oder **Netzwerk (ser2net / TCP)**; die Verbindungsart lässt sich nachträglich wechseln.
- Auswahl des seriellen Ports über die Portauswahl von Home Assistant.
- Diagnosesensoren „Letzte erfolgreiche Abfrage“ und „Fehlgeschlagene Abfragen“.
- Reparaturhinweis, wenn seit über 10 Minuten keine Abfrage erfolgreich war.
- Das Gerät kann in der Oberfläche entfernt werden.

### Intern

- Tests und CI laufen mit Python 3.14 und Home Assistant 2026.10.

## 1.0.0 – 2026-10-15

### Achtung beim Update

- **Gerätetyp** und **Regenerationsschritt** sind jetzt Enum-Sensoren. Der Zustand ist ein Schlüssel (`type_12`, `step_0`), die Anzeige wird übersetzt. Automationen oder Templates, die auf die bisherigen deutschen Texte prüfen, müssen angepasst werden. Unbekannte Werte liefern keinen Zustand mehr.
- Die **Sensorklassen** haben sich geändert: Wasserverbrauch 24 h sowie Soll- und Restkapazität sind reine Messwerte ohne Wasser-Geräteklasse. Der Spitzendurchfluss nutzt die Geräteklasse Durchflussrate.
- TCP-Einträge werden automatisch migriert (Unique-ID ohne `.0` am Port).
- Liter-Werte werden für **neue** Entities ohne Nachkommastellen angezeigt, der Salzverbrauch mit zwei. Bestehende Entities behalten ihre Anzeige, bis die Anzeigegenauigkeit in den Entity-Einstellungen geändert wird.

### Neu

- Sensoren „Restkapazität Säule 1/2 (Prozent)“ und Binärsensor „Regeneration aktiv“.
- Der Regenerationsschritt wird schneller abgefragt (Standard 15 s) als die übrigen Werte (Standard 60 s); beide Intervalle sind einstellbar.
- Auswahl erkannter serieller Ports im Assistenten; Dokumentation und Texte für ser2net.
- Verbindung (Port, Host, TCP-Port) lässt sich neu konfigurieren.
- Diagnose-Download mit geschwärzter Konfiguration, Werten und Roh-Frames.
- Sensoren werden nur für Werte angelegt, die die Anlage tatsächlich meldet.
- Das Gerät heißt wie der Konfigurationseintrag.
- Symbole für die Sensoren und ein eigenes Logo für die README.

### Behoben

- Antworten auf einen anderen Befehl (Echo, verspätete oder fremde Antworten bei einem zweiten Client) brechen den Poll nicht mehr ab.
- Einzelne fehlgeschlagene Befehle machen nicht mehr alle Sensoren „nicht verfügbar“; Werte verfallen erst nach drei verpassten Abfragen.
- Skalierte Werte (Salzverbrauch) ohne Gleitkomma-Rauschen.
- Der TCP-Port wurde als Kommazahl gespeichert (`8899.0`) und landete so in der Unique-ID.

### Intern

- CI mit pytest und ruff, Dependabot, Home-Assistant-Integrationstests.

## 0.3.0

Vorherige Version (Stand der Erstveröffentlichung im Repository).

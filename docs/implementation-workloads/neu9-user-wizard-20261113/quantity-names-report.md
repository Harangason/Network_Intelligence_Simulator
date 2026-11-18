# Fachliche Namen für deklarierte Mengen – 16./17. November 2026

Die Korrektur ist lokal und nativ geprüft. Der vollständige Release-Lauf ist aktiv; die Namenskorrektur ist noch nicht produktiv. Produktiv bleibt die bereits vollständig geprüfte kompakte Referenzmaske mit der Zwecktextkorrektur (Image `1c81076138…`, Build `5276665c2046`).

## Befund im tatsächlichen Entwurf

Im Originaltab von „neu 9“ wurden 100 Sensoren, 100 Aktoren, die Hardwareprüfung und die neun ursprünglichen Funktionsentscheidungen intern validiert (34 Modellantworten). Die anschließende Anschlussvorschau zeigte jedoch Namen wie `**50 Funktions-ECUs**1`. Das erfüllt die Anforderung nach fachlich benannten ECUs nicht. Der Lauf wurde regulär über „Abbrechen“ beendet. Es wurde kein Referenzmodell übernommen, kein START ausgeführt und keine kanonische Simulation gestartet.

Der ursprüngliche Tab enthält weiterhin 78 übernommene Quellenbefunde und die acht bestätigten Gateway-Zuordnungen. Vor einem dauerhaft gespeicherten START darf er nicht neu geladen werden.

Ursache im Produkt: Der bestehende Quellkatalog erweitert Mengenangaben zu nummerierten Plätzen. Compiler und Validator behandelten diese anschließend wie individuell benannte Quellgeräte. Die native Planung durfte deshalb keine fachlichen Namen auswählen. Eine getrennte Offline-Reproduktion bestätigte denselben Fehler, ohne Projektdaten zu schreiben.

## Umsetzung

Der bestehende Inventar-, Codec- und Validierungspfad unterscheidet jetzt eindeutig unbenannte Mengenplätze von geschützten Namen. Die festen Mengen, Rollen, Quellenkontexte und technischen Identitäten bleiben gebunden. Innerhalb des bestehenden Acht-Platz-Bündels darf das lokale Modell fachliche Namen vorschlagen. Wörtliche, bestätigte und mehrdeutige Namen bleiben geschützt.

Der Schutz berücksichtigt auch manuell bestätigte Funktionszuordnungen aus den geprüften Quellenangaben und verwendet die bestehende Aliasidentität des Ausführerpfads. Neue fachliche Namen erhalten im vorhandenen Herkunftsnachweis ausdrücklich `REFERENCE_ASSUMPTION`.

Keine neue Registry, Persistenz, API oder Berechnungsengine. Originalquelle, Review/Apply/START, Mengenprüfungen und offene Geräte-, PHY-, Orts- und Sicherheitsbelege bleiben erhalten.

## Tatsächliche Nachweise

| Prüfung | Ergebnis | Grenze |
|---|---|---|
| Erste gezielte Runde | 341 PASS, 1 FAIL; Original-XML erhalten | Der Test für explizite Namen enthielt nur „3 Controller“. Seine Quelle wurde um drei tatsächlich benannte Controller ergänzt; sämtliche ursprünglichen Schutzprüfungen bleiben erhalten. |
| Vollständiger Referenzsatz | 695 PASS, eine bekannte Pydantic-Warnung, 2242,90 s | Stand vor der letzten Ergänzung für manuell bestätigte Zuordnungen; eigener Quellstand und Diff erhalten. |
| Zusätzliche Gegenprobe | Fehlender Schutz eines manuell zugewiesenen Controllers nachgewiesen und behoben | Reiner Offline-Fall; keine kanonischen Schreibvorgänge. |
| Finale gezielte Prüfung | 84 PASS, 260,67 s | Namen, Mengen, Literalnamen, Codec, Scope, Abschluss, Ausführer und manuelle Zuordnung einschließlich Groß-/Kleinschreibung. |
| Finale native Prüfung | Acht fachliche ECU-Namen, Gateway erhalten; PASS, 166,4 s, 891 Ausgabetokens | Vollständiger erhaltener historischer Kontext mit 77 Fakten; kein aktueller 78-Fakten-/251-Teilnehmer-/Wizard-/Simulationsabschluss. Beide aktuellen Modulhashes stimmen überein. |
| Diff und Strukturinventur | PASS; keine fehlenden Pfade | Keine neuen Anwendungsdateien. |

Die native Prüfung liefert Motorsteuergerät, Getriebesteuergerät, Batteriemanagement, Bremsregelsystem, Lenkungssteuergerät, Fahrwerksteuergerät, Klimasteuergerät und Body Control Module. Ihre Originalantwort und der vollständige Request bleiben getrennt von allen früheren Versuchen erhalten. Kein Probe- oder Fixture-Modell wird in das Nutzerprojekt übernommen.

Belege: `quantity-name-targeted.xml`, `quantity-reference-all-retest1.xml`, `quantity-manual-protection-final-targeted.xml`, `native-quantity-names-manual-final-20261116/verification.json`, `quantity-names-workload.json` und `quantity-names.diff`. Ursprüngliche Fehler und die Quellstände der vorangegangenen Prüfungen bleiben erhalten.

## Vollständiger Lieferweg

Aktiv: `release-and-deploy.py`, Sitzung 48576, Receipt `delivery-11e81e460390/b87109d1f3ca/receipt.json`.

- Quelle: `8a52d50741ea4f285fe24766de167f33691adf01cb815eb2b1139f2e7946d020`
- Prüfgrundlagen: `e016d068de6fdcfb3b4673983925e79cc756125364f1c7f4f1d01d952fd5f55f`
- Stand: Speicherprüfungen, Typprüfung und 725 Frontendtests bestanden; vollständiger Backend-Lauf aktiv. Noch kein neues Kandidatenimage und kein neuer Release-PASS.

Quellen und Tests bleiben während des Gates unverändert. Erst vollständiger PASS, automatische Auslieferung des exakt geprüften Images und bestätigte Produktividentität/Bereitschaft erfüllen die Lieferung.

Für den nächsten Kandidaten wurde genau ein unbenutztes FAIL-Image vollständig archiviert und verifiziert: OCI-Index, Konfiguration, 17 Layer und 23 referenzierte Objekte. Unter dem kanonischen OS-Lock wurden alle 25 laufenden/gestoppten Container, Tag, FAIL-Quittungen und Archivhash erneut geprüft. Anschließend wurde ausschließlich `networkis:candidate-5eddb85e24ab` mit `docker image rm --no-prune` entfernt. Image-Limit danach 99/100; Produktivimage unverändert. Kein Force, Prune oder erfundener Gleichwertigkeitsnachweis. Archiv und Originalfehler bleiben erhalten.

## Offener tatsächlicher Auftrag

Nach der exakten Auslieferung wird der ursprüngliche Tab über die normale Referenzaktion fortgesetzt. Zu prüfen bleiben alle 251 Teilnehmer (1 Gateway, 50 ECUs, 100 Sensoren, 100 Aktoren), 19 Funktionsbereiche, 5–20 relevante Ein-/Ausgangssignale je ECU, acht Gateway-Aufgaben, 25 LIN-, zehn CAN-FD- und fünf Ethernet-Netze sowie ursprüngliche Kodierungen und funktionale Grenzfälle.

Erst neun tatsächlich gespeicherte Workflow-Stufen, ALL-Simulation mit PASS, null fehlgeschlagenen Routen und vollständigem Scope, korrelierte Traces/Ergebnisse und Reload bilden den Abschluss von „neu 9“. Echte Hardware-, PHY-, Orts- und Sicherheitsbelege bleiben ausdrücklich offen.

## Passiv bestätigter Abschluss am 17. November

Der bereits zuvor gestartete kanonische Lieferprozess endete mit Exit0 und DEPLOYED. Alle Gateprüfungen sind PASS;124/124Browserfälle und beideHTTP-Durchläufe bestanden. Das exakt geprüfte Image `ec587fe115fa2b9d683586029c4cd3c9d8b1e575e13c2575c7618d24425e0b70` mit Source `8a52d50741ea4f285fe24766de167f33691adf01cb815eb2b1139f2e7946d020` ist laut Lieferprozess produktiv verifiziert; Datenbank und Speicher bereit. Alle vier isolierten Ressourcen sauber entfernt. Dieser Abschluss wurde nach der Benutzerunterbrechung nur gelesen, nicht durch neue Aktionen ausgelöst. Beleg: `quantity-names-productive-delivery-passive-observation-20261117.json`.

Der tatsächliche neu9-Wizard wurde nach der Unterbrechung nicht fortgesetzt; dessen vollständige Geräte-/Funktions-/Simulationsabnahme bleibt offen. Frühere Statusabschnitte dieses Berichts dokumentieren den Verlauf vor dem Abschluss.

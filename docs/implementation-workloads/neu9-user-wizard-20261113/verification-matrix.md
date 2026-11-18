# neu 9 – tatsächlicher Wizard-Durchlauf

Projekt: `20261113084252187-cbbfed0a`. Dieser Nachweis betrifft den tatsächlichen Benutzerentwurf aus `neu 9.txt`, nicht die größere Release-Testfixture.

| Anforderung | Maßstab | Aktueller Nachweis |
|---|---|---|
| Originalquelle | SHA256 `32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60` | Original angehängt; native Dokumentprüfung durchlaufen |
| Dokumentbefunde | Vollständige Quellenzitate erhalten | Aktueller Nov16-Durchlauf: 15 vollständige Abschnitte; 4 Gerätebefunde, 9 Funktionsbefunde, 65 Anforderungsblöcke (78 Fakten) über UI übernommen |
| Hardware | 1 Gateway, 50 Funktions-ECUs, 100 Sensoren, 100 Aktoren | Strukturierte UI-Vorgaben bestätigt; kein kanonisches Modell übernommen. Erster nativer Referenzlauf fehlgeschlagen und erhalten |
| Netze | 25 LIN, 10 CAN-FD, 5 Automotive Ethernet | Nutzerentscheidung 25 LIN sowohl in ergänzender Anforderung als auch strukturiert bestätigt; Originalkonflikt 20/25 dokumentiert. Tatsächlich angelegte Netze noch ausstehend |
| Architektur | Lokale Geräte an verantwortlicher Fachsteuerung, zentrale Gateway-Segmente | Variante 4 über UI gewählt |
| Fachliche Funktionen | Alle in Quelle Abschnitt 6 genannten Funktionsbereiche; BMS, Motion und Gateway-Aufgaben | Prüfung des vollständigen Referenzvorschlags ausstehend |
| Signale | 5–20 fachlich begründete Signale je Funktions-ECU | Ausstehend |
| Temperatur | −20 bis +120 °C, 0,1 °C Auflösung | Kanonischer Nachweis ausstehend |
| Drehzahl | 0 bis 5000 rpm, 50 rpm Auflösung; Warnung ab 4800 | Kanonischer Nachweis ausstehend |
| Strom | 0 bis 20 A, 0,1 A; Blockadeplausibilität bei Strom >5 A und RPM=0 | Kanonischer Nachweis ausstehend |
| Zuordnung | Producer, Consumer, ausführender Controller, native Ports und Transport | Ausstehend |
| Funktionsausführer | Controller/Gateway; bestätigte Zuordnungen erhalten | Gateway-Auswahl und Funktionsrealisierung produktiv in Nov14-PASS. Native Qwen9-Prüfung aller 9 Originalfunktionen separat bestanden. Aktuell acht Abschnitt11-Aufgaben über normale UI dem zentralen Gateway zugeordnet und übernommen; Motorstrom-Ausführer bleibt vor Referenzplanung offen. Kein kanonisches Modell. |
| Neun Workflow-Stufen | Echte aktuelle gespeicherte Artefakte einschließlich Simulation | Nicht abgeschlossen; noch kein START |
| Persistenz | Kanonische Daten und Ergebnisse nach Reload erhalten | Ausstehend; erst nach gesicherter Übernahme neu laden |
| Physik/Sicherheit | Referenzannahmen getrennt von realen Belegen | Keine realen Geräte-, PHY-, Einbauort- oder Sicherheitsnachweise behauptet |

Alle Änderungen am Entwurf erfolgen über die normale Benutzeroberfläche. Interne Teilantworten oder isolierte native Regressionen sind weder ein freigegebenes Modell noch ein E2E-PASS. Die vollständige quellengebundene Soll-Prüfliste steht in `source-acceptance-manifest.json` und behauptet keine bereits erfüllte Abnahme.

## Ergänzung 16.11.2026 – Referenzoptionen kompakt

| Anforderung | Maßstab | Aktueller Nachweis |
|---|---|---|
| Herkunft der Referenzmaske | Bestehende Implementierung statt erfundener Neuerung benennen | `git blame`: Commit `93bf4e2b1`, 22.10.2026. Im Geräteumfang durch vollständige UI-Wiederherstellung wiederverwendet. Zusatztext vom Agenten aus Originalquelle plus bestätigten25LIN eingetragen; Nutzer informiert |
| Kompakte Darstellung | Direkte Aktion/Status, Zusatztext und Dateioptionen aufklappbar | PRODUKTIV geprüft: Checkbox/Erstellen/Fehler außen, Zusatzangaben geschlossen/aufklappbar. Produktiv-Build5276665c2046, Screenshot compact-reference-production-20261116.png; 124/124 Browserfälle der kompletten PASS-Runde |
| Lokale Frontend-Prüfung | Typen, vollständige vorhandene Tests, Produktionsbuild | PASS: TypeScript,725Tests, Produktionsbuild; `compact-local-checks.json` und Originalprotokolle |
| Nativer Zwecktext-Fehler | Keine Endlosschleife/abgeschnittene Teilübernahme | PRODUKTIV:677 Referenzregressionen/native8-Sensorprobe PASS; vollständiger Gate20a99441d28f PASS. Tatsächlicher Retry validierte alle100Sensoren/100Aktoren ohne ursprünglichen Ausgabegrenzenfehler. Wegen neuem ECU-Namensbefund regulär abgebrochen; keine Übernahme |
| Aktuelle Release-Runde | Vollständiger PASS und exakte automatische Auslieferung | PASS/DEPLOYED: `delivery-80e7f32bbac3/20a99441d28f`, Hauptsession56165 Exit0;22958Backend+56Subtests,725Frontend,124Browser,beideHTTP; exaktesImage1c81076138/Source5276665c2046,DB/Speicherbereit. Vorherige FAIL-Originale bleiben erhalten |
| Tatsächliches neu9 | Alle251Teilnehmer, Funktionen und aktuelleALLSimulation | Weiterhin offen. Aktueller Tab4 bleibt vor START; keine kanonischen Modellobjekte/Simulationsergebnisse |

### Originalquelle Abschnitt19–29 – Simulationsnachweise

Golden-Trace-Baseline: Wertebereiche, Einheiten, Quantisierung, Zyklen, funktionale Abhängigkeiten und Routing erhalten; keine künstlich injizierten Fehler. Erwartete Ansichten umfassen Netzwerk/ECU/Datenfluss, Signal-Lanes, Buslast/Zeitreihe, Events, Results, Trace-Verknüpfung und Intelligence. Tatsächliche projektbezogene Nachweise sind weiterhin offen. Bestätigte negative Fehlerszenarien werden von der fehlerfreien Baseline getrennt; keine pauschale Behauptung, alle Katalogfehler durchlaufen zu haben.

## Folgeprüfung – echte fachliche ECU-Namen

Im tatsächlichen nativen Originaldurchlauf validierten100Sensoren,100Aktoren,Hardwareprüfungen und neun Funktionsentscheidungen (34Antworten). Die Anschlussvorschau zeigte jedoch nummerierte Mengenüberschriften als ECU-Namen. Regulär über Abbrechen beendet, kein Referenzvorschlag übernommen und kein START. Originalbefund `native-generic-controller-names-original-20261116.txt`; Offline-Reproduktion derselben Compilerursache `quantity-name-compilation-before-20261116.json`.

PROJECT_PRODUCT: Eindeutig nur aus einer Mengenangabe abgeleitete Namen wurden als unveränderliche Originalidentitäten behandelt. Lokale Reparatur im bestehenden Inventar-/Codec-/Validierungspfad lässt fachliche Namensvorschläge für diese endlichen Mengenplätze zu; Literalnamen, bestätigte Namen, Mengen/Rollen/Quellen/Scope bleiben gebunden. Native8ECU-Probe am vollständigen historischen77Fakten-Kontext PASS (Motor/Getriebe/BMS/Bremse/Lenkung/Fahrwerk/Klima/Body); kein tatsächliches78Fakten-/251Teilnehmer-/E2E-Nachweis. Gezielter SQL-isolierter Satz27077 läuft, ein FAIL bislang beobachtet; Originaldiagnose erst nach vollständigem Ende. Noch keine Auslieferung dieser Folgekorrektur.

Für nächsten geprüften Kandidaten genau einen unbenutzten FAIL-Kandidaten6f6e819a vollständig archiviert (17Layer/23OCIObjekte/Config/Index/Archivhash verifiziert). Unter kanonischem OS-Lock frische alle25Container-/Tag-/Receipt-/Archivprüfungen, dann ausschließlich `docker image rm --no-prune networkis:candidate-5eddb85e24ab`; Budget99/100, produktives1c810Image unverändert. Keine erdachte delivered-equivalence; bestehende scoped AGENTS-Freigabe. Archiv und Original-FAIL-Belege erhalten.

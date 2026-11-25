# Wizard Schritt 5 — Codeänderungen vom 25.11.2026

Status: **CODED_UNTESTED — NICHT AUSGELIEFERT**.

Der Nutzer hat den geplanten Start vom26.11.09:00 auf sofortige Fortsetzung vorgezogen. Unverändert gilt sein Umfang: coden und dokumentieren, **keine Tests ausführen**. Die einmalige Startautomation `nis-wizard-am-donnerstag-coden` wurde gelöscht. Ausgangs-HEAD: `788814946b333e76d5b0f4cc7e94d7ce6d7a5f5f`. Ausgangsbefunde: `../wizard-step5-analysis-20261123/REPORT.md` und `WORKPLAN.md`.

## Implementiert

| Befund | Codeänderung | Nachweisstand |
|---|---|---|
| W5-01: pauschale Leeranzeigen | Schritt5 zeigt Mengen und aufklappbare Listen aus dem aktuellen Entwurf: Funktionen mit Ein-/Ausgängen, Nachrichten mit Teilnehmern und Signalen, Signale mit Kodierung. Quellenangaben, vorgeschlagene Auslegung und übernommener Geräteplan werden unterschieden. Ausführungsfortschritt bleibt vor START bei0. | Quell-/Diffreview; Laufzeit nicht geprüft |
| W5-02: Templatefilter im Funktionsbaum | `engineering-draft.ts` projiziert normale Ketten, quellengebundene Aufgaben und akzeptierte Referenzfunktionen. Der Gerätebaum verwendet dieselbe Projektion statt ausschließlich `functional_output_template`. Referenz-Metadaten behalten die konkrete Quellenfunktions-ID. | Quell-/Diffreview; Laufzeit nicht geprüft |
| W5-03: erster Treffer / Abschnittsverlust | Explizite deutsche/englische Funktions-, Nachrichten- und Signallabels werden einschließlich Listen erhalten. Eine einzelne explizite Benennung ersetzt den generischen Namen. Nachrichten-/Signalabschnitte beenden Aufgabenlisten. Mehrdeutige Listen binden Folgewerte nicht einfach an den letzten Namen. | Quellreview; keine native Modellgegenprobe |
| W5-04: verschiedene Ergänzungspfade | Die Vorbereitung in `functional-device-design.ts` wird von Wizard und normalem Backendadapter geteilt. Der Wizard kennzeichnet vorbereitete Eingaben beim Gerätebaum; der Baum fügt keine nur dort sichtbaren Funktionen hinzu. Quellengebundene Angaben und akzeptierte Referenzpläne lösen keine zusätzlichen Vorlagen-/Statusdaten aus. | Quellreview; bestehende Golden-/Browserfälle noch ungeprüft |
| W5-05: Tests schützen Leeranzeigen | Der vorhandene Browserhelfer erwartet die fachliche Entwurfsregion und keine pauschalen sechs Leeranzeigen mehr. Sieben neue reine Regressionstestdefinitionen prüfen Mengen/Bindungen, explizite Mehrfachangaben, Mehrdeutigkeit, Scope-/Porttrennung, passive Geräte, lokale Referenzdaten und Abschnittsgrenzen. | Definitionen geschrieben, **nicht ausgeführt** |

Zusätzlich korrigiert: Eine aktuelle gespeicherte Nullmenge für Funktionen, Interfaces, Nachrichten oder Signale wird nach START nicht mehr durch eine ältere Proposalmenge überschrieben (`??` statt `||`).

## Bewusst offene Quellenangaben

Ein Quelllabel wie `Signal: Speed` ist noch keine geprüfte Kodierung oder bestätigte Sender-/Empfängerbindung. Die Leseprojektion zeigt solche Angaben vollständig als **erkannt / Auslegung offen**. Sie erfindet weder Empfänger noch Bitbreiten oder Transportnachweise dafür.

Explizite Nachrichten-/Signaldeklarationen und mehrere Quellenfunktionen werden über `unresolvedCommunication` an die bestehenden Startsperren gebunden. Auch der normale serverseitige Modellgenerator lehnt ihre ungeprüfte Ersetzung durch ein generisches Geräte-Statuspayload ab. Die vorhandene vollständige Geräteplanung und deren ausdrückliche Übernahme lösen diese offenen Bindungen auf; eine akzeptierte Referenzprojektion liefert die tatsächlichen Kommunikationsketten und enthält diese zusätzlichen offenen Parserbefunde nicht mehr. Es wird kein zweiter Planer und keine alternative Persistenz eingeführt.

Diese konservative Grenze bedeutet: Ein kurzer strukturierter Text mit expliziten Kommunikationsangaben kann jetzt zunächst Quellen-/Geräteplanung benötigen, anstatt sofort einen unvollständigen heuristischen Entwurf zu erzeugen. Vollständige strukturierte Angaben, bestehende bestätigte Großfälle und deren genaue unveränderte Kodierung müssen vor jeder späteren Lieferung gezielt nachgeprüft werden. Die neuen Sperren dürfen dort keine unnötigen Dauerblocker erzeugen. Dies ist noch kein getesteter Nachweis für diese Fälle.

Freie Prosa ohne eindeutige Labels wird nicht durch neue NLP-Heuristiken vollständig verstanden. Dafür bleibt der vorhandene typisierte Dokument-/Geräteplanungsweg zuständig. Die frühere funktionierende Produktversion und der konkrete aktuelle gespeicherte Fehlerfall sind weiterhin nicht gebunden; aus der Codeänderung folgt keine Behauptung einer erfolgreichen nativen neu9-Abnahme.

## Technische Grundlagen / Grenzen

- **Identität und Scope:** Projekt-/Quellen-/Entwurfsrevisionen und Reviewbindungen bleiben bei den vorhandenen Services. Die neuen JSON-Tupel sind ausschließlich lokale Anzeige-Keys, keine neuen Fachidentitäten. Gleichnamige Daten verschiedener Hardware/Ports bleiben getrennt. Quellenfunktionen verwenden `documentFactIdentity`; Referenzfunktionen behalten Fact-/Device-IDs.
- **Rechte, Commands, Konflikte, Audit:** Keine neue API, keine Schreiboperation und keine Freigabeänderung. Die zusätzliche serverseitige Ablehnung liegt vor der Modellerzeugung im bestehenden Commandweg. Die UI erteilt keine eigene Fachfreigabe.
- **Persistenz und Invalidierung:** Die Ansicht wird aus dem aktuellen vorhandenen Entwurf und den aktuell gebundenen Quellenbefunden regeneriert; keine neue Datenbank/Migration, kein eigener Browsercache. Bestehende Quellenwechsel-, Revisions-, Reload- und Persistenzpfade bleiben führend; deren Laufzeit ist hier nicht geprüft.
- **Unknown und Provenienz:** Quellbeleg, vorgeschlagene Auslegung, übernommener Plan und fehlende Bindung bleiben unterscheidbar. Lokale Funktionsdaten erscheinen getrennt von transportierten Signalen und erzeugen keine fiktive Busnachricht. Passive Teilnehmer bekommen durch die Leseprojektion keine künstliche Funktion.
- **Leistung:** Die gemeinsame Projektion wird je Gerätebaum einmal erstellt. Schritt5 verwendet Maps für ID-Verknüpfungen statt wiederholter Listensuche. Keine neue LLM-Abfrage, Embeddingrolle oder Indexgeneration ist für diese deterministische Projektion erforderlich. Keine Performance-Messung durchgeführt.
- **Betrieb und Wiederherstellung:** Vorherdateien und Diff im Workload. Fremde Änderungen an Starter, Updatesystem und Startkonfiguration bleiben unberührt. Keine Container-/Daten-/Imagebereinigung.
- **Versionierung:** Kein ausgelieferter Stand; deshalb wurden die fremden uncommitteten `VERSION`/`CHANGELOG.md` nicht verändert. Vor späterer geprüfter Lieferung gilt die neue Projektregel für PATCH-Version und Changelog.

## Tatsächlich durchgeführte Prüfung

Lesende Quell-/Diffprüfung und `git diff --check` für die geänderten versionierten Dateien. Keine Tests, keine Typprüfung, kein Compiler-/Buildlauf, keine Inferenz, SQL-, Browser- oder Simulationsprüfung. Kein Commit, Push, CI-Start, Neustart oder Deployment. `PASSED` wird für diese ausstehenden Prüfungen nicht vergeben.

Dateibezogene Vorher-/Nachher-Hashes und Belege: `workload.json`, `before/`, `after/`, `changes.patch`, `new-files.patch`. Der ursprüngliche Guard gab vor dem ersten Apply die aufgeführten Reparaturdateien frei. Die neue Regressionstestdatei wurde anschließend im ausdrücklich autorisierten Codingumfang ergänzt; sie war nicht Teil der ursprünglichen Guard-Dateiliste.

## Noch erforderlich vor Freigabe

1. Typ-/Syntaxprüfung und die sieben neuen Fälle tatsächlich ausführen; vorhandene Frontend-/Backend-/Browserregressionen folgen. Quellenbezogene START-Sperre und den Weg zum angenommenen Plan besonders prüfen.
2. Bestätigte kleine und große Originalfälle gegen die unveränderten fachlichen Assertions und Encoding-Manifeste prüfen. Modellwechsel, Rechte-/Projektisolation, Quelländerung und Reload nicht aus der statischen Projektion als bestanden ableiten.
3. Echte kleine-LLM-/neu9-Gesamtprüfung bis erfolgreicher ALL-Simulation, sofern deren Ausführung wieder autorisiert ist; keine erfundenen Hardware-/Safety-/Timingnachweise.
4. Erst danach Version/Changelog, vollständiges Releasegate und reguläre Lieferung des exakten PASS-Images, falls beauftragt. Der laufende Produktstand enthält diese Änderungen noch nicht.

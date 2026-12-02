# Wizard: tiefe Ablauf- und Ursachenanalyse vom 26.11.2026

Status: **ANALYZED_NOT_REPAIRED**. Lesende Quell-, Laufzeit-, Zustands- und vorhandene Testnachweisanalyse. Keine neuen Tests, Modellaufrufe, Builds, Reparaturen oder Deployments. Die mitgesicherten GETs sind Zeitpunktbelege, keine neue Simulation oder Modellabnahme.

## Ergebnis

Der zuletzt angelegte Auftrag erreicht derzeit keinen serverseitig gespeicherten START. Deshalb existieren dort weder Funktionen, Nachrichten und Signale noch Routing oder Simulationssnapshots. Die erste nachgewiesene Unterbrechung liegt vor der angenommenen Ausführung. Ein Defekt des Simulationsrechners ist damit für diesen Fall nicht belegt.

Die Korrekturrunden sind nachvollziehbar: Der Wizard interpretiert wechselnden Eingabetext als wechselnde Teilnehmer und verlangt anschließend mehrere voneinander abhängige Vorbedingungen. Die Statusansicht unterscheidet die vorbereitende fünfte Seite und die tatsächlich angenommene Ausführung nicht zuverlässig genug. Zusätzlich läuft produktiv ein älterer Wizard als im aktuellen Checkout. Die jüngsten gemeinsamen Änderungen sind nicht durch einen vollständigen PASS und deren produktive Übernahme belegt.

## Untersuchte Identitäten und Grenzen

- Benutzerzuordnung: „Das letzte angelegte Projekt“.
- Projekt: `20261126154610191-e245725b`, kanonisch `network-project-20261126154610191-e245725b`.
- Checkout: `b72af814e1a7ead899f1fece63a9fd0be6eb9c79`. Zu Beginn keine Arbeitsbaumänderungen.
- Laufendes Produkt `NetworkIS`: `sha256:5632fc5d2807ce11641595e298c26361039eed499a23d63a20b1053aa11ce085`, Releasequelle `0f3ce8d1ce51af750ba7787a13a35c8b5e1a36fd6f74245f79c4de83069ba8a4`, Gatekennung `d2e7bba305b7`.
- Das ältere Browserprojekt mit neu9 wurde ausdrücklich nicht mit diesem kleinen Fehlerfall gleichgesetzt.
- Gelesen wurden die normalen Projekt-GETs und bestehende projektgebundene Diagnosen. Kein Öffnen des Wizards mit automatisch startenden Effekten und kein Zugriff auf private Provider anderer Projekte.
- Ein direkter lesender Abruf der beteiligten Chatverläufe scheiterte am App-Werkzeug. Der Releasebefund beruht auf vorhandenen Receipts, Logs und tatsächlichen Produktdateien.

## Konkreter letzter Projektzustand

Die gesicherten Antworten liegen neben diesem Bericht:

- `conversation.json`: kein aktueller Auftrag, keine Wizardanforderung, keine Frage, kein aktiver Vorschlag; Fragen und Entscheidungen leer.
- `project-draft.json`: kein gespeicherter Draft.
- `workflow-summary.json`: null Hardwareknoten, Funktionen, Schnittstellen, Nachrichten und Signale; keine Snapshots. Modell, Routing und Simulation leer. Capacity/Timing und Validation stehen auf ERROR. Daraus wird keine unprotokollierte Fehlerursache abgeleitet.
- Die Routingabdeckung von 100 % hat gleichzeitig null erforderliche Nachrichten und Signale. Das ist eine leere Bezugsmenge und kein erfolgreicher Generierungsnachweis.

Diese Daten beweisen keine angenommene START-Operation. Sie beweisen nicht, dass der Nutzer die Schaltfläche niemals angeklickt hat. Ein lokaler, abgewiesener oder noch vor dem Senden gestoppter Versuch lässt sich damit nicht ausschließen.

### Korrekturrunden aus vorhandenen Diagnosen

Alle folgenden Zeiten UTC, 26.11.2026; Ereignisse `cluster-preview-built`, Laufkennung `none`:

| Zeit | Tatsächlich protokollierte Vorschau |
| --- | --- |
| 15:46:19 | Controller vorhanden, keine Sensoren/Aktoren, Kommunikationssystem nicht aktiv |
| 15:46:58 | Controller fehlt; Teilnehmer `V` unzugeordnet |
| 15:47:00 | Controller fehlt; `Ventil` und `Ventilaktor1` unzugeordnet |
| 15:47:12 | I2C ausgewählt; Controller weiterhin nicht erkannt |
| 15:47:26 | `Sensor1` zusätzlich als separater unzugeordneter Teilnehmer |
| 15:47:30 | `Sensor2` zusätzlich als separater unzugeordneter Teilnehmer |
| 15:49:39 | Controller mit Sensor1/Sensor2 und Ventil/Ventilaktor1; I2C; keine Clusterwarnung |

Eine warnungsfreie Clusterzuordnung bestätigt nur diese eine Vorbedingung. Der danach verbleibende konkrete START-Blocker wurde nicht protokolliert. Der ursprüngliche, nicht abgesendete Auftragstext ist in den gelesenen serverseitigen Zuständen nicht enthalten. Deshalb werden weder eine konkrete fehlende Kodierung noch eine doppelte Ventilidentität als endgültige Ursache behauptet.

## Befunde nach Fehlerstufe

### 1. Produkt und aktuelle Korrekturen stimmen nicht überein — belegt, hohe Priorität

Die tatsächlichen Dateien im laufenden Container wurden gelesen und gehasht; es gibt keine Quell-/Frontend-Bindmounts, die diese Aussage umgehen:

| Produktdatei | SHA-256 / Befund |
| --- | --- |
| agent-chat-core.tsx | `a7f98b83b5c50609a4c34a9c8ddc9cd5efec9249a6db5ff9eb8b3007f88f4c45` |
| engineering-specification.ts | `2860e7147c30fad17e9346adc17d1286719d16dccfc48f27ff8da6bf110eaa91` |
| engineering-draft.ts | fehlt im Produkt |

Die Produkt-UI enthält weiterhin die Platzhalter „Wird erst nach dem Start ermittelt“ (Produktdatei Zeile 4007). Die neue gemeinsame Draftprojektion des Checkouts ist damit nicht ausgeliefert. Eine Versionsnummer oder ein vorhandenes PREPARED-Image ersetzt diesen Nachweis nicht.

### 2. Eingabe, Identität und Entscheidungen sind zu stark gekoppelt — Laufzeitmuster belegt, Mechanismus im Quellcode

`agent-chat-core.tsx:1240` bindet die Referenzsignatur an Quelltext, Hinweise, Referenzdaten, Geräteänderungen, Busänderungen und Industrie-/Architekturauswahl. Änderungen entwerten somit größere Planungszusammenhänge. Die Cluster-Edit-Anwendbarkeit hängt ebenfalls an dem aus Text und erkannten Teilnehmern gebildeten Scope.

Die Laufzeit zeigt eine kurzzeitige Identität `V` sowie einen verschwindenden Controller während der Bearbeitung. Das passt zur erneuten lexikalischen Interpretation unfertiger Eingaben. Es ist kein Beleg für eine Modellhalluzination: Die Vorschau wird bereits deterministisch aus Eingabe und Entscheidungen aufgebaut.

Es existieren Schutzmaßnahmen: `documentReviewSource` entfernt bekannte Metadatenzeilen; nicht jede Auswahl löst deshalb zwangsläufig eine neue Originalquellenanalyse aus. Der Befund lautet gezielte Überkopplung, nicht „jede Änderung verwirft alles“.

### 3. Viele Vorbedingungen, kein ausreichend nachvollziehbarer Abschluss — Quellbefund

`agent-chat-core.tsx:3203` sammelt unter anderem Quellenreview, Funktionshost, Identitäten, Mengen, Teilnehmerzuordnung, Anschlüsse jedes Geräts, Sensorgrößen, Aktorbefehle/Kodierungen, Clusterbusse und Kommunikationssystemanzahl. Ein korrekter Controlleranschluss erfüllt die Sensoranschlüsse nicht. Fachlich notwendige Angaben dürfen erhalten bleiben; problematisch sind verteilte Bedienung und Wiederholungen bereits entschiedener Punkte.

Die automatische Referenzplanung ist an den aktiven Geräteschritt gebunden (`:2297`). Ein Wechsel zur fünften Seite kann deshalb den Eintritt in die Planung verhindern, obwohl dort deren Ergebnis verlangt wird. Für den letzten konkreten Projektfall fehlt der Nachweis, dass genau diese Bedingung griff.

Schon mehrzeiliger Eingabetext kann die automatische Dokumentanalyse auslösen (`:2286`). Das widerspricht dem vorgesehenen einfachen deterministischen Kurzauftragsweg und ist ein unnötiger Aufwand für strukturierte kleine Aufträge. Ohne den unveränderten lokalen Eingabetext wird dieser Mechanismus nicht als tatsächlich gestarteter Modellaufruf des letzten Projekts ausgegeben.

### 4. Startdarstellung läuft der Annahme voraus — belegt im aktuellen und produktiven Code

`submitQuestionnaire` kehrt bei Busy/Startblockern ohne eigene neue Fehlermeldung zurück (`:2660`). Später setzt die Funktion lokalen Auftrag und Statusphase (`:2770`), bevor der START gesendet und angenommen wurde (`:2824`, Position kann mit späteren Änderungen wandern). Dazwischen werden Zuordnungslernen und Diagnosen abgewartet. Langsame Begleitoperationen können daher bereits vor dem eigentlichen Start aufhalten.

Auch im Produkt stehen `setSubmittedContext` (Zeile 2625) und START (2674) in dieser Reihenfolge. Zusätzlich liefert `sendWizardOperation` bei bereits laufendem Kommando `false` (`Checkout :2600`); der START-Aufrufer prüft dieses Ergebnis nicht. Das sind konkrete Wege zu einer Statusansicht ohne gesicherte neue Annahme. Welcher Weg im letzten Projekt auftrat, ist noch offen.

Der bestehende Backendvertrag ist richtig: START, Projekt, Lauf und Revision werden gemeinsam angenommen; Retry ist idempotent. Diese Wege sind zu nutzen, kein zweiter Ausführungszustand einzuführen.

### 5. Eine neue Kommunikationssperre ist zu pauschal — Kandidatenrisiko, nicht Ursache der aktuellen Produktstörung

`engineering-specification.ts:2476` erklärt jede explizite Nachrichten-/Signaldeklaration beziehungsweise mehr als eine Quellenfunktion pauschal als offen. Die Bedingung prüft dort nicht, ob Kodierung und Sender-/Empfängerbindung schon vollständig vorliegen. `wizard_generation.py:1246` weist diesen Zustand zurück.

Damit kann selbst vollständig spezifizierter Inhalt zusätzliche Planung verlangen. Die Bedingung fehlt in der gelesenen Produktionsdatei und darf deshalb nicht rückwirkend als Ursache dieses Produktfalls dargestellt werden. Die Freigabeprüfung muss echte Lücken prüfen und vollständige Angaben anerkennen.

### 6. Rückfrage zur falschen Fehlerklasse — zusätzlicher Quellbefund

`:2383` meldet nach einem fehlgeschlagenen Speichern des Zuordnungslernens „Bitte erneut zuordnen“, obwohl dieselbe Meldung bestätigt, dass die Zuordnung im Entwurf erhalten ist. Das fordert eine erneute Fachentscheidung für einen betrieblichen Fehler. Im aktuellen Projektlog ist dieses Ereignis nicht beobachtet.

### 7. Generierung ist vorhanden, der einfache Benutzerweg ist nicht ausreichend abgesichert

Die kanonischen Generatoren und Routingservices existieren in `backend/nis/agent/tools/wizard_generation.py`; Routing wird über den vorhandenen Routenservice aufgebaut. Fortsetzung, Vorschlagsreview und Wiederanlauf existieren ebenfalls. Es wäre falsch, eine grundsätzlich fehlende Generierungsimplementierung zu behaupten.

Die engste belegte Unterbrechung dieses Falls liegt vor START. Die vorhandenen Generatorerfolge belegen jedoch nicht, dass der Nutzer mit dem kleinen Auftrag ohne technische Vorarbeit durch diesen Übergang kommt.

## Was die vorhandenen Tests tatsächlich nachweisen

Jüngster gelesener vollständiger Gatebeleg `5a1b7086932b`: **FAIL** im Browsergate; Quelle `e98a3ba1630fa522b30c1b6a33ca4315345b190f1b9cb489cd329b0846bd328f`, Commit `ab7ecf1a9380fa5ad809d64b508bbff926340168`. Backend: 23.026 PASS, 2 SKIP und 56 bestandene Subtests. Browser: 129 PASS, 1 FAIL. Diese Zahlen stammen aus bestehenden Logs, nicht aus einem neuen Lauf dieses Auftrags.

Fehler: `industry-inventory S09-A`, erwartete Vorstart-Statusübersicht nicht sichtbar. Das Fehlerartefakt zeigt weiterhin den Geräteschritt. Es beweist einen Navigations-/Erreichbarkeitsfehler, nicht das Fehlen aller Generatoren. Neuere Navigationskorrekturen im HEAD können relevant sein, sind durch diesen älteren FAIL nicht als geprüft anzusehen.

Der bestandene kleine Neunstufentest (`frontend/e2e/wizard.spec.ts:604`) verwendet einen Sensor, einen Aktor, zwei ECUs und ein Gateway, konkrete Namen und eine vorher als JSON eingegebene Aktor-Kodierung. Er ist kein Nachweis des gemeldeten 2/1/2-I2C-Wegs. Der Raspberry-Pi-Test (`:729`) ist ähnlicher, erwartet aber ausdrücklich BLOCKED wegen inkonsistenter Parameter; er bestätigt keinen erfolgreichen Simulationsabschluss. Inventartests sind ausdrücklich keine Neunstufenabnahme.

Das passende Image im Stack `aa0089451346` ist PREPARED. Der neuere Checkout ist ebenfalls nicht durch den älteren vollständigen Lauf abgenommen. Es gibt somit keinen belastbaren Nachweis, dass die gemeinsamen aktuellen Wizard-/Adapteränderungen vollständig bestanden haben und produktiv übernommen wurden.

## Priorisierter Reparaturplan — nicht ausgeführt

1. **Vorbereitung und Ausführung sauber trennen.** Fünfte Seite zeigt „Prüfen/Startbereit/Angaben fehlen“. Nach Startklick zunächst „Wird übermittelt“; aktive Ausführung erst nach quittiertem START. Ablehnung, Busy und fehlende Annahme mit konkreter Aktion darstellen. Begleitlernen darf die fachliche Startübermittlung nicht unkontrolliert blockieren.
2. **Stabile Teilnehmer und gezielte Änderung.** Vollständige Eingabe übernehmen statt unfertige Wortpräfixe als Geräte zu verwenden; vorhandene kanonische Identität und Quellenrevision binden. Entscheidungen an konkrete Felder und Teilnehmer knüpfen. Änderungen invalidieren nur abhängige Ableitungen; Quellenänderungen bleiben erkennbar und korrekt reviewpflichtig.
3. **Eine verständliche Lückenübersicht.** Sensorgrößen, Aktorbefehle, Ports und Controllerzuordnung zusammen anzeigen und gezielt korrigierbar machen. Bereits bestätigte Angaben erhalten. Echte offene Fachentscheidungen zusammen abfragen. Keine neue Fachentscheidung bei fehlgeschlagenem optionalem Lernen verlangen.
4. **Kleine Aufträge direkt bearbeiten.** Deterministische Erkennung vollständiger einfacher Aufträge; Dokument-/Referenzplanung nur bei tatsächlicher Notwendigkeit. Planungserreichbarkeit unabhängig von einem versteckten Aufenthaltsfenster im Geräteschritt gewährleisten. Vollständige Kommunikationsangaben akzeptieren; nur fehlende Inhalte nachfordern.
5. **Simulationsvorschläge einmal prüfen.** Falls Angaben fehlen, klar gekennzeichnete, quellengebundene Vorschläge anbieten. Keine erfundene reale Hardware-/Safety-/Timingabnahme. Review und Apply über vorhandene Services; danach Funktionen, Nachrichten, Signale, Mappings und Routing kanonisch speichern und den gewählten Umfang fortsetzen.
6. **Exakten Bedienweg absichern und ausliefern.** Den unveränderten kleinen Nutzerauftrag erfassen und 2 Sensoren/1 Controller/2 Aktoren ohne versteckte JSON-Vorbelegung über echte UI, Reload, Review/Apply, Routing und erfolgreiche Simulation prüfen. Fehler- und Retrypfade ergänzen; bestehende vollständige Regression am finalen Source/Image ausführen. Erst PASS-Receipt, dann kanonische Auslieferung und laufende Image-/Funktionsprüfung. Kein erneuter Kandidatenbau nur für geänderte Tests.

## Anforderungen und technische Bindung für Folgearbeiten

| Bereich | Vorhandene Grundlage / geforderter Nachweis |
| --- | --- |
| Projekt/Identität/Rechte | Projektgebundene Conversation und Services wiederverwenden; fremde Projektzustände nicht mischen; Serverrechte negativ prüfen |
| Quellen/Revision | Originaltext und Dateihashes erhalten; Änderungen und Ergänzungen feldbezogen binden; keine Mengen still reduzieren |
| Kommandos/Konflikte | START/CONTINUE/AMEND und bestehende Operations-IDs; Doppelklick, Retry, verlorene Antwort und veraltete Revision prüfen |
| Audit/Fehler | Konkrete Startblocker und Annahme mit Zeitpunkt/Revision protokollieren; fehlende Daten als unknown, nicht als Erfolg darstellen |
| Persistenz/Reload | Entwurf, Entscheidungen, Vorschläge und angenommener Lauf nach Reload konsistent; keine zweite Fachpersistenz schaffen |
| KI und Modellwechsel | Deterministische Funktionen benötigen keinen Vektorindex; tatsächlich wissensgestützte Planung nutzt zentrale Quellen-/Retrievaldienste. Modellvergleich separat nachweisen; kein Modellaufruf war Teil dieser Analyse |
| Funktionaler Abschluss | Echte gespeicherte Funktionen/Nachrichten/Signale und gültige Mappings/Routen; erfolgreiche Simulation mit tatsächlichem Job/Snapshot und Ergebnissen |
| Betrieb/Auslieferung | Fremde Quellenänderungen respektieren; isolierte SQL-Tests; finaler vollständiger Gate-PASS und exaktes laufendes Image belegen |

Offene Nachweise: unveränderter lokaler Auftragstext, genaue zuletzt blockierende Bedingung, reproduzierter 2/1/2-Weg, Modellvergleich, Reparatur-RED/GREEN, vollständiger aktueller Gate-PASS und produktive Übernahme. Keiner dieser Punkte wird mit diesem Analysebericht als erfüllt markiert.

## Belege

- Lokale Livebelege und deren Hashmanifest neben diesem Bericht.
- Gate-Receipt: `backend/test-output/release-gates/5a1b7086932b/receipt.json`.
- Ursprüngliche Logs/Fehlerartefakte: `F:/CodexOrdner/NIS-Archive/release-gates/5a1b7086932b/` (erhalten).
- Maßgebliche Verträge: `docs/WIZARD_EXECUTION_CONTRACT.md`, `docs/WIZARD_RELEASE_GATE.md` und die in AGENTS.md gebundenen Fachverträge. Ein bequemeres UI darf deren Fach-, Quellen- und Freigabegrenzen nicht umgehen.

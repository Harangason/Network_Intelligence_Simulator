# Wizard-Vergleich: 2. November 2026 gegen aktuellen Stand

Der Eindruck einer Verschlechterung ist für die Geräte- und Cluster-Vorschau nachvollziehbar und reproduziert. Der Hauptbruch entstand im Commit **13a61a0ae vom 7. November 2026, 23:40 Uhr**: Er schaltet für Dokumente wie „neu 9“ eine Quellenprüfung vor, liefert bis dahin keine Geräte und ersetzt die komplette Geräteoberfläche durch einen Hinweis. Die eigentliche Clusterbildung wurde dabei nicht entfernt. Die späteren Reparaturen stellen die Oberfläche wieder bereit, lassen konkrete Geräte aus pauschalen Mengen aber erst durch den umfangreichen lokalen Quellenplaner ausarbeiten. Dieser neue Hauptpfad hat für „neu 9“ noch keinen vollständigen Abschluss erreicht.

## Vergleichsstände und Nachweisgrenzen

| Stand | Bedeutung |
|---|---|
| `99f89a1eb177e6135c4a420a6f16c97bd751d40a` | Angefragter Commit, 02.11.2026, 20:11:48 MEZ |
| `70810f849466449941af54424223f828aa33003b` | Aktueller Git-HEAD vom 10.11.; enthält die Änderung vom 07.11. |
| Produktiv: `candidate-d2e7bba305b7` | Image `sha256:5632fc5d2807ce11641595e298c26361039eed499a23d63a20b1053aa11ce085`, enthält weitere noch nicht eingecheckte Reparaturen |
| Arbeitsstand vom 18.11. | Zusätzlich zwei lokale, noch nicht ausgelieferte Reparaturen: Sensor-Platzhalter und Größenlimit des Antwortstroms |

Ein Vergleich nur gegen HEAD würde wichtige aktuelle Reparaturen übersehen. Die Hashes von sechs relevanten Dateien wurden zusätzlich im laufenden Container lesend ermittelt. Parser, Clusterbildung, CSS und lokaler Reasoner stimmen mit dem Arbeitsstand überein. Die beiden ausstehenden Änderungen sind in [production-source-hashes.json](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/production-source-hashes.json) getrennt aufgeführt.

Es wurden Git-Diffs und Implementierungen gelesen und acht isolierte, rein lokale Parser-/Cluster-Gegenproben ausgeführt. Keine Browser- oder Datenbankmutation, kein Modellaufruf, keine alte App gestartet. Dies ist **kein** Nachweis eines vollständigen alten oder neuen Wizard-/Simulations-PASS. Es wurden ausschließlich Vergleichsberichte und Diagnoseartefakte ergänzt.

## Reproduktion mit derselben Quelle

Verwendet wurde die unveränderte `neu 9.txt`, SHA256 `32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60`, ergänzt um die bereits bestätigte Klärung 25 LIN / 10 CAN-FD / 5 Ethernet. Beide Stände erhielten Automotive sowie dieselben verbindlichen Stückzahlen: 50 Controller, 100 Sensoren, 100 Aktoren, 1 Gateway.

| Pfad | Geräte | Cluster | Zugeordnete Sensoren | Zugeordnete Aktoren | Nicht zugeordnete Sensoren/Aktoren |
|---|---:|---:|---:|---:|---:|
| 02.11., ursprüngliche direkte Vorschau | 251 | 12 | 96 | 86 | 18 |
| HEAD 10.11., Dokument-Vorschau vor Quellenübernahme | 0 | 0 | 0 | 0 | Keine Teilnehmer erzeugt |
| Aktueller Quellen-Vorschaupfad vor Quellenübernahme | 0 | 0 | 0 | 0 | Keine Teilnehmer erzeugt |
| Aktueller Parser im früheren Aufrufmodus, nur als Gegenprobe | 251 | 11 | 97 | 98 | 5 |

Der letzte Eintrag wurde nicht in den Wizard oder das Produktivprojekt übernommen. Er zeigt, dass die bestehende fachliche Ableitung weiterhin funktioniert, wenn sie mit dem früheren Aufrufmodus angesprochen wird.

Die zwölf früheren Cluster heißen: Antriebsstrang; Energieversorgung; Fahrwerk / Fahrdynamik; Passive Sicherheit; Fahrerassistenz; Klima / Thermik; Karosserie / Komfort; Infotainment; Diagnose; Regelung; Sensorik; Systemgruppe. Damit ist die Erinnerung an Fahrwerk, Motor und Body Control sachlich gestützt. Die genauen Bezeichnungen waren teilweise Sammelbegriffe, beispielsweise „Antriebsstrang“ und „Karosserie / Komfort“.

Die zusätzliche Gegenprobe mit vier kontrollierten Mengenbefunden aus dem Systemumfang zeigt einen zweiten wichtigen Effekt:

| Nach Übernahme der vier pauschalen Mengenbefunde | Geräte | Cluster | Zugeordnete Sensoren/Aktoren |
|---|---:|---:|---:|
| 02.11. | 251 | 250 × „Systemgruppe“ | 0 / 0 |
| HEAD 10.11. | 251 | 250 × „Systemgruppe“ | 0 / 0 |
| Aktuell, `sourceOnly` | 1 Gateway | 0 | Übrige 250 Geräte benötigen Quellenplanung |

Diese zweite Reihe ist eine kontrollierte Schnittstellenprobe mit den vier Mengenbefunden, keine erneute native Auswertung der vollständigen 78 Befunde. Sie reproduziert die strukturelle Sackgasse der Screenshots: „100 Sensoren“ wird im alten Übernahmepfad zu 100 nummerierten Namen, denen individuelle Funktion und Controller fehlen. Das Gateway bildet selbst keinen Sensor-/Aktorcluster.

Vollständige Einzelwerte und Gerätenamen: [probe-result.json](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/probe-result.json). Ausführbares Diagnoseskript: [probe.mjs](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/probe.mjs).

## Änderungen und Ursachen

### 1. Vorgeschaltete Dokumentprüfung und ausgeblendeter unterer Bereich

Am 02.11. ruft der Wizard `extractEngineeringSpecification` unmittelbar auf. Am 07.11. kommt `{ preview: true }` hinzu. Für ein als Beispiel erkanntes Dokument mit Überschriften und noch nicht übernommenen Befunden liefert der Parser `chains: []` plus `documentReviewRequired: true` zurück. Gleichzeitig umschließt ein ternärer JSX-Zweig die gesamte bisherige Geräteoberfläche: Bei diesem Zustand wird nur „Beispieldokument zuerst prüfen“ angezeigt.

Das erklärt sowohl die leeren Cluster als auch den verschwundenen unteren Teil. Die Zuordnung zum Commit ist durch `git blame HEAD` an Parser-Zeilen 2135–2149 und Wizard-Zeilen 3559–3566 belegt. Die spätere lokale Reparatur entfernt das Ersetzen der gesamten Geräteoberfläche; die quellengebundene Leerstelle bei konkreten Teilnehmern bleibt bis zur Planung bestehen.

Beleg: [HEAD-Parser](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/head/frontend/src/features/agent/lib/engineering-specification.ts), [HEAD-Wizard](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/head/frontend/src/features/agent/ui/agent-chat-core.tsx), [Baseline-zu-HEAD-Diff](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/baseline-to-head.patch).

### 2. Die frühere automatische Füllung war teilweise eine Vorlagenexpansion

Die Quelle beginnt mit „Musterprojekt – Fahrzeugnetzwerk“. `engineeringGenerationMode()` deutet dieses Wort schon am 02.11. als `EXAMPLE_PROJECT`. Damit darf `expandArchitectureChains()` bis zu den Sollzahlen aus `architectureTemplates()`, `supplementalEndpointTemplate()` und `supplementalInfrastructureTemplate()` auffüllen. Das erzeugt die hilfreichen Namen und Vorschlagszuordnungen direkt, ist aber keine vollständige Ableitung aller Einzelheiten aus der Originalquelle.

Die damaligen 251 Geräte allein beweisen deshalb weder alle geforderten Funktionen noch 5–20 fachlich richtige Signale pro ECU, korrekte Wertebereiche, Netzanzahlen oder eine bestandene Simulation. Schon die Vorschau lässt 18 Sensoren/Aktoren ohne Zuordnung. Das Wort „Musterprojekt“ stammt aus der Datei, ist aber keine gesonderte Nutzerentscheidung für eine Beispielvorlage.

Der aktuelle Wizard verwendet `sourceOnly: true` und startet ohne ausdrücklich akzeptierten Beispielentwurf mit `REAL_PROJECT`. Das entspricht der späteren Nutzeranforderung, die Originalquelle zu verwenden. Die Funktionsfähigkeit des Ersatzpfads muss jedoch bis zum fertigen Entwurf hergestellt werden.

Beleg: [Alter Parser](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/nov02/frontend/src/features/agent/lib/engineering-specification.ts), insbesondere `engineeringGenerationMode`, `expandArchitectureChains`, `chainFromTemplate`; aktueller Parser im kanonischen Projekt ab Zeile 2120.

### 3. Clusterwissen und Zuordnungslogik sind weiterhin vorhanden

Die Verzeichnisse `industry-templates`, `topology-cluster-knowledge.ts` und `functional-device-design.ts` haben gegenüber dem angefragten Commit keine Änderungen. In `equipment-clustering.ts` betreffen die sechs geänderten Zeilen vor allem den Vorrang eines geprüften Plan-Owners vor historischen Zuordnungsvorschlägen. `buildEquipmentClusters()` und die fachlichen Clusterregeln existieren weiterhin.

Die Hauptursache ist somit der geänderte Datenzufluss in diese Funktionen. Ohne konkrete Ketten entstehen keine fachlichen Cluster; mit nummerierten Mengenplatzhaltern entstehen generische Einzelgruppen. Die aktuelle Gegenprobe mit dem alten Parseraufruf bestätigt, dass die Engine fachliche Cluster weiterhin bilden kann.

### 4. Vollständige Quellenplanung ist heute ein vorgeschalteter langer Modellprozess

Im angefragten Stand war `generate_reference_design` ausschließlich für `EXAMPLE_PROJECT` zugänglich. Heute ist der vorhandene Planer auch für `REAL_PROJECT` geöffnet. Quellenanalyse startet automatisch; nach Übernahme pauschaler Befunde und Klärung von Industrie/Kommunikationsvorgaben startet auch die Ausarbeitung automatisch. Fehler verlangen einen ausdrücklichen neuen Versuch. Prüfung und Übernahme bleiben notwendig.

Der Planer bearbeitet Inventar, Funktionen, Anschlüsse, Parameter, Messgrößen, Befehle und Kommunikation in getrennten Modellschritten. Im aktuellen Code werden Inventarentscheidungen unter anderem in Gruppen bis acht, Funktions-/Anschlussentscheidungen in Vierergruppen und Kommunikationsentscheidungen für jeweils zwei Sender bearbeitet. Das erklärt die größere Abhängigkeit von einem vollständigen Modelllauf vor sichtbaren Clustern. Diese Arbeit war in der damaligen unmittelbaren Vorlagenvorschau nicht enthalten.

Die Modellkonfiguration hat sich im Arbeitsstand ebenfalls geändert: lokal `qwen3.5:9b` statt des am 02.11. konfigurierten `qwen3.8:27b`; Fast-Modell bleibt `llama3.1:8b`. Daraus lässt sich ohne vergleichbaren nativen Lauf keine Geschwindigkeits- oder Qualitätsaussage über beide Modelle ableiten.

### 5. Der jüngste Größenfehler war bereits im alten Commit enthalten

`readDocumentIntakeResponse()` addiert am 02.11. bereits alle empfangenen Bytes, einschließlich Fortschrittsmeldungen. Der Referenzplaner verwendet schon damals eine Grenze von 24.000.000 Bytes. Der lange aktuelle Pflichtpfad hat diesen vorhandenen Fehler im realen Lauf sichtbar gemacht. Es handelt sich nicht um einen neu eingeführten Grenzwert.

Die lokale Reparatur vom 18.11. begrenzt einzelne NDJSON-Nachrichten und unfertige Nachrichten statt der Summe bereits verarbeiteter Fortschrittsmeldungen. Sie ist lokal geprüft, aber noch nicht produktiv. Eine Rückkehr zum Commit vom 02.11. enthielte diesen Fehler ebenfalls.

Beleg: [Alter Reader, Zeile 121](I:/PycharmProjects/My_first_Network_Simulator/docs/implementation-workloads/neu9-user-wizard-20261113/wizard-comparison-99f89a1e-20261118/nov02/frontend/src/features/agent/lib/engineering-agent.ts); aktuelle Laufzeit- und Reparaturnachweise liegen unter `../source-planning-20261117/stream-limit-repair/`.

### 6. Angezeigte Prüfungskarten sind zum Teil älter als vermutet

„Beispielprojekt mit Referenzentwurf“ existiert am 02.11. bereits in `referenceReview()` ab Zeile 2291. „Funktionen zuordnen“ existiert ebenfalls bereits, ab Zeile 3583, erscheint aber nur bei tatsächlichen Funktionsbefunden. Durch den geänderten Quellenablauf werden diese vorher optional sichtbaren Bereiche häufiger zum Bestandteil des Weges.

Die aktuelle Fassung benennt den Beispielbereich in optionale Ergänzungen um und zeigt Funktionszuordnungen nicht zusätzlich an, solange die vollständige Quellenplanung erforderlich ist oder ein akzeptierter Plan vorliegt. Planfunktionen werden an die bestehenden Cluster weitergereicht.

### 7. Layout und Technologieauswahl enthalten inzwischen Verbesserungen

| Bereich | 02.11. | Aktuell |
|---|---|---|
| Projektname/CSS | Breiter Selektor `.agent-project-name-step input` trifft auch verschachtelte Checkboxen; 100 % Breite, Mindesthöhe 44 px | Selektor auf das eigentliche Namensfeld begrenzt; Checkbox und Text separat kompakt formatiert |
| Quellen-/Referenzkarten | Größere Standardabstände; ausführliche Zusatzfelder | Kompakte Quellenkarten; Zusatzangaben ausklappbar |
| Technologien | Auswahl nach Branche, Erkennung und Implementierungsstatus vorgefiltert | Gesamter registrierter Katalog sichtbar; Fuzzy-Suche mit UND/ODER/NICHT, Status berücksichtigt |
| Status vor START | Überschrift, Beschreibung, Befunde und Blocker | Zusätzlich Gerätezahlen/-listen, Eckdaten, Architekturschema und neun noch nicht gestartete Prozesskarten |
| Bestätigte Netz-/Geräteangaben | Quelle samt Review-Metadaten als instabiler Schlüssel | Review-Metadaten bei der Identitätsbildung getrennt; Änderungen löschen bestätigte Angaben nicht unnötig |

Der Checkbox-Überlauf war in der CSS-Regel des angefragten Commits bereits angelegt. Auch das heute gewünschte vollständige Statuslayout vor START ist dort noch nicht vorhanden. Diese Teile würden durch eine vollständige Rückkehr zu diesem Commit nicht verbessert.

## Gezielter Reparaturpunkt

Die frühere fachliche Gruppierung und automatische Zuordnung sind als vorhandene Fähigkeiten wiederzuverwenden. Entscheidend ist, die übernommenen Quellenanforderungen zuverlässig in konkrete, prüfbare Teilnehmer und funktionale Beziehungen zu überführen und diese im bestehenden Cluster-UI verfügbar zu machen. Pauschale Mengen dürfen weder als fertige Geräte gelten noch in einem leeren Zwischenzustand steckenbleiben.

Für die weitere Reparatur sind drei Anforderungen aus diesem Vergleich belegt: vollständige Geräteoberfläche während der Quellenverarbeitung; quellengebundene, überprüfbare automatische Geräte-/Owner-Ausarbeitung mit sichtbaren Zwischenergebnissen; begrenzter, wiederaufnehmbarer Planungsablauf ohne Verlust aller Ergebnisse bei einem Transportfehler. Quellenwerte, bestätigte 25/10/5 Netze, notwendige Reviews und technische Validatoren bleiben verbindlich. Die jetzigen CSS-, Katalog- und Vorstart-Verbesserungen können dabei erhalten bleiben.

Der Vergleich ändert den Abnahmestand nicht: Das tatsächliche „neu 9“ ist weiterhin nicht bis zur vollständigen Simulation bestanden.

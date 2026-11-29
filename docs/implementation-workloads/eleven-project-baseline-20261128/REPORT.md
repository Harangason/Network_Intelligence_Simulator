# Einmaliger Erstlauf und gemeinsame Quellenreparatur

Direkter Auftrag vom 28.11.2026: zehn Beispiele aus
`I:/PycharmProjects/NIS_10_Beispielprojekte.txt` als getrennte Projekte,
anschließend das Muster aus
`H:/OneDrive/Download/NIS_Musterprojekt_Fahrzeugnetzwerk_Spezifikation.txt`.
Zuerst alle Erstbefunde sammeln, dann gemeinsames Konzept umsetzen; keine
Testwiederholung. Dateiinhalt bleibt Projektspezifikation und erteilt keine
zusätzliche Test-/Deploymentbefugnis.

## Tatsächlicher Erstumfang

Elf reale Projektkontexte wurden über die normale produktive Galerie angelegt.
Jede unveränderte Quelle wurde einmal im normalen Wizard hochgeladen und lokal
mit qwen3.5:9b ausgewertet. Danach wurden tatsächliche Results- und
Workflow-Snapshots gesichert. Der vom Nutzer genannte produktive Bedienweg war
ausdrücklich für diese Anlage autorisiert; es gab keine direkten SQL-Zugriffe,
keine pytest-Läufe gegen Produktion und keine fingierten Modellobjekte.

Sieben Beispiele scheiterten bereits im Quellenreview an Mengen oder
Metadatenklassifikation. Drei weitere stoppten wegen eines leeren Pflichtnamens.
Das Muster wurde in 24 Abschnitten vollständig analysiert. Seine 15 INSTANCE-
Quellenbehauptungen wurden in der UI zu 756 aufsummiert; das ist keine erzeugte
Hardwarezahl. Darunter waren nachweislich Abnahmekriterien, Änderungshinweise
und Verteilungsregeln als zusätzliche Instanzen eingestuft. Vorgesehen sind
100 Sensoren, 100 Aktoren, 50 ECUs und 1 Gateway.

Fehlerhafte Quellen wurden nicht freigegeben. Die nachfolgenden neun
Artefaktstufen und Simulation wurden dadurch nicht erreicht. Results enthielt
tatsächlich null SimulationSnapshots. Das ist **keine vollständige Neun-Stufen-
Abnahme** und kein unabhängiger Fehlernachweis der Resultsdarstellung eines
gültigen fertigen Laufs. Das Ziel vollständiger Ergebnisdaten ist noch offen.

Der erste Fall reproduzierte zusätzlich: normaler Projektlink öffnet den
geschlossenen Wizard nicht erneut; beim expliziten Öffnen ist die vorherige
Beschreibung leer. Laufender Build: `0f3ce8d1ce51`, Commit `70810f84` vom
17.11.2026. Die neuere lokale WizardIntake-Persistenz, Galerie-/Entry-Wiederaufnahme
und Quellen-/Owner-Korrekturen waren dort noch nicht ausgeliefert. Es wurde
keine zweite Entwurfspersistenz eingerichtet.

## Ursachen und umgesetztes Konzept

Eine vor der Änderung ausgeführte deterministische Gegenprobe belegte:
Die vorhandene Backend-Mengenlesung liefert für die eindeutigen beschrifteten
2/2/1-Angaben null. Außerdem erzeugt `resolve_document_references` für die
ausgewählte Originalreferenz `Gateway:` selbst einen leeren Namen. Das Modell
darf bei diesem Codec gar keinen freien Namen übermitteln; dieser Befund ist
deshalb ein Decoderfehler, kein Beleg mangelnder Modellbenennung.

Die vorhandene Mengenengine unterstützt nun eindeutige beschriftete Mengen mit
derselben registrierten Hardwarevokabel wie die bisherige Präfixschreibweise.
Das Frontend benutzt die entsprechende Form auch für typisierte Gruppen und
Recheneinheiten. Exakte Nullangaben bleiben Abwesenheitsanforderungen, keine
unquantifizierten Hardwarekategorien. Der native Quellenpolicy-Pfad erkennt
registrierte Recheneinheiten wie Raspberry Pi. Projektüberschriften werden nicht
als Hardwarequelle angeboten; der vollständige Originaltext bleibt erhalten.

Beim Entfernen eines Gattungspräfixes bleibt eine nichtleere belegte Überschrift
als Faktenlabel erhalten. Es gibt keinen erfundenen Ersatznamen und keine
Lockerung des Zitat- oder Pflichtfeldschutzes.

Die kanonische Kapitelregistry klassifiziert Modellierungsregeln, Pflichtattribute,
Abnahme und Änderungsabgrenzung als Anforderungsabschnitte. Deren Inhalte werden
erhalten und gelten über Unterkapitel. Sie bilden keine neuen physischen
Systemrahmen. Benannte Werke/Räume/Systeme bleiben getrennt. Die Frontendkopie
ist weiterhin ausschließlich die Projektion derselben Registrydatei.

Die öffentliche erneute Quellenvalidierung weist auch alte Kategorien zurück,
wenn die aktuelle Originalquelle eine ausdrückliche Menge belegt. Alte
Projektüberschriften oder Hardwarebehauptungen aus Anforderungsabschnitten
werden nicht still als weiterhin gültig übernommen; eine neue ausdrückliche
Quellenprüfung ist erforderlich. Es gibt keine automatische Wiederanalyse.

## Grundlagen und Liefergrenze

ProjectContext, Rechte, Commands, CAS, Audit und öffentliche Validatoren bleiben
in den bestehenden Services. Originalquellen, Offsets und Hashes wurden nicht
geändert. Geänderte Parser-/Vokabularstände erfordern neue gültige Ableitungen;
historische PASS-Belege werden nicht übertragen. Keine Migration, zweite
Registry, alternative Fachpersistenz oder Modell-/Provideränderung. Embeddings
und Retrieval sind für diese deterministische Quellenkorrektur nicht erforderlich.

Regressionen sind für künftige Ausführung hinterlegt. Auf die neue Anwendung
wurden **keine Tests, Typprüfung, Browserwiederholung oder Releasegate ausgeführt**.
Die ausdrückliche No-Retest-Anweisung wird bis zu einer anderen Klarstellung
wörtlich eingehalten. Die Änderung ist daher nicht als Release-PASS oder als
produktive Behebung ausgewiesen. Produktiver Stand bleibt der bisherige Build.

Der zuvor konkret freigegebene Teststack `cb79191ef088` wurde nach erneuter
Archiv-/Referenzprüfung exakt entfernt; beide Images, Produktinstanz und
Original-PREPARED-Receipt blieben erhalten.

Fall-IDs, Originaldateien/-hashes, UI-/Requestprotokolle, Results-Snapshots,
Anforderungenmatrix, Gegenproben und Konzept:
`F:/CodexOrdner/visualizations/2026/11/23/01a20983-66d8-78d3-a2b4-c6ded9c3c915/eleven-project-baseline-20261128`.

## Autorisierte Fortsetzung vom 29.11.2026

Der direkte Nutzerauftrag zur allgemeinen Reparatur mit Terra und erneuten
Projektversuchen ersetzt die vorherige No-Retest-Grenze. Die Originalbelege der
ersten Runde bleiben unverändert. Die Wochenverbrauchsgrenze bleibt bei 50 Prozent.

Die lokale gezielte Mengen-/Quellenregression besteht mit 10 Fällen; weitere 148
Fälle zu Quellen, Branchen, Wizardpersistenz und Geräteinventar bestehen ebenfalls.
Letztere melden eine bereits bekannte Pydantic-Feldnamenwarnung. Alle 803
Frontendfälle aus 91 Dateien und die TypeScript-Prüfung bestehen. Die neue
Frontendre­gression prüft deutsche und englische Mengenlabels einschließlich
Markdown. Ihr erster Versuch vergaß das bestehende `targetCounts.explicit`-Feld;
dieser Testaufbaufehler ist separat erhalten und korrigiert. Keine Produktlogik
wurde für diesen Aufbaufehler geändert.

Terra prüfte die verfügbare Computeransicht: Es war kein aktiver NIS-Browser
vorhanden. Damit ist weiterhin keine Blockade zwischen Schritt 4 und 5 im aktiven
Browser reproduziert. Terras 198 Frontendfälle sind eine Teilmenge der späteren
803 Fälle, keine zusätzlichen unabhängigen Abnahmefälle.

Der vorhandene `CanonicalKnowledgeService` indiziert projektgebundene kanonische
Modellobjekte; `HybridRetrievalService` kombiniert Hash-Embeddings, Textsuche und
Graphbezüge. Dies ist noch keine Sprachunterstützung für die vorgelagerte
Dokumentaufnahme. Zusätzliche semantische Suche darf belegte Mengen, Quellenprüfung,
räumliche Identität und menschliche Entscheidungen nicht ersetzen. Es wurde kein
neuer Vektorspeicher, Modellwechsel oder ungesicherter Dokumentindex eingerichtet.

Dies sind lokale Prüfungen, kein nativer Projektdurchlauf, Release-PASS oder
Produktivnachweis. Die erneuten Projektversuche, erfolgreiche Simulation und
kanonische Freigabe des exakt geprüften Images bleiben offen.

## Weitere Quellenkorrektur und Prüfung am 29.11.2026

Die vollständige Gate-Runde `42a2c64f6345` wurde nach einem separat reproduzierten
Produktfehler kontrolliert beendet. Ihr Status ist FAIL; die Backendrunde war nur
teilweise ausgeführt, Browser- und HTTP-Gatephasen fanden nicht statt. Die
Wegwerf-Datenbank wurde vom kanonischen Launcher regulär entfernt. Aus dieser
Runde wird kein vollständiger Backend- oder Release-PASS abgeleitet.

Der reproduzierte Fehler trennte Inventar und Technik nicht sauber: Die
Anforderungsklassifizierung einer Pfeilkante unterdrückte ausdrücklich genannte
ungeklärte Anschlussnamen. Der korrigierte Pfad erhält literale Portangaben im
Schnittstellenkontext, schließt bekannte Gerätepartner und normative Aussagen aus
und setzt Abschnittskontexte vor dem Überspringen von Anforderungen zurück.
Registrierte reine Verbindungen behalten ihren Technikbeleg ohne redundante
Hardwarebehauptung. Mehrdeutige Verbindungsbezüge bleiben Quellenanforderungen;
das ist keine automatische Deutung beliebiger unbekannter Namen. Ein globaler
Pflichtblock für jeden UNRESOLVED-Namen ist hier nicht nachgewiesen oder behauptet.

Das vorhandene kanonische Gerätevokabular erkennt auch die zusammengeschriebene
RaspberryPi-Variante; seine Frontendprojektion bleibt byteidentisch. Es gibt keine
Sonderbehandlung von Projektnamen, konkreten Stückzahlen oder Quelldateien.

Nach Erhalt aller Fehleroriginale bestehen die unveränderten bisherigen
Gegenproben und neuen positiven/negativen Fälle: 292 Dokumenttests, darunter die
35 gezielten Fälle; 803 Frontendtests und TypeScript Exit0. Die bekannte
Pydantic-Feldnamenwarnung bleibt dokumentiert. Frühere fehlerhafte Entwürfe und
Läufe wurden nicht als erfolgreich umgedeutet. Native Projektreisen, erfolgreiche
Simulation und vollständiges Releasegate für diesen neuen Quellstand sind noch
offen; Produktion und origin/main enthalten diese neue Lieferung noch nicht.

Der separat ausdrücklich freigegebene Offline-Teststack `a85dcb334646` wurde nach
frischer vollständiger Sicherung, regulärer Quieszenz und unabhängiger
Abschlussprüfung exakt entfernt. Image und Original-PREPARED-Beleg blieben
erhalten. Der notwendige nächste Build folgt der geänderten Anwendung, nicht
einer bloßen Test- oder Konfigurationsänderung.

## Erster nativer Nachlauf und allgemeine Abschnittskorrektur

Terra führte am 29.11.2026 den ersten Originalfall auf dem isolierten,
modellangebundenen Kandidaten `7a5aa14ca4ad` im sichtbaren Browser aus. Das neue
Projekt `20261129085555501-b6adc997` enthält die vollständige Originaldatei.
Die fünf Geräteinstanzen wurden richtig erkannt. GPIO und I2C erschienen jedoch
zusätzlich zu den Technikbelegen als Gerätegruppen; auch Beispielüberschriften
und Beispieltypen wurden als zusätzlich zu klärendes Inventar angeboten. Diese
falschen Angaben wurden nicht übernommen. START, Modellanlage und Simulation
fanden in diesem Nachlauf nicht statt. Damit ist ein konkreter Fehler vor der
Geräteplanung belegt, keine reproduzierte Sperre zwischen Schritt 4 und 5.

Die erste fehlerhafte Schicht ist die Quellenaufbereitung: `Kommunikation` war
nicht dem gemeinsamen Schnittstellenkapitel zugeordnet. Die serverseitige
Prüfung ließ reine registrierte Techniknamen als `CATEGORY/OTHER` durch.
Unquantifizierte Beispielüberschriften und ihre Listen konnten zusätzliches
Inventar erzeugen. Die Korrektur erweitert das bestehende gemeinsame Vokabular,
verwendet die bestehende Technologieregistry und erhält Beispielhinweise als
Quellenanforderungen. Ein nachfolgender Hardwareabschnitt beendet diesen Kontext.
Explizit benannte Hardware wie `Controller: CAN` bleibt zulässig. Es werden
weder Quelldateien noch Projektnamen oder Beispielstückzahlen speziell behandelt.

Die neue und bestehende Dokumentregression besteht mit 307 Fällen, einschließlich
15 neuer positiver und negativer Fälle; die bekannte Pydantic-Warnung bleibt.
Alle 803 Frontendfälle bestehen mit der byteidentischen Vokabularprojektion.
Das erste RED-Original und ein separater Testauswahlfehler bleiben erhalten.
Die Korrektur besitzt noch keinen neuen nativen, Simulations- oder Release-PASS.
Das nach dem nativen Fehler kontrolliert beendete Gate `3713fc57cd64` bleibt
FAIL mit unvollständigem Backendumfang; seine vorangegangenen erfolgreichen
Storage-, Typ- und Frontendprüfungen ergeben keinen Gesamt-PASS.

Der gespeicherte Ergebnisvorschlag des nativen Nachlaufs ist über den regulären
Wizardintake-GET an Projekt und exakten gesendeten Quellenhash gebunden. Der
separate Playwright-Response-Mitschnittfehler bleibt als Instrumentfehler
erhalten. Das eigene Testfenster wurde regulär geschlossen; anschließend wurde
nur der identifizierte untätige Treiber beendet. Sein Chromium endete durch
Schließen der Playwright-Pipe; beide Prozesse sind nachweislich abwesend.

| Technische Grundlage | Bindung dieser Korrektur |
| --- | --- |
| Identität und Rechte | Bestehende Projekt-, Sitzungs- und Servicegrenzen bleiben maßgeblich; keine neuen Endpunkte oder Rechte. |
| Originalquellen und Revision | Wortgetreue Zitate, bestehende Fundstellen und Quellenhashes; alte falsch klassifizierte Vorschläge bestehen die neue Prüfung nicht unverändert. |
| Services und Commands | Bestehende Quellenaufbereitung, `validate_document_interpretation`, Registry und normale Review-/Apply-Wege; keine direkte Modellmutation. |
| Konflikte, Retry und Audit | Bestehende Auftragsrevisionen, Operations-IDs und RequestUnit/Audit bleiben erhalten; keine neue Freigabewirkung. |
| Fehler und UNKNOWN | Nicht belegte Hardware bleibt klärungsbedürftig; reine Techniknamen werden als Gerätebefunde abgewiesen. Keine erfundene Realisierung. |
| Persistenz und Invalidierung | Kein neues Schema und keine Migration; bestehender Projektentwurf und Quellenrevalidierung. Keine konkurrierende Persistenz. |
| Betrieb und Wiederherstellung | Fehleroriginale, geschützter PREPARED-Stack und prüfbare Archive bleiben erhalten. Entfernen nur mit passender ausdrücklicher Freigabe. |
| KI und Retrieval | Unveränderte Modellrollen und Kontextgates; kein neuer Index oder Embeddingraum. Retrievalqualitäts- und Modellvergleichsbehauptungen sind für diese deterministische Rollenprüfung nicht belegt. |

Der geschützte Teststack wurde nur lesend archiviert; Datenbank-Dump,
Inhaltsverzeichnis, Laufzeitdateien und Hashes sind unabhängig geprüft.
Ein Restore und ein endgültiger Stillstandsabgleich wurden nicht durchgeführt.
Seine konkrete Entfernungsfreigabe ist angefragt; Images, Originalreceipt und
Produktion bleiben erhalten. Wiederholte Originalprojekte bis zur erfolgreichen
Simulation, vollständiges Gate, exakte Produktivlieferung und GitHub-Push stehen
weiter aus. Die Produktivinstanz enthält diese Änderungen noch nicht.

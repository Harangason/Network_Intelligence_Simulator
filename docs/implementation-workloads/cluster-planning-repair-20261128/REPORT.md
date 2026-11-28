# Geräteplanung und Clusteranlage: Reparaturstand 28.11.2026

Auftrag: Geräteplanung und funktionale Clusteranlage prüfen, die unveränderte
„neu 9“ bis zur erfolgreichen Simulation ausführen und ausschließlich den
vollständig geprüften Stand über den kanonischen Releaseweg ausliefern.
Dieser Bericht ist eine lokale Quellen-/Testübergabe, kein Release-PASS.

## Gesicherte Befunde und Änderung

Die produktive Planung des Nutzerprojekts wurde auf ausdrücklichen Auftrag
regulär abgebrochen. Der Server bestätigte REFERENCE_CANCELED/CANCELED;
kein unvollständiger Geräteentwurf wurde übernommen. Das Produkt verwendet
weiterhin das ältere Image 5632fc5d2807…; ein Neustart wäre keine Lieferung
der aktuellen Reparaturen.

Die Quellenverarbeitung baute für jede Zeile erneut die vollständige
Abschnittszuordnung auf. Identitätsprüfungen kopierten außerdem vollständige
Technologieprofile; der Transportvergleich normalisierte fremde Aliasse auch
für Zeilen ohne passenden Treffer. Die Änderung verwendet eine lokale
Abschnittstabelle je Aufruf, selektive Registerfelder und dieselbe vollständige
Mehrdeutigkeitsprüfung erst nach einem tatsächlichen Aliasfund. Es gibt keinen
neuen globalen Cache und keine Quellenkürzung.

Eine zusätzliche Kataloghypothese wurde durch Integration widerlegt: Interne
Mengenplätze werden für gebündelte native Entscheidungen benötigt. Ihre
Entfernung wurde zurückgenommen. Der bestehende Planer unterscheidet bereits
unbestätigte Mengenplätze von wörtlichen Geräteidentitäten und lässt die
fachlichen Namen nativ planen. Eine neue Gegenprobe sichert diesen Vertrag
für generische Mengen. Die fehlgeschlagene Hypothese und ihre Originalbelege
bleiben im Arbeitsarchiv erhalten.

## Anforderungen und Nachweise

| Grundlage | Bindung und aktueller Nachweis |
| --- | --- |
| Identität, Projektrechte, Commands, Audit | Bestehende ProjectContext-/Proposal-/Review-/Commandwege unverändert. Kein neuer schreibender Einstieg oder Rechtepfad. Vollständige Releaseintegration noch offen. |
| Originalquelle und Revision | Originaldatei unverändert: SHA256 `32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60`, 11704 Bytes, 11578 Zeichen. Tests erhalten Zitate, Offsets, beide LIN-Mengen und Abschnittsgrenzen. |
| Konflikte, Retry, Idempotenz | Vorhandene Mengenentscheidung/Review bleibt maßgeblich; keine automatische Auswahl oder Aufweichung. Bestehende Inventarbündel einschließlich Schutz gegen falsche Namen/Identitäten geprüft. |
| Persistenz, Migration, Invalidierung | Keine Persistenzänderung/Migration. Die Lookup-Tabelle lebt nur im einzelnen Funktionsaufruf; geänderte Quellen werden neu ausgewertet. |
| Unavailable/Unknown und Modellgrenzen | Bestehende Validatoren, Token-/Kontextschutz und Modellkonfiguration unverändert. Keine Modellantwort als Fachfreigabe behandelt. |
| Wissensretrieval/Embeddings | Für diese deterministische Auswertung wörtlicher Quellen und registrierter Transportaliase nicht anwendbar. Kein neuer Wissensindex oder Embeddingraum. |
| Betrieb und Wiederherstellung | Eigener PREPARED-Stack 1fafe04c997f vollständig lokal archiviert, nach konkreter Nutzerfreigabe nur dessen Testressourcen entfernt. Originalreceipt und Images erhalten. |

Lokale Prüfungen am korrigierten Stand: 43 Quellen-/Inventartests über
`scripts/run-isolated-tests.py`, 802 Frontendtests aus der vollständigen
kanonischen Sammlung, TypeScript Exit 0; keine Fehler oder übersprungenen Fälle
in diesen beiden Testsätzen. Direkte pytest-Ausführung wurde wegen geerbter
Produkt-DSN vom Testschutz abgewiesen, bevor Datenbanktests liefen; danach
ausschließlich kanonische Wegwerf-Datenbanken verwendet. Ein breiterer
Zwischenlauf wurde abgebrochen und gilt nicht als PASS; sein eigener
Testcontainer wurde anschließend regulär gestoppt und positiv abwesend geprüft.

Die Modellanfrage wurde mit kontrollierten Quellenfakten unmittelbar vor
Inferenz abgefangen. Das ist ein Diagnosebeleg und keine native Abnahme.
Offen bleiben die vollständige unveränderte native Dokumentauswertung,
Geräte-/Funktions-/Clusterplanung, gespeicherte Simulation mit den drei
geforderten Verhaltensfällen, die verlangten vollständigen Prüfungen,
das kanonische Releasegate und die exakte produktive Imageübernahme.

Rohbelege und Workload liegen unter
`F:/CodexOrdner/visualizations/2026/11/23/01a20983-66d8-78d3-a2b4-c6ded9c3c915/resume-20261125/known-errors-repair-20261126/cluster-planning-repair-20261128`.
Budgetgrenze: 50 Prozent Wochenverbrauch; Abstimmung mit anderen Chats nur
über den Nutzer. Historische PASS-Belege werden nicht auf neue Quellen übertragen.

## Reale native Wiederholung und Owner-ID-Korrektur

Der isolierte Kandidat `cb79191ef088` (Commit `00ab382e`, Image
`19b2424319d6…`) hat die unveränderte Originaldatei vollständig in 15 Abschnitten
ausgewertet. Beide LIN-Zitate und die bestätigte Auswahl 25 LIN-Netze blieben
erhalten. 50 funktional benannte Controller wurden anschließend in sieben
realen Modellantworten validiert. Das ist noch kein gespeichertes Gesamtmodell.

Das erste Sensorpaket scheiterte in beiden tatsächlichen Versuchen:
`owner_device_id` enthielt Controllernamen statt vorhandener Geräte-IDs.
Die bestehende öffentliche Prüfung lehnte diese Antwort korrekt ab. Das
interne native Ausgabeschema ließ zuvor beliebige Zeichenfolgen zu. Der exakte
gesicherte Fehlerbody bestand dieses alte Schema; eine Gegenprobe mit dem
korrigierten Decoder weist ihn ab. Eine synthetische Ersetzung durch die
zugehörigen gültigen IDs ist ausschließlich eine positive Gegenprobe und kein
erfolgreicher neuer Modelllauf.

Der native Decoder begrenzt separate Inventarrollen und einzelne neue
Hardwareentscheidungen auf vorhandene Controller-/Gateway-IDs desselben
Quellenprofils. Ohne passenden Host bleibt null möglich. Eine gemischte
Sammelantwort kann weiterhin ihren eigenen Controller enthalten; die strenge
öffentliche Identitätsprüfung bleibt dort erhalten. Kein Anzeigename wird
automatisch in eine ID umgeschrieben. Modellinstruktion, kompakter Codec und
öffentliche Prüfung verwenden denselben Identitätsvertrag.

Gezielte RED-Gegenproben: 10 Fehler und 2 positive Kontrollen am alten Schema.
Der vollständige lokale Reasoner-Nachlauf ergab 144 PASS und zwei Fehler in
alten Schema-Erwartungen. Diese erwarteten ohne vorhandenen Controller noch
eine freie Owner-Zeichenfolge; die Erwartungen wurden auf ausschließlich null
verschärft. Abschließender fokussierter Nachtest: 18 PASS, 131 nicht ausgewählt,
einschließlich gültiger/falscher Rollen und Profile, fehlender Hosts,
Batch-/Codec-Erhaltung und derselben Antwort als Controllerquelle. Ein neuer
Test hatte zunächst vorbereitete Fakten statt der Originalquelle geändert;
die öffentliche Quellenprüfung wies diese Fixture korrekt ab. Das Original
bleibt erhalten, die korrigierte Probe verwendet eine echte generische Quelle.

Der parallel begonnene vollständige Releasegate `4dbc7674210e` wurde nach dem
zweiten nativen Fehler vor weiteren Codeänderungen kontrolliert beendet.
Sein Backendlauf gilt nicht als PASS. Originalreceipt und Logs bleiben erhalten;
die eigene Wegwerf-Datenbank wurde durch den kanonischen Launcher entfernt
und ihre Abwesenheit bestätigt.

CB791 ist vollständig lesend archiviert: 29 Dateien, Datenbankdump mit TOC,
vier Laufzeitwurzeln und Inhaltsprüfsummen; ein unabhängiger Leser bestätigte
alle 42 Wurzeleinträge. Ein tatsächlicher Restore wurde nicht ausgeführt.
Originalreceipt bleibt PREPARED, Images bleiben erhalten. Die spezifische
Zustimmung für dessen Stack-only-Entfernung ist noch offen. Vor ihrem Eingang
erfolgt kein Ersatz des geschützten Stacks.

Die Owner-Korrektur ist noch nicht produktiv. Weiter offen: korrigierter
nativer Originallauf bis zu gespeicherten Geräten/Clustern und erfolgreicher
Simulation, die vollständigen vorgeschriebenen Prüfungen, exakter PASS-Beleg,
Produktübernahme und Push. Die unveränderte Frontendprüfung mit 802 PASS und
TypeScript Exit 0 ersetzt diese Nachweise nicht.

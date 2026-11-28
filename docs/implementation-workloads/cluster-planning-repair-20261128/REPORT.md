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

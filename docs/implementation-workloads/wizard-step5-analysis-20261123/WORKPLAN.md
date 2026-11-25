# Notwendige Arbeiten — geplant, nicht ausgeführt

Fortschreibung 25.11.2026: Der Nutzer hat Coding ohne Testausführung ausdrücklich
beauftragt und den geplanten Beginn auf sofortige Fortsetzung vorgezogen.
[Codeänderungen, Grenzen und noch ausstehende Prüfungen](../wizard-step5-coding-20261125/REPORT.md).
Die folgenden historischen Statuswerte beschreiben die Analyse vom23.11.; sie sind
kein aktueller Test- oder Liefernachweis. Neuer Stand: CODED_UNTESTED.

Dieser Plan dokumentiert den Analyseauftrag vom23.11.2026. Er ist keine Implementierungs- oder Ausführungsfreigabe und kein Testnachweis. Grundlage und Nachweisgrenzen: `REPORT.md`.

| ID | Notwendige Arbeit | Abnahmekriterium / erforderlicher Nachweis | Status |
|---|---|---|---|
| A1 | Konkreten Fehlerfall und früher funktionierenden Stand binden | Originaleingabe mit Hash, Ergänzungen, Projekt-/Entwurfsrevision, gewählter Pfad, aktive Produktversion und frühere Vergleichsversion festhalten. Dieselbe Quelle gegenüberstellen; keine alte Gesamtabnahme aus anderer Eingabe übertragen. | OFFEN |
| A2 | Datenverlust entlang der Übergaben lokalisieren | Quellenbefunde → geprüfter Entwurf → Ketten → Funktionsbaum → Schritt5 → Proposal/Apply für jede Funktion, Nachricht und jedes Signal mit stabilen Referenzen vergleichen. Erste tatsächlich fehlerhafte Schicht benennen. | OFFEN |
| A3 | Gemeinsame Darstellung des vorhandenen Entwurfs planen und umsetzen | Bestehende Services/Modelle erweitern. Projekt, Quellenhash, Entwurfsrevision und Generatorversion binden. Vor-/Nachstart lesen denselben fachlichen Stand; Status unterscheidet erkannt, vorgeschlagen, bestätigt, gespeichert, offen und nicht verfügbar. Keine zusätzliche Fachpersistenz. | NICHT AUSGEFÜHRT |
| A4 | Vollständige Funktionserkennung und Zuordnung reparieren | Mehrere Funktionen pro Controller, gleiche Namen auf verschiedenen Controllern, atomare/zusammengesetzte Funktionen und lokale Abhängigkeiten verlustfrei behandeln. Keine Funktion aus bloßer Erreichbarkeit oder Gerätezahl erfinden. | NICHT AUSGEFÜHRT |
| A5 | Signal-/Nachrichtenübernahme reparieren | Explizite Ein-/Ausgänge, mehrere Signale pro Nachricht, mehrere Nachrichten pro Funktion und bewusste Sender/Empfänger erhalten. Originalnamen/-IDs, Kodierung, Einheiten, Startbits, Byteorder, Freigabemodus und Zeitvorgaben nicht durch generische Statusdaten ersetzen. Fehlende Angaben sichtbar lassen. | NICHT AUSGEFÜHRT |
| A6 | Funktionsbaum und Referenzprojektion vervollständigen | Vorhandene normale und Referenzketten samt Quellenaufgaben anzeigen; nicht allein nach `functional_output_template` filtern. Leere Signalliste nur bei tatsächlich fehlender oder noch offener Bindung, mit Erklärung. Lokale Daten sind nicht automatisch Busnachrichten. | NICHT AUSGEFÜHRT |
| A7 | Schritt5 fachlich vervollständigen | Funktionen, Nachrichten, Signale und Beziehungen vor START prüfbar auflisten. Zähler entsprechen ihrer ausgewiesenen Entwurfsmenge. Keine Ausführung oder Speicherung behaupten. Blocker mit Objektbezug und regulärer Rücksprungmöglichkeit. | NICHT AUSGEFÜHRT |
| A8 | Regressionen ergänzen und bestehende Schutztests erhalten | Gezielte Gegenprobe muss vor Reparatur scheitern und danach bestehen. Bisherige Rechte-, Quellen-, Start-, Revisions- und Freigabeguards bleiben streng. Keine bloße Ersetzung der Leeranzeigen-Assertion durch beliebige Zahlen. | NICHT AUSGEFÜHRT |
| A9 | Vollständige fachliche Wiederholung und Lieferung | Nach Reparatur reguläre vollständige Originalprüfung bis gespeichertes Modell und erfolgreiche ALL-Simulation, dann erforderliches vollständiges Releasegate. Exakt getestetes Image regulär liefern und aktive Identität/Gesundheit/betroffene UI nachweisen. Alles erst unter neuem ausdrücklichem Ausführungsauftrag für diese Reparatur. | NICHT AUSGEFÜHRT |

## Geplanter Prüfumfang

- Positiv: ein Controller mit mehreren expliziten Funktionen; mehrere Ein-/Ausgänge; mehrere Signale je Nachricht; mehrere Nachrichten je Funktion; lokale Abhängigkeit ohne Busübertragung; reine Empfangsfunktion; bidirektionale Kommunikation; keine künstliche Funktion für passive Geräte.
- Pfade: normaler Text, typisierte Dokumentbefunde, akzeptierter Referenzentwurf, bestätigte Beispiele; Automotive und mindestens ein fachlich passendes Nicht-Automotive-Beispiel. Explizite Quellen haben Vorrang vor Vorlagen.
- Negativ: unbekannte Kodierung/Empfänger bleiben offen; keine Signalnamen aus Gerätestatus erfinden; gleiche Namen in verschiedenen Scopes nicht verschmelzen; kein Gateway als fachlichen Verbraucher verwenden; keine Verkleinerung bestehender Frames durch Signalauswahl.
- Zustand: Projektisolation, fehlende Rechte, veraltete Quelle/Revision, Änderung nach Review, doppelte Operation, Reload/Wiederaufnahme und Fehler/Unavailable; niemals alte Zahlen als aktuellen Erfolg ausgeben.
- Modellqualität: dieselbe unveränderte Originalquelle mit der kleinen freigegebenen LLM prüfen; Ressourcen vorher abstimmen. Modellwechsel darf Quellen- und Prüfgrenzen nicht verändern. Deterministische Übergabeprüfungen und echte Modellqualität getrennt berichten.
- Laufzeit: tatsächliche UI-Schritte und gespeicherte Artefakte statt ausschließlich kontrollierter Antworten; alle erforderlichen Traceseiten und Simulationsbefunde bewerten. SQL nur isoliert über den Projektlauncher.

## Entscheidungspunkte

Noch nicht bekannt sind Originaleingabe und Revision des aktuellen Fehlerfalls sowie die konkrete frühere funktionierende Produktversion. Diese sind zuerst über vorhandene, lesende Quellen zu ermitteln. Nur echte fachliche Widersprüche oder nicht auffindbare notwendige Angaben benötigen eine Nutzerentscheidung; technische Reparaturdetails sind kein Anlass für wiederholte Rückfragen.

## Ausdrücklich nicht durchgeführt

Keine Änderung an Appcode, Tests, Verträgen oder Modellkonfiguration; keine Gegenprobe, Inferenz, Testsuite, Datenbankmutation, Migration, Bereinigung, Build, Neustart, Veröffentlichung oder Produktivübernahme. Dieser Plan vergibt keine PASS-Status für zukünftige Arbeiten.

# Wizard: Funktionen, Nachrichten und Signale bis Schritt 5

Stand: 23.11.2026. Auftrag: historisch analysieren und notwendige Arbeiten dokumentieren, **nicht implementieren**.

## Ergebnis und Nachweisgrenze

Die lokale Quelle enthält nachweisbare Lücken zwischen Geräteerkennung, Funktions-/Kommunikationsentwurf und Schritt-5-Anzeige. Es handelt sich nicht ausschließlich um Modellqualität. Unterschiedliche Projektionen und Filter können vorhandene Informationen auslassen; der normale Textpfad bildet zunächst eine Datenkette pro Gerätekontext.

Geprüfter HEAD: `788814946b333e76d5b0f4cc7e94d7ce6d7a5f5f`. Die betroffenen Implementierungen wurden gelesen; relevante Git-Diffs und vorhandene Berichte wurden verglichen. Datei-Hashes und Arbeitsbaumstatus stehen in `source-evidence.json` und `git-status-before.txt`.

Kein Test, Modellrequest, Build, Neustart, Commit, Push oder Deployment wurde für diesen Analyseauftrag gestartet. Die laufende Produktionsversion wurde nicht mit dem Checkout gleichgesetzt. Im Browser war nur die Startseite zum Projekt `20261123114454084-886cd332` sichtbar. Lesende GETs für Project-Draft und Workflow-Summary endeten in Timeouts. Deshalb liegen weder die aktuelle Eingabe noch der vollständige gespeicherte Wizardentwurf zur fachlichen Gegenüberstellung vor. Ein konkreter produktiver Einzelfehler ist damit noch nicht Ende zu Ende reproduziert.

## Historischer Vergleich

| Stand | Nachweis | Aussage |
|---|---|---|
| 06.10., `47177540` | Git-Suche nach `functional_output_template` im Gerätebaum und nach `signalName` im Parser | Die selektive Funktionsdarstellung und die heuristische Signalerkennung sind bereits an dieser Historienstelle vorhanden. Das belegt nicht, dass sie dort erstmals entwickelt wurden oder dass der damalige Gesamtstand vollständig funktionierte. |
| 22.10., `93bf4e2b` | Diff von `equipment-clustering.ts` | Quellengebundene Controlleraufgaben werden zusätzlich als Funktionen mit zunächst leeren Signallisten aufgenommen. Der bestehende Filter für Signale aus `functional_output_template` bleibt erhalten. Das ist eine Erweiterung, kein Nachweis einer damals entfernten allgemeinen Signalliste. |
| 13.11., vorhandener Bericht | `docs/implementation-workloads/wizard-complete-equipment-ui-20261113/REPORT.md` | Eine Quellenprüfbedingung hatte die gesamte Geräteoberfläche verborgen. Die damalige Korrektur stellte die Oberfläche wieder her. Der Bericht grenzt die Prüfung ausdrücklich von einer vollständigen nativen neu9-Interpretation ab. |
| Unmittelbar vor 18.11.-Änderung | `git show 7b9609ab^:frontend/src/features/agent/ui/agent-chat-core.tsx` | Vor START enthielt Schritt 5 Überschrift, Quellenbelege, Beschreibung und Startsperren; noch keine vollständige Zählübersicht. Die Übersicht nach START war ein anderer Renderzweig. |
| 18.11., `7b9609ab` | Diff von `agent-chat-core.tsx` und `frontend/e2e/support/wizard-intake.ts` | Die Vorstartübersicht wird ergänzt. Sechs Kennzahlen werden ausdrücklich als `–` mit dem Titel „Wird erst nach dem Start ermittelt“ gerendert. Der Test verlangt exakt diese sechs Leeranzeigen. Der Testkommentar nennt die Trennung von Entwurf und Ausführungsnachweis als Absicht. |

Die frühere Formulierung „funktionierende Erkennung wurde durch diesen Commit entfernt“ wäre durch diese Belege nicht gedeckt. Belegt sind eine absichtlich unvollständige neue Vorstartübersicht und ältere, nicht vollständig zusammengeführte Datenpfade. Die vom Nutzer beobachtete frühere funktionierende Version muss anhand ihres konkreten Quellstands und desselben Eingabefalls noch identifiziert werden. Ein pauschaler Rollback ist daraus nicht abzuleiten.

## Befunde

### W5-01 — Entwurfsdaten fehlen in der Vorstartübersicht

**Priorität P1.** `frontend/src/features/agent/ui/agent-chat-core.tsx:4131`: Nicht-Hardware-Kennzahlen werden unabhängig von bereits verfügbaren Entwurfsdaten als `–` dargestellt. `frontend/e2e/support/wizard-intake.ts:10` schützt diese Darstellung. Das ist ein belegter Darstellungsumfang, kein Nachweis fehlender Modellobjekte.

Soll: Vor START erkannte, vorgeschlagene, bestätigte und offene Inhalte mit ihrem Status und ihren Quellen sichtbar machen. Ausführung, Speicherung und Simulation dürfen weiterhin erst nach tatsächlichem Nachweis als erfolgreich erscheinen.

### W5-02 — Funktionsbaum übernimmt nur Teilmengen

**Priorität P1.** `frontend/src/features/agent/lib/equipment-clustering.ts:645`: Funktionen stammen aus `source_scoped_functions`; Signallisten werden aus Ketten mit `functional_output_template` ergänzt. Gewöhnliche Ketten sowie Referenzketten können andere Herkunftskennzeichen tragen. Der Filter berücksichtigt diese nicht allgemein. Quellenfunktionen ohne passende Templatekette erhalten leere Signallisten.

Soll: Alle tatsächlich vorhandenen, fachlich gebundenen Funktionen und ihre Ein-/Ausgänge darstellen; lokale Funktionsabhängigkeiten und transportierte Signale unterscheiden. Keine Bindung aus bloßer Namensähnlichkeit erfinden.

### W5-03 — Normaler Textpfad hat keine vollständige Mehrfacherkennung

**Priorität P1.** `engineering-specification.ts:2290` bildet zunächst eine Kette pro Gerätekontext. `functionName` ab Zeile2024 liefert den ersten passenden Funktionstext oder eine Rollenbezeichnung. `signalName` ab Zeile2038 verwendet Schlüsselwörter und einen Status-Fallback. Die Felder ab Zeile2380 enthalten einen Funktions-, Nachrichten- und Signalnamen pro Ausgangskette.

Das ist keine allgemeine Extraktion sämtlicher explizit aufgeführter Funktionen, Nachrichten und Signale. Spätere Vorlagenergänzungen können zusätzliche Ketten erzeugen; sie beweisen keine vollständige Abdeckung der Originalquelle. Der akzeptierte Referenzpfad besitzt eine eigene strukturierte Projektion und muss getrennt geprüft werden.

Soll: Mehrere explizite Funktionen und Datenelemente vollständig erhalten; unbekannte Details offen lassen. Beispiele und ergänzte Entwurfsannahmen dürfen nicht als erkannte Originalfakten erscheinen.

### W5-04 — Vorschau, Baum und Backend ergänzen unterschiedliche Inhalte

**Priorität P1.** Die Wizardvorschau ruft `extractEngineeringSpecification` mit `preview:true, sourceOnly:true` auf (`agent-chat-core.tsx:1362`). Der Parser gibt gepackte Ketten zurück (`engineering-specification.ts:2447`). Der Baum ergänzt außerhalb des akzeptierten Referenzpfads `addAutomotiveFunctionOutputs` und `completeFunctionalDeviceDesign` (`equipment-clustering.ts:594`). Das Backend erzeugt Funktionen außerdem klassifikationsabhängig und aus Quellenaufgaben (`backend/nis/agent/tools/wizard_generation.py:1485`, `:1590`).

Statisch besteht damit das Risiko unterschiedlicher Mengen und Bindungen zwischen Ansichten und späterer Erzeugung. Ein tatsächlicher Mengenunterschied für das aktuelle Projekt bleibt mangels Entwurfsantwort offen.

Soll: Vorhandene kanonische Entwurfs-/Reviewwege wiederverwenden und eine konsistente Projektion für die Ansichten bereitstellen. Keine zweite Fachpersistenz oder konkurrierende Registry einführen.

### W5-05 — Vorhandene Tests sichern nicht die vollständige fachliche Übergabe

**Priorität P1.** Der Vorstarttest prüft Aufbau, zehn Kennzahlkarten und sechs Leeranzeigen. Der Bericht vom13.11. nennt kontrollierte Antworten und trennt sie vom nativen Qualitätsnachweis. Damit kann eine grüne Oberfläche trotz fehlender oder falsch gebundener Funktionen/Signale bestehen.

Soll: Exakte Quellabdeckung und die Beziehungen bis zur tatsächlichen Schritt-5-Darstellung prüfen, zusätzlich zu bestehenden Rechte-, Revisions-, Quellen- und Startguards.

## Anwendbare Grundlagen

Führend bleiben `AGENTS.md`, `WIZARD_EXECUTION_CONTRACT.md` und `COMMUNICATION_DESIGN_CONTRACT.md`: Projekt-/Quellrevisionen, vorhandene Proposal-/Review-/Apply-Kommandos, serverseitige Rechte, Idempotenz und Konfliktkontrolle, Audit sowie Unknown-/Unavailable-Zustände. Funktion, logisches Interface und physischer Anschluss dürfen nicht vermischt werden; Datenkodierung, Transport und funktionale Timingabnahme bleiben getrennt.

Eine geplante gemeinsame Projektion ist eine regenerierbare Ableitung vorhandener Quellen und Entwürfe. Sie benötigt Quell-/Entwurfsrevision und Parser-/Generatorversion, Invalidierung bei Änderung und zuverlässiges Reload. Neue Migrationen, Modellrollen oder Retrievaldienste sind aus diesem Befund noch nicht erforderlich; ihre Notwendigkeit wäre erst am konkreten Reparaturentwurf zu begründen. Die Analyse bestätigt keine modellunabhängige Funktion oder produktive Abnahme.

## Fortsetzung

Die notwendigen Arbeiten und Abnahmekriterien stehen in `WORKPLAN.md`. Status: **ANALYZED — REPAIRS_NOT_AUTHORIZED_BY_THIS_TURN**. Dokumentationsauftrag erfüllt; fachliche Reparatur und Laufzeitabnahme offen. Bestehende fremde Arbeitsbaumänderungen bleiben erhalten.

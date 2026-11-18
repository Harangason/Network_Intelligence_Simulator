# Wasserleitungsentwurf: bestätigte Angaben vom 12.11.2026

Projekt: `network-project-20261112141128986-823045f3`.
Änderung vorhandener Projektdaten über kanonische HTTP-Dienste; keine Anwendungsänderung oder neue Auslieferung.

| Anforderung | Umsetzung | Nachweis / Grenze |
|---|---|---|
| Sensor an Wasserleitung | Sensor1: bestätigte Zone Wasserleitung / Rohr | Hardware-Version 3 und Projekt-Raumarchitektur |
| Controller an Wand | controller: bestätigte Zone Wand | Hardware-Version 3 und Projekt-Raumarchitektur |
| Aktor im Rohr | Ventil1: bestätigte Zone Wasserleitung / Rohr | Hardware-Version 3; keine vermessenen Abstände behauptet |
| Ventil schließt bei Stromausfall | Nutzeranforderung in Ventil1-Beschreibung gespeichert | Schließmechanismus, Zeit und Wirksamkeitsnachweis offen; keine ausgeführte Fehlerreaktion behauptet |
| Controller- und CAN-FD-Ausfall | Nach ausdrücklicher Nutzerentscheidung offen | Single-Point-of-Failure-Warnung bleibt bestehen; keine Redundanz hinzugefügt |
| Simulationsentwurf | An allen drei Geräten dokumentiert | Geräte-/PHY-Belege bleiben INFO und unbestätigt |

## Prüfung

- Aktualisierte Raumarchitektur: drei bekannte Geräte, keine offenen Orte und keine Zonenkonflikte.
- Kanonischer Projekt-Refresh: drei Routen geprüft, Preflight READY / APPROVED, null Fehler und null Warnungen; zwei Gerätebeleg-Hinweise.
- Neuer Simulationssnapshot `91d9353d-cd35-46fe-8b39-0e2ce5214dc0`, Job `29b0d038d5c2418b9499913a3bbebd30`: COMPLETED, aktuell, Conformance PASS, drei von drei erwarteten Routen ausgewertet, keine fehlgeschlagen oder unausgewertet. Drei Transportsignale; fünf interne Controllersignale weiterhin ausdrücklich ausgeschlossen. 303 Trace-Ereignisse, acht Artefakte.
- Intelligence `fd086de7-6040-4ab3-9d31-e1b8ae94efc4` neu berechnet und aktuell: eine offene Single-Point-of-Failure-Warnung und drei INFO-Einträge zum fehlenden Gerätebeleg. Keine Einbauort-Warnung.
- Normaler Kommunikationslauf; kein Stromausfall- oder funktionaler Sicherheitsnachweis.

## Technische Bindungen und Evidenz

Bestehende Projektidentitäten, versionierte Hardware-PATCHes mit expected_version und Parameter-PATCH mit expected_token verwendet. Bestehende Identitätsfelder und sämtliche übrigen Parameter erhalten. Bestehende Datenbankpersistenz, Audit und Invalidierung verwendet; keine Parallelpersistenz oder Modell-/KI-Generierung. Rechte und Projektscope durch kanonische API; keine Erweiterung von Berechtigungen. Keine Migration oder Anwendungsauslieferung erforderlich. Vorheriger Stand in before.json gesichert; Antworten und nachträglich erneut gelesene Werte in den begleitenden JSON-Dateien. Bereits vorhandene Simulationssnapshots bleiben erhalten.

Keine automatisierten SQL- oder Produktdatenbank-Tests: dies ist die ausdrücklich beauftragte Bearbeitung des echten Entwurfs. Prüfbelege stammen aus den regulären Projekt- und Simulationsdiensten. Nicht geprüft: reale Hardware, Stromausfallreaktion, Controller-/Bus-Ausfallreaktion, normative oder fachliche Safety-Freigabe.

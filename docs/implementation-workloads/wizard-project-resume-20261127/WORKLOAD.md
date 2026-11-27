# Projektgebundene Wizard-Wiederaufnahme

Direkter Nutzerauftrag 27.11.2026: vorgeschlagene dauerhafte Speicherung und Wiedereinstieg umsetzen. Kanonischer Ausgangs-HEAD `761c9942980e82582f9461164d572dd7e8ee7279`. Gemeinsamer Schreibumfang mit Adapterchat ausdrücklich abgestimmt; keine parallele Quellenarbeit dort. Bestehende ai-core-/ai-nis-Anbindung bleibt erhalten; keine eigenen Providerstarts oder Modellwechsel.

| Anforderung / technische Grundlage | Umsetzung / geplanter Nachweis |
| --- | --- |
| Projekt-/Mandantengrenzen, serverseitige Rechte | Bestehende ToolAuthority, READ_MODEL/GENERATE_PROPOSAL und Review-CSRF; Isolation/Verweigerung prüfen |
| Identität und kanonische Persistenz | wizard_intake im bestehenden Conversation-Projektzustand; keine Modell-/Registryduplikate |
| Originalquellen/Revision | Vollständige Formulardaten und Quellen, content SHA256, CAS-Revision und Operations-ID; kein Review/Apply daraus ableiten |
| Konflikte/Idempotenz | Eigene Editorwarteschlange, verlorene Antwort durch Operations-ID abgleichen; konkurrierende Fenster nicht überschreiben |
| Audit/Fehler/Unavailable | Vorhandene Tool-Auditierung; Laden/Speichern sichtbar; fehlgeschlagener Abruf ist kein leeres Projekt |
| Persistenz/Reload/Migration | Server zuerst; vorhandenen lokalen IndexedDB-Entwurf nur bei fehlendem Serverdraft migrieren; neue Sitzung und isolierten Appneustart prüfen |
| Einstieg/Lifecycle | Projektkarte und direkter Projektlink öffnen gespeicherten Wizardschritt; abgeschlossene Ausführung öffnet Modell; kein automatischer neuer Auftrag |
| Quellen- und Modellrechte | Wiederherstellen startet weder Quellenanalyse noch START/Apply; explizites Fortsetzen bleibt notwendig |
| Performance | Nur kleine Metadaten in Galerie/Entry; große Entwürfe nicht in Conversation-Polling duplizieren; gebündelte Autosaves und Flush vor Navigation/Schließen |
| Betrieb/Wiederherstellung | Browsercache bleibt ergänzende Sicherung; SQL nur kanonisch isoliert; keine Fremdcontainer oder Produktion als Testziel |
| KI/Retrieval/Index | Nicht anwendbar auf deterministisches Speichern/Laden; keine Embeddings oder Modellanfragen erforderlich |
| Lieferung | VERSION/CHANGELOG erhöhen, endgültigen Stand prüfen, vollständiger kanonischer Releasegate-PASS und exaktes Image deployen; aktive Funktion nachweisen |

Fehleroriginale in `frontend-01.log`, `backend-01.log/xml` bleiben erhalten. Erste Backendgegenprobe fand SQL-Operatorbindung; Korrektur setzt explizite Klammern um die JSON-Projektion. Erste Frontendgegenprobe fand nicht unterstützte TS-Parameterproperties im nativen Node-Prüfweg und fehlende neue Abhängigkeiten in den bestehenden Source-VM-Tests; Originalassertionen werden erhalten und um passive Wiederaufnahme/Sicherungsgrenzen ergänzt. Kein Gesamt-PASS oder Deployment bisher.

## Lokaler Abschluss und gemeinsame Lieferung

- Vollständige Frontendsuite am letzten UI-Stand: `frontend-final-03.log`, 785 PASS, 0 FAIL/Skip. Die abweichende lokale Sicherung wird vor einem erneuten Serverabruf als bewusste Auswahl festgehalten; der normale Autosave darf diese Auswahl nicht durch einen inzwischen aktualisierten Cache ersetzen.
- Kanonischer isolierter Backendnachlauf: `backend-03.log/xml`, 251 PASS, eine bekannte Pydantic-Feldnamenwarnung, Exit 0. Auswahl: vollständige Dateien `test_wizard_intake.py`, `test_project_gallery.py`, `test_project_draft.py`, `test_wizard_commands.py`, `test_conversation_reads.py`, `test_ai_core_reasoner_endpoint.py`, `test_reference_reasoner.py`, `test_reference_token_budget.py`. Testzeit 876,57 Sekunden. Backendbytes während des Nachlaufs unverändert; spätere reine UI-Korrektur gesondert geprüft.
- Eigener PostgreSQL-Container `nis-test-db-5bc00a837189` nach regulärem Launcherabschluss durch erfolgreiche leere Containerabfrage positiv abwesend. Die beiden früheren Testcontainer ebenfalls regulär entfernt. Keine Produktdatenbank getestet.
- Fehleroriginale einschließlich 4 SQL-FAILs des ersten Laufs und ursprünglicher Frontend-/VM-/Testaufbaufehler bleiben getrennt erhalten. Kein einzelner über alle historischen Läufe vollständig grüner Lauf wird behauptet.
- Neues reales Browser-E2E `frontend/e2e/wizard-persistence.spec.ts`: `@wizard-persistence`, Galerieanlage, Schritt 3, Schließen/Wiederöffnen, Neustart nur des markierten Wegwerfcontainers, frischer Browserkontext, einfacher Projektlink, unveränderte Eingabe/Notizen/Name, kein neuer Auftrag oder Modellobjekt. Noch NICHT ausgeführt; keine Browser-/Releaseabnahme aus Compiler-/Mocktests ableiten.
- Testeingabe ist ausdrücklich neu erstellte Fixture, kein Wiederholungslauf eines nicht verfügbaren historischen Originalauftrags. Aktuelles betroffenes Nutzerprojekt bleibt unverändert.
- Version 1.1.2 samt Changelog vorbereitet. Keine neue Modell-/Tokenizerkonfiguration, kein Build, keine Inferenz und keine Produktübernahme in diesem Quellenabschnitt.
- Der bestehende Adapter-/Lieferchat hat am 27.11. ausdrücklich die alleinige Übernahme des nächsten kanonischen Kandidaten-/Gate-/Original-neu9-/Produktivlaufs bestätigt. Dieser Chat startet daher keinen konkurrierenden Build oder Release. Finale selektive Commit-/Rohhash-/Testübergabe bindet den neuen Umfang; alle früheren Quellen-/PASS-Bindungen bleiben historisch.
- Lieferstatus bis tatsächlichem vollständigem Gate und exakter Übernahme: **IMPLEMENTED_LOCAL_VERIFIED_NOT_DEPLOYED**. Native Modellgegenprobe, vollständige Original-neu9-Abnahme, vollständige gemeinsame Pflichtprüfungen, laufende Imageidentität und Funktion bleiben Nachweise des anschließenden Lieferabschnitts.

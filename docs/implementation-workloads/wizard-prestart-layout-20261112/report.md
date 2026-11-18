# Vollständige Vorstartübersicht produktiv wiederhergestellt

Status: COMPLETED. Das vollständige Release-Gate ist PASS; das exakt geprüfte Image läuft produktiv und meldet ready.

Die Vorstartansicht verwendet wieder die vorhandene vollständige Statusgestaltung: zehn Kennzahlen, Geräteübersicht, fünf Eckdatenfelder, Architekturschema und neun Workflow-Karten. Geplante Geräte stammen aus dem bestehenden Entwurf. Noch nicht erzeugte Ergebnisse bleiben unbekannt (–); alle Fortschrittsanzeigen stehen vor START auf 0 %. Bestehende START-/Review-Handler bleiben unverändert.

Der erste vollständige Gate-Lauf fand eine veraltete kanonische Strukturübersicht. Der unveränderte Generator ergänzte 19 vorhandene Quell-/Test-/Dokumentpfade und aktualisierte ihre Verbraucher. Keine bestehenden Übergänge und keine Testassertion wurden entfernt. Original-FAIL-Receipt und Rohprotokolle bleiben erhalten.

## Nachweise

- Zielgerichtete Strukturprüfungen: 12 bestanden.
- Wiederholtes vollständiges Gate: 725 Frontendtests; 22.916 Backendtests bestanden, 2 übersprungen, 56 Untertests bestanden, 1 bestehende Pydantic-Warnung; alle 122 Browserfälle bestanden; kleine und große unabhängige HTTP-Abnahme bestanden.
- Die echten kleinen und großen Workflows prüfen kanonische Artefakte, Review und Wiederanlauf. Qualifizierte virtuelle Transport-Fixtures sind kein Nachweis realer Hardwarekonformität.
- Produktionskontrolle per CUA im bestehenden Projekt: 10 Kennzahlen, 9 Karten, 10 Fortschrittsanzeigen bei 0; Beschreibung und technische Metadaten sichtbar. Es wurde kein Engineering-Auftrag gestartet.
- Laufendes Image und Quelle stimmen mit dem PASS-Receipt überein; Datenbank, Speicher und Readiness verfügbar. Frontend und Backend zeigen Build 5f67f315602e.

Image: sha256:de23fe56f032569644c87bdee1a8becb92ff239a4ad4367b35f2d6d1b54e2579

Quellstand: 5f67f315602e193e74ea42fac4f68498b57b71dbaea9c3420948f1de53274bbd

PASS-Receipt: backend/test-output/release-gates/delivery-ab9ce8fb12e5/cdda6945d5bc/receipt.json

Rückfallreferenz: production-before.json. Das bisherige Image bleibt erhalten. Vor Ersatz des Produktivcontainers wurde ein verifizierter Runtime-Snapshot mit 50 Dateien erstellt.

Mit ausdrücklicher Nutzerfreigabe wurden zusätzlich die vorhandenen Änderungen an PDF-Abhängigkeit, API-Weiterleitung, Frontend-Startport und Start-/Compose-Skripten gemeinsam geprüft und ausgeliefert.

Die ausdrücklich freigegebene Speicherauslagerung bewahrt 128.808 Nachweisdateien mit SHA-256-Manifest unter F:/CodexOrdner/NIS-Archive/release-gates. Der kanonische Pfad bleibt als Junction erhalten; keine Docker-Images wurden gelöscht. Die bisherigen verschachtelten Archivverknüpfungen sind erhalten. Details: release-evidence-relocation.json und release-evidence-file-manifest.json.

[Lokal](http://127.0.0.1:13500/studio/engineering?assistant=project&project=20261112141128986-823045f3) · [VPN/LAN](http://192.168.178.10:13500/studio/engineering?assistant=project&project=20261112141128986-823045f3)

![Vorstartübersicht im isolierten Prüflauf](prestart-overview-verified.png)

# Changelog

## 1.1.0 – 2026-11-25
- NIS nutzt den EIP-Ollama-Adapter auf Port 11436 fuer Windows und Docker; ein eigener Ollama-Ersatzstart ist gesperrt.
- Erreichbare externe Engineering-Datenbanken benötigen keine lokale Compose-Datei; bei Docker-Betrieb bleibt die Compose-Ursprungsprüfung erhalten.
- Wizard zeigt den aktuellen Entwurf mit Quellenbelegen und offenen Kommunikationsbindungen.

Alle ausgelieferten Änderungen am NIS (Network Simulator). Neueste Version oben.

## 1.0.0 – 2026-11-23
- Versionsnummer in `VERSION` und dieses Änderungsprotokoll eingeführt.
- Starter prüft beim Start GitHub auf eine höhere Version und spielt sie sicher ein (nur bei sauberem Arbeitsordner, per Fast-Forward), danach Auslieferung über `scripts/release-and-deploy.py`. Version und Update-Stand stehen unten im Startfenster.

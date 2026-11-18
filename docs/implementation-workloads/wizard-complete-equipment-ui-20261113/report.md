# Vollständiger Geräte-Wizard auch für neu 9

Stand: 13.11.2026. Produktiv ausgeliefert und geprüft; Build `06d0e5ca475e`.

## Ursache und Änderung

`documentReviewRequired` ersetzte die komplette Geräteansicht durch einen Quellenhinweis. Der Parser ließ zurecht ungeprüfte Geräte offen, die Darstellung versteckte jedoch zusätzlich alle normalen Prüfbereiche. Der Hinweis wird jetzt zusätzlich zur vollständigen Oberfläche gerendert. Funktionen und Systemcluster besitzen explizite leere Zustände. Die vorhandenen Dokument-/Referenzaktionen werden ohne zweite Zustands- oder Servicelogik in Schritt 1 und Schritt 4 verwendet. Doppelte Übernahmeaktionen bei Dokument-Rückfragen wurden vermieden.

| Anforderung | Ergebnis | Nachweis |
|---|---|---|
| Vollständige Oberfläche bei neu 9 | Funktionen, Stückzahlen, Kommunikationssysteme, Systemcluster und Quellenprüfung vorhanden | Zwei Browserfälle mit identischen Originalbytes und neutralem bzw. neu-9-Dateinamen; produktive DOM-/Bildprüfung |
| Funktionen direkt im Geräteumfang klären | Dokumentvorschlag, ausdrückliche Übernahme und Controller-Zuordnung im selben Schritt bedienbar | Typisierter Handoff-Browserfall mit kontrollierter Antwort; kein nativer Modellqualitätsnachweis |
| Ungeprüfte Quelle schützen | Keine erfundenen Teilnehmer/Anschlüsse; keine automatische Inferenz oder START; Startsperre bleibt bestehen | Bisherige negative Assertions erhalten; beide Originalquellen-Fälle bestanden |
| Geprüften Stand liefern | Exakt geprüftes Image aktiv und gesund | PASS receipt und production-verification.json |

## Technische Grundlagen

Kanonisches Projekt, bestehende Quellidentität und Projektgrenzen, Dokument-/Referenzdienste, Review-/Apply-Kommandos, Abbruch-/Retry-Verhalten und Persistenz bleiben führend. Keine neue Identität, Registry, Fachpersistenz oder Berechnungslogik. Keine Änderung an serverseitigen Rechten, Originalquellen, Revisionen, Retrieval, Embeddings, Modellrollen, Migration oder technischer Auslegung. Diese Grundlagen werden im UI weiterverwendet; neue Implementierungen dafür sind bei dieser reinen Darstellungsänderung nicht anwendbar. Offene Quellenbefunde bleiben sichtbar. Vorhandene fremde/uncommittete Änderungen wurden erhalten.

## Prüfung und Lieferung

- Typprüfung bestanden; vollständiger Gate-Frontendlauf: 725 bestanden.
- Isolierte Backend-Suite: 22.916 bestanden, 2 übersprungen, 56 Untertests bestanden. Eine bestehende Pydantic-Warnung.
- 123 Browserfälle bestanden, darunter Original-neu-9-Vorschau, typisierter Inline-Handoff, kleiner neun-stufiger Lauf, bestätigter Großauftrag, Parameter-Rücksprünge, Wiederaufnahme und AMEND.
- Kleine und große HTTP-Abnahme bestanden. Reale isolierte Datenbank und persistierte Modell-/Simulationsartefakte; keine erfundenen erfolgreichen Schreibantworten.
- Erster Gate-Versuch mit System-Python scheiterte vor dem Imagebau an fehlenden Abhängigkeiten. FAIL receipt erhalten. Derselbe vollständige Weg mit Projekt-venv erfolgreich; keine Tests abgeschwächt und kein zusätzliches fehlgeschlagenes Image gebaut.
- Kanonisches `release-and-deploy.py` hat das getestete Image mit PASS receipt ausgeliefert. Runtime-Sicherung von 50 Dateien verifiziert. Keine historischen Images entfernt.

Die Raw-neu-9-Fälle prüfen die vollständige Vorschau, keine autonome native Dokumentinterpretation oder vollständige Erzeugung des ungeprüften Originals. Die separate Großabnahme verwendet ihren bestätigten 50/250/250-Umfang mit ausdrücklich geprüften virtuellen Parametern.

## Produktive UI-Prüfung und Grenze

Projekt `20261113084252187-cbbfed0a`: neuer Build und vollständiger Schritt 4 nachgewiesen, ohne Engineering-START oder Modellübernahme. Beim Neuladen war die zuvor nur im Browser gehaltene Anlage nicht wiederhergestellt. Die im Projekt archivierte originale `neu 9.txt` wurde erneut angehängt (SHA-256 `32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60`, byteidentisch mit der Regression). Das ist keine Änderung oder Abnahme der Dateipersistenz über Reload. Quelle und ausgewählte Branche benötigen weiterhin ihre reguläre Prüfung. Der Entwurf bleibt in Schritt 4 geöffnet.

Das produktive Bild `production-ui.jpg` zeigt den Funktionsbereich und Gerätefelder. Der automatisch unmittelbar nach Navigation entstandene Browser-Screenshot ist kein zusätzlicher Bildbeleg für Schritt 4; maßgeblich sind die expliziten Browser-Assertions und das produktive Bild.

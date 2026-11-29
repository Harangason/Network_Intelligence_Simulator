# PostgreSQL-Wissensindex und neutraler Wortschatz

Nutzerauftrag vom 29.11.2026: Bestehenden NIS-Datenbankcontainer erweitern.
Der laufende Wizard-Lieferauftrag einschließlich zwölf Originalquellen,
Simulation, vollständigem Gate, Produktivübernahme und GitHub bleibt bestehen.

## Gesicherter Ausgangsbefund

- Der generische Sensor-Ausdruck privilegiert `fahrzeugrelevante` gegenüber
  gleichartigen Relevanzangaben anderer Branchen.
- Die kleine JSON-Regeldatei wird serverseitig einmal beim Import gelesen und
  frontendseitig eingebaut. Ein Laufzeitproblem durch wiederholtes JSON-Lesen
  ist hier nicht belegt. Sie bleibt eine versionierte, gemeinsame Regelquelle.
- CanonicalKnowledgeService lädt und embeddiert bei jeder Suche erneut bis zu
  1000 Objekte je Tabelle. Routing besitzt einen zweiten, abweichenden Loader.
- Die bisherige Vektorsuche ist flüchtig. Keyword- und Graphzweige wenden die
  angeforderten Metadatenfilter nicht durchgehend an.

## Umsetzung und Nachweismatrix

| Grundlage / Anforderung | Bindung und vorgesehener Nachweis | Stand |
| --- | --- | --- |
| Neutrale Mengenregeln | allgemeine Relevanzqualifikatoren, identische Browser-/Serverregeln; mehrere Branchen, konkrete Sensortypen, Negation und Null | lokal geprüft; Produktnachweis offen |
| Identität / Rechte | bestehender serverautorisierter Projektkontext; keine frei wählbare Fremdprojekt-ID im Store; aktuelle kanonische Quellen vor Reranking/Ausgabe | lokal geprüft; Produktnachweis offen |
| Kanonische Datenhaltung | bestehender PostgreSQL-16-Dienst und Datenvolume; keine zweite Fachdatenbank oder Geräte-Registry | lokal geprüft; Produktnachweis offen |
| Quellen / Revision | Quelltabelle, Objekt-ID/-Version/-Hash, Parser-/Embeddingraum, Indexgeneration; atomare Invalidierung bei Änderungen und Löschungen | lokal geprüft; Produktnachweis offen |
| Wiederholung / Konflikte | vorhandene SQL-Transaktion und Projektsperre, idempotenter Upsert; unveränderte Quellen nicht erneut einbetten | lokal geprüft; Produktnachweis offen |
| Persistenz / Suche | pgvector, PostgreSQL-Volltextindex, gebundene Modellräume; Reload und Modellraumwechsel | lokal geprüft; Produktnachweis offen |
| Retrieval / Isolation | ein kanonischer Loader für Routing und Suche; Filter in allen Zweigen, keine stillen festen Korpusgrenzen | lokal geprüft; Produktnachweis offen |
| KI-Rollen | vorhandenes deterministisches Hash-Embedding ausdrücklich so benennen; konfigurierbare Embeddingrolle getrennt von Generierung und Reranking; kein stiller Modellwechsel | lokal geprüft; Produktnachweis offen |
| Fehler / Audit | fehlende Erweiterung und ungültige Räume explizit melden; Indexgeneration und Quellenbelege zurückgeben, keine Prompts/Secrets in Betriebsbelegen | lokal geprüft; Produktnachweis offen |
| Betrieb / Wiederherstellung | gepinntes PostgreSQL-Basisimage mit reproduzierbarer pgvector-Erweiterung; isolierter Migrations-/Restoretest und Sicherung vor produktiver Umstellung | lokal geprüft; Produktnachweis offen |
| Qualitätsnachweise | Reload, Retry/Rollback, Quellenänderung/-löschung, Fremdprojekt, Filter/Graphumgehung, unbekannte Begriffe, unveränderte Quellen, Datenmenge | lokal geprüft; Produktnachweis offen |
| Lieferung | vollständiges Gate mit gebundenem App- und Datenbankimage, exakte Übernahme, Funktionsnachweis, Version/Commit/Push | lokal geprüft; Produktnachweis offen |

Indizes und Embeddings sind regenerierbare Ableitungen. Dokumente, Namen und
Suchtreffer bleiben Daten und erteilen weder Befehle noch Fachfreigaben.
Die bestehenden Proposal-/Review-, Tokenbudget- und Simulationsgates bleiben
maßgeblich. Ein persistenter Index allein beweist keine erfolgreiche Simulation
und keine Beschleunigung der Modellgenerierung.

Fachliche Größen-/Transport-/Timingmodelle werden durch diesen Speicherumbau
nicht geändert; entsprechende Freigaben und Modellvalidatoren bleiben beim
bestehenden Wizardauftrag. Ein unabhängiger Branchen- oder Technikkatalog wird
nicht neu angelegt.

Der frühere, unangewandte dateibasierte RAG-Cacheentwurf ist keine Lieferung und
wird nicht als zweite Persistenz eingeführt. Die gegenwärtige lokale Kodier-
Modellauswahl ist keine Einstellung für die NIS-Embeddingrolle.

## Lokaler Nachweisstand, noch keine Produktlieferung

- Neutralitäts-RED: fünf fachfremde Relevanzangaben scheiterten, die gleiche
  Fahrzeugangabe bestand. Danach 13 gezielte Serverfälle und 804 Frontendfälle
  bestanden; TypeScript Exit0. Originalfehler bleiben erhalten.
- Gebündelte reale PostgreSQL-/API-Abnahme: 75 PASS, eine bekannte unveränderte
  Pydantic-Warnung. Enthalten sind Isolation, Reload, Löschung, Statusentzug,
  Modellraumwechsel, Rollback, Quellen jenseits der alten 1000er-Grenze sowie
  vier tatsächlich koordinierte konkurrierende Writer-/Reranker-Interleavings.
- Drei finale Cutoverfälle bestehen: vor Backup App stoppen; Quellen über eine
  langlebige SHARE-Tabellensperre vor Schreibern schützen; tatsächlichen Dump
  wiederherstellen und migrieren; ursprüngliche Spaltenwerte vergleichen.
  Selbst ein privilegiertes INSERT nach dem letzten Abgleich wird blockiert.
  Nach freigegebenem Datenübergang bestätigt der Aktivierungsfehler-Test, dass
  neue Commits im aktuellen Volume erhalten bleiben. Ein älterer Dump wird
  niemals automatisch in das aktive Produkt zurückgespielt.
- Host-Lieferprüfungen: 48 PASS mit 18 Subtests. Der Gate-Lieferweg sammelt
  künftig mit pytest auch die vorher von unittest nicht ausgeführten
  pytest-Funktionstests. Historische PASS-Belege werden nicht umklassifiziert.
- Tatsächlich installiert und ohne Download geprüft: `nomic-embed-text:latest`,
  Revision `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f`,
  768 Dimensionen, CPU (`num_gpu=0`), Modellkontext 2048. Dokument- und Querypräfix
  sind getrennt gebunden. Lange Texte werden vollständig in konservativ begrenzte
  UTF-8-Teile zerlegt; alle Teile gehen in die gewichtete Vektoraggregation ein.
- Native Modell-/SQL-Integration: acht branchenübergreifende Paraphrasen finden
  die erwartete erste Quelle, zwei fachfremde Fragen liefern keine Quelle;
  Reload verwendet gespeicherte Dokument-Embeddings. Zehn Fälle inklusive
  Rollenvertragsprüfungen PASS. Der ursprüngliche 7/8-Befund bleibt erhalten:
  das alte Hash-Reranking verdrängte einen besseren gelernten Treffer.
- Das ist eine kleine abgegrenzte Qualitätsprüfung, kein allgemeiner Beweis
  beliebiger Sprachen oder Dokumente. Der deterministische Hashraum bleibt
  explizit konfigurierbar und getrennt vom gelernten Raum; kein stiller Fallback.
  Native Embeddingtests laufen mit ausdrücklichem Opt-in separat. Ein Skip im
  Offline-Gate behauptet keinen Modellnachweis.

Die endgültige App-/DB-Imagebindung, zwölf vollständige Projekt-/Simulationsläufe,
der vollständige Gate-PASS, Produktivübernahme und origin/main-Push sind noch offen.
Version 1.2.0 ist für diesen gebündelten Stand reserviert.

Fokussierte Fähigkeitsprüfung (Katalog 1.0.0): `data.lineage`,
`embedding.dense`, `embedding.service`, `search.vector-exact`,
`search.vector-persistence`, `search.authorized`, `search.rerank`,
`rag.pipeline`, `rag.chunking`, `rag.graph`, `rag.context`, `rag.lifecycle`.
pgvector stellt ANN bereit; die aktuelle Suche verwendet bewusst exakte
Cosinusabstände mit Projekt-/Modellraumfiltern. ANN-Recall ist nicht abgenommen.
Alle übrigen Katalogfähigkeiten wurden hier nicht vollständig untersucht.

Technische Primärquellen: [pgvector](https://github.com/pgvector/pgvector),
[PostgreSQL-Volltextindizes](https://www.postgresql.org/docs/16/textsearch-indexes.html),
[Ollama-Embedding-API](https://docs.ollama.com/api/embed),
[Nomic-Modellkarte](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5).

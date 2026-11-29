# PostgreSQL-Wissensindex und neutraler Wortschatz

Nutzerauftrag vom 29.11.2026: Bestehenden NIS-Datenbankcontainer erweitern.
Der laufende Wizard-Lieferauftrag einschlieÃŸlich zwÃ¶lf Originalquellen,
Simulation, vollstÃ¤ndigem Gate, ProduktivÃ¼bernahme und GitHub bleibt bestehen.

## Gesicherter Ausgangsbefund

- Der generische Sensor-Ausdruck privilegiert `fahrzeugrelevante` gegenÃ¼ber
  gleichartigen Relevanzangaben anderer Branchen.
- Die kleine JSON-Regeldatei wird serverseitig einmal beim Import gelesen und
  frontendseitig eingebaut. Ein Laufzeitproblem durch wiederholtes JSON-Lesen
  ist hier nicht belegt. Sie bleibt eine versionierte, gemeinsame Regelquelle.
- CanonicalKnowledgeService lÃ¤dt und embeddiert bei jeder Suche erneut bis zu
  1000 Objekte je Tabelle. Routing besitzt einen zweiten, abweichenden Loader.
- Die bisherige Vektorsuche ist flÃ¼chtig. Keyword- und Graphzweige wenden die
  angeforderten Metadatenfilter nicht durchgehend an.

## Umsetzung und Nachweismatrix

| Grundlage / Anforderung | Bindung und vorgesehener Nachweis | Stand |
| --- | --- | --- |
| Neutrale Mengenregeln | allgemeine Relevanzqualifikatoren, identische Browser-/Serverregeln; mehrere Branchen, konkrete Sensortypen, Negation und Null | lokal geprüft; Produktnachweis offen |
| IdentitÃ¤t / Rechte | bestehender serverautorisierter Projektkontext; keine frei wÃ¤hlbare Fremdprojekt-ID im Store; aktuelle kanonische Quellen vor Reranking/Ausgabe | lokal geprüft; Produktnachweis offen |
| Kanonische Datenhaltung | bestehender PostgreSQL-16-Dienst und Datenvolume; keine zweite Fachdatenbank oder GerÃ¤te-Registry | lokal geprüft; Produktnachweis offen |
| Quellen / Revision | Quelltabelle, Objekt-ID/-Version/-Hash, Parser-/Embeddingraum, Indexgeneration; atomare Invalidierung bei Ã„nderungen und LÃ¶schungen | lokal geprüft; Produktnachweis offen |
| Wiederholung / Konflikte | vorhandene SQL-Transaktion und Projektsperre, idempotenter Upsert; unverÃ¤nderte Quellen nicht erneut einbetten | lokal geprüft; Produktnachweis offen |
| Persistenz / Suche | pgvector, PostgreSQL-Volltextindex, gebundene ModellrÃ¤ume; Reload und Modellraumwechsel | lokal geprüft; Produktnachweis offen |
| Retrieval / Isolation | ein kanonischer Loader fÃ¼r Routing und Suche; Filter in allen Zweigen, keine stillen festen Korpusgrenzen | lokal geprüft; Produktnachweis offen |
| KI-Rollen | vorhandenes deterministisches Hash-Embedding ausdrÃ¼cklich so benennen; konfigurierbare Embeddingrolle getrennt von Generierung und Reranking; kein stiller Modellwechsel | lokal geprüft; Produktnachweis offen |
| Fehler / Audit | fehlende Erweiterung und ungÃ¼ltige RÃ¤ume explizit melden; Indexgeneration und Quellenbelege zurÃ¼ckgeben, keine Prompts/Secrets in Betriebsbelegen | lokal geprüft; Produktnachweis offen |
| Betrieb / Wiederherstellung | gepinntes PostgreSQL-Basisimage mit reproduzierbarer pgvector-Erweiterung; isolierter Migrations-/Restoretest und Sicherung vor produktiver Umstellung | lokal geprüft; Produktnachweis offen |
| QualitÃ¤tsnachweise | Reload, Retry/Rollback, QuellenÃ¤nderung/-lÃ¶schung, Fremdprojekt, Filter/Graphumgehung, unbekannte Begriffe, unverÃ¤nderte Quellen, Datenmenge | lokal geprüft; Produktnachweis offen |
| Lieferung | vollstÃ¤ndiges Gate mit gebundenem App- und Datenbankimage, exakte Ãœbernahme, Funktionsnachweis, Version/Commit/Push | lokal geprüft; Produktnachweis offen |

Indizes und Embeddings sind regenerierbare Ableitungen. Dokumente, Namen und
Suchtreffer bleiben Daten und erteilen weder Befehle noch Fachfreigaben.
Die bestehenden Proposal-/Review-, Tokenbudget- und Simulationsgates bleiben
maÃŸgeblich. Ein persistenter Index allein beweist keine erfolgreiche Simulation
und keine Beschleunigung der Modellgenerierung.

Fachliche GrÃ¶ÃŸen-/Transport-/Timingmodelle werden durch diesen Speicherumbau
nicht geÃ¤ndert; entsprechende Freigaben und Modellvalidatoren bleiben beim
bestehenden Wizardauftrag. Ein unabhÃ¤ngiger Branchen- oder Technikkatalog wird
nicht neu angelegt.

Der frÃ¼here, unangewandte dateibasierte RAG-Cacheentwurf ist keine Lieferung und
wird nicht als zweite Persistenz eingefÃ¼hrt. Die gegenwÃ¤rtige lokale Kodier-
Modellauswahl ist keine Einstellung fÃ¼r die NIS-Embeddingrolle.

## Lokaler Nachweisstand, noch keine Produktlieferung

- NeutralitÃ¤ts-RED: fÃ¼nf fachfremde Relevanzangaben scheiterten, die gleiche
  Fahrzeugangabe bestand. Danach 13 gezielte ServerfÃ¤lle und 804 FrontendfÃ¤lle
  bestanden; TypeScript Exit0. Originalfehler bleiben erhalten.
- GebÃ¼ndelte reale PostgreSQL-/API-Abnahme: 75 PASS, eine bekannte unverÃ¤nderte
  Pydantic-Warnung. Enthalten sind Isolation, Reload, LÃ¶schung, Statusentzug,
  Modellraumwechsel, Rollback, Quellen jenseits der alten 1000er-Grenze sowie
  vier tatsÃ¤chlich koordinierte konkurrierende Writer-/Reranker-Interleavings.
- Drei finale CutoverfÃ¤lle bestehen: vor Backup App stoppen; Quellen Ã¼ber eine
  langlebige SHARE-Tabellensperre vor Schreibern schÃ¼tzen; tatsÃ¤chlichen Dump
  wiederherstellen und migrieren; ursprÃ¼ngliche Spaltenwerte vergleichen.
  Selbst ein privilegiertes INSERT nach dem letzten Abgleich wird blockiert.
  Nach freigegebenem DatenÃ¼bergang bestÃ¤tigt der Aktivierungsfehler-Test, dass
  neue Commits im aktuellen Volume erhalten bleiben. Ein Ã¤lterer Dump wird
  niemals automatisch in das aktive Produkt zurÃ¼ckgespielt.
- Host-LieferprÃ¼fungen: 48 PASS mit 18 Subtests. Der Gate-Lieferweg sammelt
  kÃ¼nftig mit pytest auch die vorher von unittest nicht ausgefÃ¼hrten
  pytest-Funktionstests. Historische PASS-Belege werden nicht umklassifiziert.
- TatsÃ¤chlich installiert und ohne Download geprÃ¼ft: `nomic-embed-text:latest`,
  Revision `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f`,
  768 Dimensionen, CPU (`num_gpu=0`), Modellkontext 2048. Dokument- und QueryprÃ¤fix
  sind getrennt gebunden. Lange Texte werden vollstÃ¤ndig in konservativ begrenzte
  UTF-8-Teile zerlegt; alle Teile gehen in die gewichtete Vektoraggregation ein.
- Native Modell-/SQL-Integration: acht branchenÃ¼bergreifende Paraphrasen finden
  die erwartete erste Quelle, zwei fachfremde Fragen liefern keine Quelle;
  Reload verwendet gespeicherte Dokument-Embeddings. Zehn FÃ¤lle inklusive
  RollenvertragsprÃ¼fungen PASS. Der ursprÃ¼ngliche 7/8-Befund bleibt erhalten:
  das alte Hash-Reranking verdrÃ¤ngte einen besseren gelernten Treffer.
- Das ist eine kleine abgegrenzte QualitÃ¤tsprÃ¼fung, kein allgemeiner Beweis
  beliebiger Sprachen oder Dokumente. Der deterministische Hashraum bleibt
  explizit konfigurierbar und getrennt vom gelernten Raum; kein stiller Fallback.
  Native Embeddingtests laufen mit ausdrÃ¼cklichem Opt-in separat. Ein Skip im
  Offline-Gate behauptet keinen Modellnachweis.

Die endgÃ¼ltige App-/DB-Imagebindung, zwÃ¶lf vollstÃ¤ndige Projekt-/SimulationslÃ¤ufe,
der vollstÃ¤ndige Gate-PASS, ProduktivÃ¼bernahme und origin/main-Push sind noch offen.
Version 1.2.0 ist fÃ¼r diesen gebÃ¼ndelten Stand reserviert.

Fokussierte FÃ¤higkeitsprÃ¼fung (Katalog 1.0.0): `data.lineage`,
`embedding.dense`, `embedding.service`, `search.vector-exact`,
`search.vector-persistence`, `search.authorized`, `search.rerank`,
`rag.pipeline`, `rag.chunking`, `rag.graph`, `rag.context`, `rag.lifecycle`.
pgvector stellt ANN bereit; die aktuelle Suche verwendet bewusst exakte
CosinusabstÃ¤nde mit Projekt-/Modellraumfiltern. ANN-Recall ist nicht abgenommen.
Alle Ã¼brigen KatalogfÃ¤higkeiten wurden hier nicht vollstÃ¤ndig untersucht.

Technische PrimÃ¤rquellen: [pgvector](https://github.com/pgvector/pgvector),
[PostgreSQL-Volltextindizes](https://www.postgresql.org/docs/16/textsearch-indexes.html),
[Ollama-Embedding-API](https://docs.ollama.com/api/embed),
[Nomic-Modellkarte](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5).

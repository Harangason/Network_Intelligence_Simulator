# PostgreSQL-Wissensindex und neutraler Wortschatz

Nutzerauftrag vom 29.11.2026: Bestehenden NIS-Datenbankcontainer erweitern.
Der laufende Wizard-Lieferauftrag einschlieÃƒÅ¸lich zwÃƒÂ¶lf Originalquellen,
Simulation, vollstÃƒÂ¤ndigem Gate, ProduktivÃƒÂ¼bernahme und GitHub bleibt bestehen.

## Gesicherter Ausgangsbefund

- Der generische Sensor-Ausdruck privilegiert `fahrzeugrelevante` gegenÃƒÂ¼ber
  gleichartigen Relevanzangaben anderer Branchen.
- Die kleine JSON-Regeldatei wird serverseitig einmal beim Import gelesen und
  frontendseitig eingebaut. Ein Laufzeitproblem durch wiederholtes JSON-Lesen
  ist hier nicht belegt. Sie bleibt eine versionierte, gemeinsame Regelquelle.
- CanonicalKnowledgeService lÃƒÂ¤dt und embeddiert bei jeder Suche erneut bis zu
  1000 Objekte je Tabelle. Routing besitzt einen zweiten, abweichenden Loader.
- Die bisherige Vektorsuche ist flÃƒÂ¼chtig. Keyword- und Graphzweige wenden die
  angeforderten Metadatenfilter nicht durchgehend an.

## Umsetzung und Nachweismatrix

| Grundlage / Anforderung | Bindung und vorgesehener Nachweis | Stand |
| --- | --- | --- |
| Neutrale Mengenregeln | allgemeine Relevanzqualifikatoren, identische Browser-/Serverregeln; mehrere Branchen, konkrete Sensortypen, Negation und Null | lokal geprÃ¼ft; Produktnachweis offen |
| IdentitÃƒÂ¤t / Rechte | bestehender serverautorisierter Projektkontext; keine frei wÃƒÂ¤hlbare Fremdprojekt-ID im Store; aktuelle kanonische Quellen vor Reranking/Ausgabe | lokal geprÃ¼ft; Produktnachweis offen |
| Kanonische Datenhaltung | bestehender PostgreSQL-16-Dienst und Datenvolume; keine zweite Fachdatenbank oder GerÃƒÂ¤te-Registry | lokal geprÃ¼ft; Produktnachweis offen |
| Quellen / Revision | Quelltabelle, Objekt-ID/-Version/-Hash, Parser-/Embeddingraum, Indexgeneration; atomare Invalidierung bei Ãƒâ€žnderungen und LÃƒÂ¶schungen | lokal geprÃ¼ft; Produktnachweis offen |
| Wiederholung / Konflikte | vorhandene SQL-Transaktion und Projektsperre, idempotenter Upsert; unverÃƒÂ¤nderte Quellen nicht erneut einbetten | lokal geprÃ¼ft; Produktnachweis offen |
| Persistenz / Suche | pgvector, PostgreSQL-Volltextindex, gebundene ModellrÃƒÂ¤ume; Reload und Modellraumwechsel | lokal geprÃ¼ft; Produktnachweis offen |
| Retrieval / Isolation | ein kanonischer Loader fÃƒÂ¼r Routing und Suche; Filter in allen Zweigen, keine stillen festen Korpusgrenzen | lokal geprÃ¼ft; Produktnachweis offen |
| KI-Rollen | vorhandenes deterministisches Hash-Embedding ausdrÃƒÂ¼cklich so benennen; konfigurierbare Embeddingrolle getrennt von Generierung und Reranking; kein stiller Modellwechsel | lokal geprÃ¼ft; Produktnachweis offen |
| Fehler / Audit | fehlende Erweiterung und ungÃƒÂ¼ltige RÃƒÂ¤ume explizit melden; Indexgeneration und Quellenbelege zurÃƒÂ¼ckgeben, keine Prompts/Secrets in Betriebsbelegen | lokal geprÃ¼ft; Produktnachweis offen |
| Betrieb / Wiederherstellung | gepinntes PostgreSQL-Basisimage mit reproduzierbarer pgvector-Erweiterung; isolierter Migrations-/Restoretest und Sicherung vor produktiver Umstellung | lokal geprÃ¼ft; Produktnachweis offen |
| QualitÃƒÂ¤tsnachweise | Reload, Retry/Rollback, QuellenÃƒÂ¤nderung/-lÃƒÂ¶schung, Fremdprojekt, Filter/Graphumgehung, unbekannte Begriffe, unverÃƒÂ¤nderte Quellen, Datenmenge | lokal geprÃ¼ft; Produktnachweis offen |
| Lieferung | vollstÃƒÂ¤ndiges Gate mit gebundenem App- und Datenbankimage, exakte ÃƒÅ“bernahme, Funktionsnachweis, Version/Commit/Push | lokal geprÃ¼ft; Produktnachweis offen |

Indizes und Embeddings sind regenerierbare Ableitungen. Dokumente, Namen und
Suchtreffer bleiben Daten und erteilen weder Befehle noch Fachfreigaben.
Die bestehenden Proposal-/Review-, Tokenbudget- und Simulationsgates bleiben
maÃƒÅ¸geblich. Ein persistenter Index allein beweist keine erfolgreiche Simulation
und keine Beschleunigung der Modellgenerierung.

Fachliche GrÃƒÂ¶ÃƒÅ¸en-/Transport-/Timingmodelle werden durch diesen Speicherumbau
nicht geÃƒÂ¤ndert; entsprechende Freigaben und Modellvalidatoren bleiben beim
bestehenden Wizardauftrag. Ein unabhÃƒÂ¤ngiger Branchen- oder Technikkatalog wird
nicht neu angelegt.

Der frÃƒÂ¼here, unangewandte dateibasierte RAG-Cacheentwurf ist keine Lieferung und
wird nicht als zweite Persistenz eingefÃƒÂ¼hrt. Die gegenwÃƒÂ¤rtige lokale Kodier-
Modellauswahl ist keine Einstellung fÃƒÂ¼r die NIS-Embeddingrolle.

## Lokaler Nachweisstand, noch keine Produktlieferung

- NeutralitÃƒÂ¤ts-RED: fÃƒÂ¼nf fachfremde Relevanzangaben scheiterten, die gleiche
  Fahrzeugangabe bestand. Danach 13 gezielte ServerfÃƒÂ¤lle und 804 FrontendfÃƒÂ¤lle
  bestanden; TypeScript Exit0. Originalfehler bleiben erhalten.
- GebÃƒÂ¼ndelte reale PostgreSQL-/API-Abnahme: 75 PASS, eine bekannte unverÃƒÂ¤nderte
  Pydantic-Warnung. Enthalten sind Isolation, Reload, LÃƒÂ¶schung, Statusentzug,
  Modellraumwechsel, Rollback, Quellen jenseits der alten 1000er-Grenze sowie
  vier tatsÃƒÂ¤chlich koordinierte konkurrierende Writer-/Reranker-Interleavings.
- Drei finale CutoverfÃƒÂ¤lle bestehen: vor Backup App stoppen; Quellen ÃƒÂ¼ber eine
  langlebige SHARE-Tabellensperre vor Schreibern schÃƒÂ¼tzen; tatsÃƒÂ¤chlichen Dump
  wiederherstellen und migrieren; ursprÃƒÂ¼ngliche Spaltenwerte vergleichen.
  Selbst ein privilegiertes INSERT nach dem letzten Abgleich wird blockiert.
  Nach freigegebenem DatenÃƒÂ¼bergang bestÃƒÂ¤tigt der Aktivierungsfehler-Test, dass
  neue Commits im aktuellen Volume erhalten bleiben. Ein ÃƒÂ¤lterer Dump wird
  niemals automatisch in das aktive Produkt zurÃƒÂ¼ckgespielt.
- Host-LieferprÃƒÂ¼fungen: 48 PASS mit 18 Subtests. Der Gate-Lieferweg sammelt
  kÃƒÂ¼nftig mit pytest auch die vorher von unittest nicht ausgefÃƒÂ¼hrten
  pytest-Funktionstests. Historische PASS-Belege werden nicht umklassifiziert.
- TatsÃƒÂ¤chlich installiert und ohne Download geprÃƒÂ¼ft: `nomic-embed-text:latest`,
  Revision `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f`,
  768 Dimensionen, CPU (`num_gpu=0`), Modellkontext 2048. Dokument- und QueryprÃƒÂ¤fix
  sind getrennt gebunden. Lange Texte werden vollstÃƒÂ¤ndig in konservativ begrenzte
  UTF-8-Teile zerlegt; alle Teile gehen in die gewichtete Vektoraggregation ein.
- Native Modell-/SQL-Integration: acht branchenÃƒÂ¼bergreifende Paraphrasen finden
  die erwartete erste Quelle, zwei fachfremde Fragen liefern keine Quelle;
  Reload verwendet gespeicherte Dokument-Embeddings. Zehn FÃƒÂ¤lle inklusive
  RollenvertragsprÃƒÂ¼fungen PASS. Der ursprÃƒÂ¼ngliche 7/8-Befund bleibt erhalten:
  das alte Hash-Reranking verdrÃƒÂ¤ngte einen besseren gelernten Treffer.
- Das ist eine kleine abgegrenzte QualitÃƒÂ¤tsprÃƒÂ¼fung, kein allgemeiner Beweis
  beliebiger Sprachen oder Dokumente. Der deterministische Hashraum bleibt
  explizit konfigurierbar und getrennt vom gelernten Raum; kein stiller Fallback.
  Native Embeddingtests laufen mit ausdrÃƒÂ¼cklichem Opt-in separat. Ein Skip im
  Offline-Gate behauptet keinen Modellnachweis.

Die endgÃƒÂ¼ltige App-/DB-Imagebindung, zwÃƒÂ¶lf vollstÃƒÂ¤ndige Projekt-/SimulationslÃƒÂ¤ufe,
der vollstÃƒÂ¤ndige Gate-PASS, ProduktivÃƒÂ¼bernahme und origin/main-Push sind noch offen.
Version 1.2.0 ist fÃƒÂ¼r diesen gebÃƒÂ¼ndelten Stand reserviert.

Fokussierte FÃƒÂ¤higkeitsprÃƒÂ¼fung (Katalog 1.0.0): `data.lineage`,
`embedding.dense`, `embedding.service`, `search.vector-exact`,
`search.vector-persistence`, `search.authorized`, `search.rerank`,
`rag.pipeline`, `rag.chunking`, `rag.graph`, `rag.context`, `rag.lifecycle`.
pgvector stellt ANN bereit; die aktuelle Suche verwendet bewusst exakte
CosinusabstÃƒÂ¤nde mit Projekt-/Modellraumfiltern. ANN-Recall ist nicht abgenommen.
Alle ÃƒÂ¼brigen KatalogfÃƒÂ¤higkeiten wurden hier nicht vollstÃƒÂ¤ndig untersucht.

Technische PrimÃƒÂ¤rquellen: [pgvector](https://github.com/pgvector/pgvector),
[PostgreSQL-Volltextindizes](https://www.postgresql.org/docs/16/textsearch-indexes.html),
[Ollama-Embedding-API](https://docs.ollama.com/api/embed),
[Nomic-Modellkarte](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5).

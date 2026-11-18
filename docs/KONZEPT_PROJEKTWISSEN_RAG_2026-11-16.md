# Konzept: Projektübergreifendes Wissen (RAG) für NetworkIS

Stand: 2026-11-16 · Status: Entwurf zur Entscheidung · Basis: Codeanalyse des Projekts

## 1. Ziel

Beim Anlegen eines Projekts soll NIS nicht jedes Mal alles neu generieren, sondern auf bereits geprüftes Wissen zurückgreifen: Geräte, Funktionen, Nachrichten, Signale, Routing und Controller-Zuordnungen aus früheren, freigegebenen Projekten.

Grundregel bleibt: **Wissen ist Vorschlag, keine Freigabe.** Ein Treffer aus einem alten Projekt setzt im neuen Projekt nichts auf `approved`. Das entspricht dem bestehenden Vertrag in `docs/agent_core/08_RAG_GRAPH_CONTEXT.md`.

## 2. Ist-Stand (aus dem Code)

| Baustein | Fundstelle | Zustand |
|---|---|---|
| Hybrid-Retrieval (Vektor, Stichwort, Metadaten, Graph) | `backend/nis/knowledge/retrieval.py`, `stores.py` | Vorhanden. Stores liegen im Speicher (`LocalVectorStore`, `LocalGraphStore`). |
| Index-Aufbau | `engineering/knowledge.py`, `engineering/routing/retrieval.py` | Pro Anfrage neu aus den Tabellen des **aktuellen Projekts** (je Tabelle höchstens 500 bis 1000 Zeilen). |
| Embedding | `knowledge/transformers.py` | `local-hashed-engineering-embedding-v3`: deterministischer Hash über Begriffe, 256 Dimensionen. Kein gelerntes Modell. |
| Austauschpunkt für Embeddings | `knowledge/ai_gateway.py` (`_provider("embedding")`), `TransformerService` | Vorhanden. Ein anderes Embedding-Modell lässt sich ohne Änderung der Fachlogik einhängen. |
| Erfahrung aus geprüften Vorschlägen | `engineering/requirements/generation_experience.py` | Projektübergreifend, letzte 1000 Zeilen aus `engineering_ai_proposals`, nur menschlich geprüft, rein beratend. Als Agent-Werkzeug `inspect_generation_experience`. |
| Gelernte Controller-Zuordnung | `engineering/assignment_learning.py` | Projektübergreifend, bis 500 Projekte, aus Wizard-Korrekturen. |
| Agent-Kontext (`ContextBuilder`) | `agent/context/context_builder.py`, `engineering/workloads/service.py` | `rag_provider` und `graph_provider` werden dort nicht übergeben. Der RAG-Abschnitt bleibt leer. |
| Datenbank | `docker-compose.networkis.yml` | `postgres:16-alpine`, ohne pgvector. |
| LLM | Ollama `llama3.1:8b`, optional OpenAI/NVIDIA | Kein eigenes Training. LoRA/Fine-Tuning stehen nur als spätere Option in `docs/ai_training/15_LLM_ADAPTATION.md`. |

**Lücke:** Es gibt kein dauerhaftes, projektübergreifendes Wissen. Was ein Projekt gelernt hat, steht dem nächsten nur über die beiden schmalen Erfahrungsdienste (Vorschläge, Controller-Zuordnung) zur Verfügung.

## 3. Zielbild

```
Freigegebene Objekte (alle Projekte)
        │  Nachtrag nach Freigabe (Ereignis) + Backfill
        ▼
  Wissensdokumente  ──►  Embedding (Ollama)  ──►  Postgres (Vektorspalte)
        ▲                                              │
        │                                              ▼
  Projekt anlegen / Wizard / Agent  ◄──  Retrieval: Stichwort + Vektor + Graph + Freigabegewicht
        │
        ▼
  Vorschlagsliste "Aus früheren Projekten" ──► Mensch prüft ──► erst dann Übernahme
```

Wiederverwendet wird, was bereits da ist: `KnowledgeDocument`, `HybridRetrievalService`, Freigabegewichte (`APPROVAL_WEIGHTS`), `TransformerService`. Neu sind nur Persistenz, ein echtes Embedding und die Anbindung an Wizard und Agent.

## 4. Bausteine

### 4.1 Dauerhafter Wissensspeicher
- Neue Tabelle `knowledge_documents` (Schema in `infrastructure/persistence/schema.py`, Stil wie die übrigen `CREATE TABLE IF NOT EXISTS`).
- Felder: `id`, `source_project_id`, `object_type`, `object_id`, `text`, `domain`, `technology`, `version`, `approval_state`, `knowledge_level`, `embedding`, `embedding_model`, `content_sha256`, `created_at`, `modified_at`.
- Eindeutig über (`source_project_id`, `object_type`, `object_id`, `version`). Änderung nur, wenn `content_sha256` abweicht.
- Gelöschte Projekte (`engineering_deleted_projects`) müssen ihre Wissensdokumente verlieren oder als ausgeschlossen markieren.

### 4.2 Vektorspeicherung
Gängige Lösung bei vorhandenem Postgres ist **pgvector** (HNSW-Index). Eigene Vektordatenbanken (Qdrant, Weaviate, Milvus; daneben Chroma, LanceDB, FAISS) lohnen sich bei sehr großen Mengen, hoher Abfragelast oder verteiltem Betrieb.

| Option | Vorteil | Nachteil |
|---|---|---|
| pgvector in Postgres | Eine Datenbank, Transaktionen, Backup und Rechte aus einem Guss, gefilterte Suche in einer Abfrage, Mandantentrennung per Row-Level Security möglich | Index sollte im Arbeitsspeicher liegen; Skalierung vor allem nach oben; `postgres:16-alpine` enthält pgvector nicht, Image-Wechsel nötig |
| Eigene Vektordatenbank (z. B. Qdrant) | Sharding, Quantisierung, hohe Last | Zweites System zu betreiben und zu sichern, Trennung der Mandanten im Anwendungscode oder in deren Rechteverwaltung |

**Entscheidung (Vorschlag):** pgvector als Standard, hinter der bestehenden Schnittstelle `VectorStore` (`PgVectorStore`). Ein `QdrantStore` bleibt als späterer Austausch möglich. Postgres bleibt Quelle der Wahrheit, der Vektorindex ist daraus jederzeit neu aufbaubar (Abgleich über `content_sha256`).

**Vor dem Image-Wechsel prüfen:** Der Wechsel von Alpine auf ein Debian-basiertes pgvector-Image kann Sortierregeln (Collation) verändern. Deshalb Umstieg per Dump und Restore an einer Kopie testen, nicht durch Tausch des Images auf dem vorhandenen Datenvolumen.

### 4.2a Größenabschätzung
Angaben des Projektinhabers für zwei bis drei Jahre: etwa 100.000 Signale, 5.000 Steuergeräte, dazu Nachrichten, Anforderungen, Testfälle und weitere Objekte. EIP (30+ Hauptfunktionen, Zugriff über MRASCORE auf eine Datenbank) erzeugt Datenmengen, die sich noch nicht abschätzen lassen.

Grobe Rechnung (Annahme, bitte mit echten Daten prüfen): Je Firma 0,3 bis 1 Million Wissensdokumente.
- 1 Million Vektoren à 1024 Dimensionen (4 Byte je Wert) ≈ 4 GB roh, mit HNSW-Index grob 6 GB.
- Bei 768 Dimensionen etwa 3 GB roh.
- Das liegt gut im Bereich von pgvector auf einem normalen Server.
- Erst bei zweistelligen Millionen Vektoren in **einem** Index (zum Beispiel alle Firmen gemeinsam) wird eine eigene Vektordatenbank ernsthaft zu prüfen.

Die Aufteilung nach Mandant (siehe 4.2b) hält jeden einzelnen Index klein. Das ist genau der Bereich, in dem pgvector gut arbeitet.

### 4.2b Betriebsmodell: Core mit globalem Wissen, Firmenwissen getrennt
Vorgabe des Projektinhabers: Der Core läuft auf einem Server und hält das **generelle** Wissen. Das **spezifische** Wissen liegt in Projektordnern oder später in eigenen Datenbanken. Wissen darf nicht zwischen Unternehmen wandern.

| Ebene | Ort | Inhalt | Lesen |
|---|---|---|---|
| Global | Core-Datenbank | Kuratiertes, firmenneutrales Fachwissen: Bustechnologien, Gerätekategorien, Signal- und Nachrichtenmuster, Begriffswelt, Regeln | Alle Firmen |
| Mandant | Eigene Datenbank (oder eigenes Schema) je Firma, anfangs Projektordner | Projekte, Geräte, Signale, Anforderungen, Testfälle, Entscheidungen | Nur diese Firma |
| Projekt | Im Mandantenspeicher, Kennung `project_id` | Arbeitsstand | Projekt, nach Freigabe der Mandant |

Abfrage: Der Wissensdienst fragt **Global** und den **eigenen Mandanten** getrennt ab und führt die Treffer zusammen. Jeder Treffer trägt seine Ebene. Der Core erhält **keine** Mandantendaten. Eine Abfrage kann niemals in den Speicher einer anderen Firma greifen, weil sie nur die Verbindung des eigenen Mandanten kennt.

Absicherung:
- Eigene Datenbank je Mandant ist die stärkste Trennung. Innerhalb eines gemeinsamen Speichers zusätzlich `tenant_id` an jeder Zeile und Row-Level Security.
- Embeddings und Texte werden gleich behandelt, weil Vektoren Rückschlüsse auf den Text erlauben.
- Aufstieg von Mandantenwissen in die globale Ebene nur ausdrücklich, mit Freigabe und nach Anonymisierung (Firmen-, Projekt- und Gerätenamen, IDs und Quellzitate entfernen). Nie automatisch.
- Embedding lokal über Ollama, damit keine Firmentexte an externe Dienste gehen.
- Bestehende Erfahrungsdienste (`generation_experience`, `assignment_learning`) lesen heute über alle Projekte hinweg ohne Mandantentrennung. Sie müssen auf denselben Mandantenkontext umgestellt werden.

### 4.2c Zusammenspiel mit EIP (Befund aus `I:\engineering-intelligence-platform`)

**Was EIP bereits hat**
- **Aufbau:** Next.js-Oberfläche, Flask-API, PostgreSQL als primärer Speicher, Redis und RQ-Worker für lange Aufgaben. Fachliche Wahrheit ist das MRAS/Core-Modell ("Eine Wahrheit, viele Sichten"). Index, Boards, Diagramme und KI lesen daraus.
- **Persistenter RAG-Index mit pgvector** (`core/ai/persistent_rag_index.py`, `core/ai/rag_schema.py`): projektgebunden, regenerierbar, abgeleitet. Gespeichert werden nur Vektoren und Quellbezug (Objekt, Revision, Textprüfsumme, Chunk-Grenzen, Generation). Der Text wird bei jeder Abfrage frisch aus der berechtigten MRAS-Sicht gelesen und nicht im Index dupliziert.
- **Embedding-Identität:** Jeder Lauf bindet Anbieter, Modell, Modell-Digest (`sha256`), Chunk-Version und Normalisierung an einen Fingerabdruck. Inkompatible Bestände werden nicht gemischt.
- **Verbindliche Architekturregel** (`documentation/01_architecture/rules/EIP_PERSISTENT_RAG_INDEX_ARCHITECTURE_V1.0.md`, Stand 2026-11-09): Der Index ist nie zweite fachliche Wahrheit. Rechte, Quellstatus und Revision werden vor jeder Verwendung geprüft (fail-closed). Projekt- und Mandantengrenzen gelten für Index, Caches und Feedback. Ein zusätzliches Vektorprodukt oder eine zusätzliche Datenbank ist nur mit dokumentierter Begründung zulässig.
- **Temporäres Retrieval** (`core/ai/retrieval.py`): Hybrid-Graph-RAG über einen Snapshot. Dort steht ausdrücklich: Es gibt **keinen globalen Kundenindex** und keinen dauerhaften Cache.
- Ein Organisationsbezug (`organization_id`) ist im Code vorhanden. Ein vollständiges Mandantenmodell habe ich nicht geprüft.

**Was daraus für dieses Konzept folgt**
1. **pgvector ist in EIP schon entschieden.** Das stützt die Wahl. Eine eigene Vektordatenbank (z. B. Qdrant) bräuchte nach EIP-Regeln eine dokumentierte Begründung.
2. **Kein zweites RAG in NIS bauen.** Da NIS in EIP integriert werden soll, sollte der Wissensdienst auf EIP-Vorgaben aufsetzen (Index als abgeleitetes Artefakt, Modellidentität, Generationen, Quellprüfung vor Verwendung). Die NIS-eigenen Bausteine (`knowledge/`) bleiben bis zur Integration die Übergangslösung.
3. **Embedding über das EIP-Gateway** (`intelligence/llm_gateway.py`, Rolle `embedding`) statt eigenem Hash-Verfahren.
4. **Das globale Wissen ist in EIP bewusst nicht vorgesehen.** Der heutige Index ist je Projekt getrennt, und `retrieval.py` schließt einen globalen Kundenindex ausdrücklich aus. Die Ebene "Global" aus 4.2b ist daher eine neue Architekturentscheidung. Sie darf **kein Kundenwissen** enthalten, nur kuratiertes, firmenneutrales Fachwissen. Anknüpfungspunkt ist der KLM-Standard (nur veröffentlichte, freigegebene Wissensquellen).
5. **Größenlücke:** Der Index begrenzt sich auf 12.000 Chunks je Projekt (`MAX_INDEX_CHUNKS`), und im gelesenen Schema (`rag_schema.py`) steht nur ein B-Baum-Index über Projekt, Generation und Objekt, kein HNSW- oder IVFFlat-Index. Die Spalte `embedding` hat keine feste Dimension, die für einen pgvector-Index üblicherweise nötig ist. Für 100.000 Signale plus Nachrichten, Anforderungen und Testfälle reicht das nicht. Obergrenze und Indexierung müssen für diese Größe neu entschieden werden.
6. **Unterschiedliche Projektkennungen:** NIS nutzt Textkennungen (`project_id` TEXT, Form `network-project-…`), EIP verwendet UUIDs mit Fremdschlüssel auf `projects`. Für die Integration ist eine Abbildung nötig.

**Nicht geprüft:** ob die EIP-Datenbank im Betrieb die pgvector-Erweiterung tatsächlich bereitstellt (die Compose-Datei habe ich nicht gefunden), ob der Index in der Praxis befüllt ist, und wie `MRASCORE` im Detail zugreift. Der Name selbst kommt im durchsuchten Code nicht vor; gemeint ist vermutlich das MRAS/Core-Modell.

Offen: Welche EIP-Daten sollen als Wissen dienen, und soll der Wissensdienst in EIP oder als eigener Dienst laufen? Das ist vor Stufe 3 zu klären.

### 4.3 Echtes Embedding
- Neue Implementierung von `TransformerService`, die über Ollama `/api/embed` ein Embedding-Modell nutzt (zum Beispiel `nomic-embed-text` oder `bge-m3`; Auswahl nach Sprachabdeckung Deutsch/Englisch und Technikvokabular testen).
- Das bestehende Hash-Embedding bleibt als Fallback, wenn Ollama nicht erreichbar ist. Das Modell wird je Dokument gespeichert (`embedding_model`), Vektoren verschiedener Modelle werden nie gemischt.
- `rerank` und `classify` bleiben zunächst lokal und deterministisch.

### 4.4 Befüllung
- **Ereignisgesteuert:** Wenn ein Objekt freigegeben wird (`approval_state = approved`) oder ein Vorschlag angewendet wird, entsteht oder aktualisiert sich das Wissensdokument.
- **Backfill:** Einmaliger Lauf über vorhandene, freigegebene Objekte aller Projekte.
- **Nicht aufnehmen:** `rejected`, `unreviewed`, `ai_generated` ohne Prüfung, Probe- und Testprojekte (Markierung nötig, siehe 7).

### 4.5 Retrieval und Bewertung
- Gewichtung wie bisher über `APPROVAL_WEIGHTS`, ergänzt um Aktualität und Treffer auf Industrie und Bustechnologie.
- Standard: nur `approved` und `released` als Quelle für Übernahmevorschläge, `reviewed` als Hinweis.
- Jeder Treffer trägt Herkunft (Projekt, Objekt, Version, Freigabestand) und Score. Die Anzeige nennt die Herkunft.

### 4.6 Einbindung
1. **Wizard, Schritt 3 bis 5:** Panel "Ähnliche geprüfte Projekte" mit Geräteumfang, Architektur und Technologien früherer Projekte. Übernahme per Klick in den Entwurf, nie automatisch.
2. **Agent:** `ContextBuilder` bekommt einen `rag_provider` auf den Wissensspeicher. Zusätzlich ein Werkzeug `search_project_knowledge`, parallel zu `inspect_generation_experience`.
3. **Routing:** `HybridRoutingRetriever` ergänzt zu den Objekten des aktuellen Projekts Treffer aus dem Wissensspeicher, als getrennte, markierte Quelle.
4. **Neues Projekt aus Vorlage:** Später möglich: ein freigegebenes Projekt als Ausgangsentwurf wählen. Das ist ein eigener Schritt und nicht Teil der ersten Stufe.

## 5. Umsetzungsstufen

| Stufe | Inhalt | Ergebnis |
|---|---|---|
| 0 | Mandantenkontext festlegen (Kennung, Zuordnung Projekt zu Mandant, Verbindung je Mandant), pgvector-Umstieg an einer Kopie testen | Grundlage für alle weiteren Stufen. |
| 1 | Tabelle `knowledge_documents`, `PgVectorStore`, Backfill, Ereignis bei Freigabe, getrennt nach Global und Mandant | Wissen überlebt Neustart und Projektwechsel. |
| 2 | Ollama-Embedding hinter `TransformerService`, Fallback auf Hash | Bessere Trefferqualität. |
| 3 | `ContextBuilder`-Provider und Agent-Werkzeug | Agent nutzt vorhandenes Wissen statt neu zu erzeugen. |
| 4 | Wizard-Panel mit Herkunftsanzeige und Übernahme | Sichtbarer Nutzen beim Anlegen. |
| 5 | Auswertung (siehe 6), danach Entscheidung über pgvector und Vorlagenprojekte | Belegte Qualität statt Annahme. |

Jede Stufe ist einzeln auslieferbar. Stufen 1 und 2 verändern kein bestehendes Verhalten, solange nichts auf den Speicher zugreift.

## 6. Erfolgsmessung

- **Wiederverwendungsquote:** Anteil der Objekte eines neuen Projekts, die aus einem Treffer übernommen wurden.
- **Annahmequote:** Anteil der angezeigten Vorschläge, die ein Mensch akzeptiert.
- **Trefferqualität:** Test mit festem Satz an Abfragen und erwarteten Treffern; Vergleich Hash-Embedding gegen Ollama-Embedding.
- **Zeit bis zum fertigen Entwurf:** mit und ohne Wissensvorschläge, gleiche Aufgabe.
- Der vorhandene Testkatalog (`docs/NETWORK_SIMULATOR_60_*`) liefert Aufgaben für den Vergleich.

## 7. Risiken und offene Entscheidungen

- **Falsches Wissen verbreitet sich:** Nur menschlich Freigegebenes aufnehmen, Herkunft immer anzeigen, Rücknahme eines Objekts entfernt oder markiert das Wissensdokument.
- **Testdaten im Wissen:** Alle bisherigen Projekte heißen "Neues Projekt". Ohne Kennzeichnung (Projektname, Freigabe, Markierung "Testprojekt") landet Ausschuss im Speicher. Vor dem Backfill sichten.
- **Mandanten- und Vertraulichkeitsgrenze:** Geklärt als Modell Global (Core) plus Mandant (4.2b). Offen bleibt, wie Mandanten angelegt und Projekten zugeordnet werden und wer den Aufstieg in die globale Ebene freigibt.
- **Image und Release:** pgvector ändert das DB-Image und damit den Release-Prozess (Release-Gate, Image-Receipt). Umstieg per Dump und Restore testen (Sortierregeln).
- **Modellwahl:** Embedding-Modell und Sprache vor Stufe 2 an echten Texten prüfen.
- **Speicherbedarf:** Bei 1024 Dimensionen und 100.000 Dokumenten rund 400 MB als `REAL[]`; vorab abschätzen.

## 8. Nicht-Ziele

- Kein Training oder Fine-Tuning des LLM in diesen Stufen. Falls später gewünscht, folgt es erst nach belegter Retrieval-Qualität, wie in `docs/ai_training/15_LLM_ADAPTATION.md` vorgesehen.
- Keine automatische Freigabe aufgrund von Treffern.
- Keine Änderung am Parser des Wizards in dieser Arbeit.

## 9. Entscheidungsbedarf

1. pgvector als Standard bestätigen (Vorschlag) und den Umstieg an einer Kopie testen?
2. Mandantenmodell: eigene Datenbank je Firma (stärkste Trennung) oder gemeinsamer Speicher mit `tenant_id` und Row-Level Security? Anfangs genügen Projektordner, wenn der Wechsel später möglich bleibt.
3. Welche EIP-Daten sollen ins Wissen, und wo liegen sie?
4. Beginn mit Stufe 0 bis 2?

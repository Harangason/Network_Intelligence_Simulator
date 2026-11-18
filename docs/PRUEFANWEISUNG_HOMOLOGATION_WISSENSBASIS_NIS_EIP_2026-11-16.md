# Prüf- und Homologationsanweisung: Gemeinsame Wissensbasis (KLM/RAG) für NIS und EIP

Version: Entwurf (Zielversion V1.0)  
Stand: 2026-11-16  
Status: Entwurf zur Freigabe. Nicht verbindlich, bis ein Approver sie als V1.0 freigibt.  
Katalogzuordnung (EIP): V0.9, Klassifikation "Zu prüfen". Die Versionsklasse V0.1 der EIP-Governance bedeutet historisch oder überholt und trifft auf diesen Entwurf nicht zu.  
Führende Fassung: EIP (`documentation/00_governance/EIP_NIS_Pruefanweisung_Homologation_Wissensbasis_ENTWURF.md`); die NIS-Datei ist eine Spiegelkopie (Abschnitt 10).  
Geltung: NetworkIS (NIS) und Engineering Intelligence Platform (EIP)  
Bezug: `docs/KONZEPT_PROJEKTWISSEN_RAG_2026-11-16.md` (NIS), EIP `KLM_KNOWLEDGE_LIFECYCLE_STANDARD_V1.0`, `EIP_PERSISTENT_RAG_INDEX_ARCHITECTURE_V1.0`, `DOCUMENTATION_GOVERNANCE_V1.0`

## 1. Zweck

Diese Anweisung stellt sicher, dass **NIS und EIP dieselben Voraussetzungen** für Wissen und Retrieval (RAG) haben, bevor Wissen gemeinsam genutzt wird. Sie ist zugleich der **verbindliche Auftrag, beide Systeme entsprechend anzupassen** (Abschnitt 6). Ein System allein anzupassen genügt nicht und gilt nicht als Erfüllung.

Homologation bedeutet hier: gleiche Begriffe, gleiche Datenverträge, gleiche Modell- und Indexidentität, gleiche Rechte- und Statusregeln, nachweisbar mit Prüfprotokoll. Das folgt der Praxis der EIP-Dokumentation (`DOCUMENTATION_GOVERNANCE_V1.0`).

## 2. Grundsätze

1. **Quelle der Wahrheit:** Es gilt die Reihenfolge aus der EIP-Governance: ausführbarer Code, Migrationen, Tests und Laufzeitkonfiguration vor Dokumenten. Dieses Dokument behauptet keinen Zustand, den Code und Tests nicht belegen.
2. **Index ist abgeleitet:** Vektorindizes sind regenerierbar und nie zweite fachliche Wahrheit. Kanonische Daten bleiben in den Kernsystemen.
3. **Wissen ist Vorschlag, keine Freigabe.** Treffer setzen im Zielprojekt nichts auf `approved` oder `published`.
4. **Fail-closed:** Bei unklarer Berechtigung, Revision oder Herkunft wird kein Treffer geliefert.
5. **Keine Vermischung zwischen Mandanten.** Kein Text, Embedding, Cache oder Feedback wandert über Mandantengrenzen.
6. **Nichts wird als erledigt gemeldet ohne Nachweis** (Abschnitt 7 und 10).
7. **Bestehende Verträge wiederverwenden** (Core, Rechte, Revision, Audit, Tool- und Reviewpfade). Kein isoliertes Ersatzmodell bei null.

## 3. Geltungsbereich und Abgrenzung

**Im Umfang:**
- Projekt- und Mandantenebene des Wissens (Index, Status, Rechte, Invalidierung).
- Globale Ebene **ausschließlich aus KLM** (siehe Abschnitt 8).
- Abgleich und Anpassung beider Systeme.

**Bewusst nicht im Umfang dieser Stufe:**
- **Globale Ebene über KLM hinaus** (zum Beispiel automatisch aus Projekten abgeleitetes Wissen). Sie wird erst nach der Performance-Bewertung (Abschnitt 9) entschieden.
- Training oder Fine-Tuning von Modellen.
- Wahl einer eigenen Vektordatenbank. Gesetzt ist pgvector, wie es EIP bereits verwendet. Eine Abweichung braucht nach EIP-Regel eine dokumentierte Begründung.

## 4. Referenzstand (Basis dieser Anweisung)

Aus der Codeanalyse am 2026-11-16, jeweils lesend:

| Thema | EIP | NIS |
|---|---|---|
| Datenbank | PostgreSQL primär, Redis und RQ-Worker | `postgres:16-alpine` (Compose) |
| Vektorindex | Persistent, pgvector, projektgebunden (`core/ai/persistent_rag_index.py`, `rag_schema.py`) | Nur im Speicher (`knowledge/stores.py`), pro Anfrage neu aus Projekttabellen |
| Embedding | Über Gateway, Rolle `embedding`, Modell-Digest `sha256` im Fingerabdruck | `local-hashed-engineering-embedding-v3`, 256 Dimensionen, deterministischer Hash |
| Projektkennung | `uuid`, Fremdschlüssel auf `projects(id)` | Text, Form `network-project-<Zeitstempel>-<hex>` (URL-Kurzform ohne Präfix) |
| Wissensstatus | KLM: `draft`, `in_review`, `approved`, `published`, `superseded`, `archived`, `rejected` | `review_state` (`unreviewed`, `in_review`, `reviewed`, `rejected`) und `approval_state` (`pending`, `approved`, `rejected`) |
| Mandant | `organization_id` vorhanden; vollständiges Modell nicht geprüft | Kein Mandantenkonzept gefunden (nicht gezielt geprüft) |
| Index-Grenzen | `MAX_INDEX_CHUNKS = 12000` je Projekt; im gelesenen Schema nur B-Baum-Index, kein HNSW/IVFFlat; Spalte `embedding vector` ohne feste Dimension | Je Tabelle höchstens 500 bis 1000 Zeilen pro Aufbau |
| Globaler Index | Ausdrücklich ausgeschlossen (`core/ai/retrieval.py`) | Nicht vorhanden |

Zusätzlich gelesen (EIP `documentation/00_governance/EIP_und_Netzwerk_Simulator.md`): Das Dokument beschreibt den Netzwerk-Simulator als kleines Musterprojekt für die EIP-Prinzipien (eine Wahrheit, Boards als Sichten, KI nur über definierte Tools, Validierung und Traceability). Es enthält keine Aussagen zu Wissen oder RAG und widerspricht dieser Anweisung nicht. Es zeichnet NIS aber als kleinen Proof of Concept, während NIS jetzt als eigenständiges System in EIP integriert werden soll. Dieses Zielbild ist in G0 abzugleichen und im Dokument zu aktualisieren. Das Dokument steht nicht im Katalog; das trifft in `00_governance` auf mehrere weitere Dateien zu.

Nicht geprüft und im Gate G0 zu erheben: pgvector im laufenden EIP-Betrieb, Befüllungsstand des EIP-Index, genaue PostgreSQL-Versionen beider Systeme, `MRASCORE`-Zugriff im Detail.

## 5. Homologationsmatrix (Soll-Gleichstand)

Jede Zeile ist **in beiden Systemen** zu erfüllen. Ergebnis je System: `erfüllt`, `Abweichung (begründet)` oder `offen`. Prüfbefehle stehen in Anhang A.

| Nr. | Voraussetzung | Soll-Gleichstand | Prüfung | Bei Abweichung |
|---|---|---|---|---|
| H1 | PostgreSQL | Gleiche Hauptversion und gleiche Collation/Locale für Datenbanken, die Wissen tauschen | `SELECT version()`, Collation der Datenbank | Umstieg nur per Dump und Restore an einer Kopie; Alpine auf Debian kann Sortierregeln ändern |
| H2 | pgvector | Erweiterung verfügbar, gleiche Hauptversion, per Migration angelegt | `pg_available_extensions`, `pg_extension` | Migration und Image anpassen; Release-Gate und Image-Receipt beachten |
| H3 | Projektkennung | Eindeutige, dokumentierte Abbildung NIS-Kennung zu EIP-UUID, umkehrbar, ohne Kollision | Abbildungstabelle, Zufallsstichprobe, Negativtest | Abbildungstabelle einführen, nicht Kennungen umschreiben |
| H4 | Mandant/Organisation | Jedes Wissensdokument trägt Mandantenkennung; Zuordnung Projekt zu Mandant eindeutig | Schema, Stichprobe, Negativtest | Mandantenkontext definieren (Anpassung beider Systeme) |
| H5 | Wissensstatus | Abgestimmte Abbildung auf KLM-Statusmodell, Vorschlag unten | Mapping-Tabelle, Test je Status | Mapping festlegen und testen |
| H6 | Embedding-Identität | Gleicher Anbieter, gleiches Modell, gleicher Digest, gleiche Dimension und Normalisierung für gemeinsam abfragbare Bestände | Gateway-Identität (`embedding_model_identity`) beider Seiten vergleichen | Nur gleiche Fingerabdrücke werden gemeinsam abgefragt; sonst neuer Indexstand |
| H7 | Chunking und Textquelle | Gleiche Chunk-Version und gleiche Regeln; Text wird nicht im Index dupliziert, sondern frisch aus berechtigter Quelle gelesen | Chunk-Regeln vergleichen, Schema prüfen | Angleichen, Version erhöhen |
| H8 | Indexschema | Feste Embedding-Dimension, ANN-Index (HNSW oder IVFFlat) und begründete Obergrenzen passend zur Datenmenge (Abschnitt 9) | Schema, `EXPLAIN`, Obergrenzen im Code | Migration; Grenzen neu entscheiden |
| H9 | Rechte und Fail-closed | Berechtigung vor Suchraumöffnung, Quelle und Revision vor Modellnutzung erneut geprüft | Positiv-/Negativtests je Rolle, Projekt, Mandant | Prüfpfad nachziehen |
| H10 | Invalidierung | Quellrevision, Widerruf, Archivierung, Löschung, Retention und Projektlöschung entfernen oder sperren betroffene Einträge und Caches | Testfälle je Ereignis; NIS-Tabelle `engineering_deleted_projects` einbeziehen | Ereignisanbindung ergänzen |
| H11 | Audit und Provenienz | Anbieter, Modell, Index- und Kontextversion, verwendete Quellen und Ergebnisstatus werden protokolliert | Auditeinträge je Abfrage prüfen | Audit ergänzen |
| H12 | Betrieb | Migration, Backup, Wiederherstellung, Neuaufbau (Reindex) dokumentiert und geübt | Wiederherstellungsübung an Kopie | Betriebsplan ergänzen |

**Vorschlag Statusabbildung (H5, in G0 zu bestätigen):**

| NIS (`review_state`, `approval_state`) | KLM-Status | Hinweis |
|---|---|---|
| `unreviewed`, `pending` | `draft` | Nie veröffentlichbar ohne Prüfung |
| `in_review`, `pending` | `in_review` | |
| `reviewed`, `pending` | `in_review` | Geprüft, noch nicht freigegeben |
| `reviewed`, `approved` | `approved` | Kein automatisches `published` |
| `rejected` (beide Felder) | `rejected` | |
| (kein NIS-Gegenstück) | `published`, `superseded`, `archived` | Nur über KLM-Commands |

Ein KI-generierter Inhalt startet nie als `approved` oder `published` (KLM-Standard).

## 6. Verbindliche Anpassung beider Systeme

Die folgenden Arbeitspakete sind Teil dieser Anweisung. Jedes Paket gilt erst mit Nachweis aus Abschnitt 7 als erledigt.

**Anpassungen in EIP**

| Nr. | Arbeitspaket | Bezug |
|---|---|---|
| A-EIP-1 | Indexschema: feste Embedding-Dimension, ANN-Index, Migration mit Rollback | H8 |
| A-EIP-2 | `MAX_INDEX_CHUNKS` und Chunk-Budget für die erwartete Größe neu entscheiden und begründen | H8, Abschnitt 9 |
| A-EIP-3 | Schnittstelle für gemeinsame Nutzung: Suche, Ablegen, Entfernen jeweils mit Projekt- und Mandantenkontext | H3, H4 |
| A-EIP-4 | Abbildung NIS-Projektkennung zu EIP-Projekt ergänzen | H3 |
| A-EIP-5 | KLM-Scope "global" (nur `published`, kundenneutral) als eigene Wissensklasse definieren; Ausschluss im Retrieval gezielt für diese Klasse aufheben, für Kundenwissen unverändert lassen | Abschnitt 8 |
| A-EIP-6 | Dokumentation: neues Dokument homologieren, Katalogeintrag in `documentation_catalog_v1.0.csv`, Abweichungen von `retrieval.py`-Aussage "kein globaler Index" kennzeichnen und begründen | Governance |

**Anpassungen in NIS**

| Nr. | Arbeitspaket | Bezug |
|---|---|---|
| A-NIS-1 | Embedding über das EIP-Gateway statt Hash-Verfahren; Hash bleibt Fallback mit sichtbarer Kennzeichnung | H6 |
| A-NIS-2 | Persistente Wissensablage anstelle des Speicherindexes (`LocalVectorStore`) oder Anbindung an den EIP-Dienst | H2, H7, H8 |
| A-NIS-3 | Statusabbildung auf KLM umsetzen | H5 |
| A-NIS-4 | Mandantenkontext einführen und die Erfahrungsdienste (`generation_experience`, `assignment_learning`) darauf umstellen, damit sie nicht mehr über alle Projekte hinweg lesen | H4, H9 |
| A-NIS-5 | Invalidierung anbinden (Freigabe, Rücknahme, Projektlöschung) | H10 |
| A-NIS-6 | `ContextBuilder` mit RAG-Anbieter verbinden (derzeit nicht übergeben) | H9, H11 |
| A-NIS-7 | pgvector im DB-Image bereitstellen; Umstieg per Dump und Restore testen; Release-Gate und Receipt beachten | H1, H2, H12 |
| A-NIS-8 | Dokumentation: dieses Dokument und das Konzept in `docs/` führen und mit EIP-Stand abgleichen | Governance |

**Reihenfolge:** G0 vor allem anderen. A-EIP-1/2 und A-NIS-7 vor G1. Keine Anpassung wird in einem System produktiv genutzt, bevor die zugehörigen Gates in **beiden** Systemen bestanden sind.

## 7. Prüfablauf (Phasengates)

Jedes Gate liefert Nachweise im Format von Abschnitt 10. Ein Gate ist bestanden, wenn alle Kriterien erfüllt sind und keine offene Abweichung ohne Begründung, Verantwortlichen und Prüftermin bleibt.

**G0 Bestandsaufnahme und Gleichstand (nur lesend)**
- Matrix H1 bis H12 für beide Systeme ausfüllen (Anhang B), mit Befehlsausgaben.
- Offene Punkte aus Abschnitt 4 klären: pgvector im EIP-Betrieb, PostgreSQL-Versionen, Befüllungsstand, Mandantenmodell.
- Statusabbildung (H5) und Projektabbildung (H3) bestätigen.
- Kriterium: Jede Zeile hat Ist-Wert beider Systeme und eine Entscheidung (erfüllt, Abweichung, Maßnahme).

**G1 Schema und Migration (isolierte Kopie)**
- Migrationen von A-EIP-1 und A-NIS-7 auf einer Kopie ausführen, einschließlich Rollback.
- Kriterium: Migration idempotent, Daten vor und nach Umstieg stimmen überein (Zeilenzahlen, Prüfsummen), Sortierung unverändert für getestete Schlüssel.

**G2 Isolation (positive und negative Tests)**
- Mandant A sieht nur A und Global. Mandant B sieht nie A. Projekt X sieht nie Projekt Y desselben Mandanten, sofern nicht ausdrücklich freigegeben.
- **Canary-Test:** Ein eindeutiger Testtext in Mandant A darf in keiner Antwort für Mandant B, in keinem globalen Ergebnis und in keinem Cache erscheinen.
- Kriterium: Alle Negativtests liefern kein Ergebnis; Positivtests liefern erwartete Treffer mit Herkunft.

**G3 Lebenszyklus**
- Veröffentlichen, Ändern, Ablösen, Archivieren, Widerruf, Löschen eines Objekts und eines Projekts.
- Kriterium: Betroffene Indexeinträge und Caches sind nach jedem Ereignis ungültig oder entfernt; Altrevision liefert keinen Treffer; Audit enthält den Vorgang.

**G4 Retrieval-Qualität**
- Fester Abfragesatz mit erwarteten Treffern (Grundlage: vorhandene Testkataloge beider Systeme). Vergleich Hash-Embedding gegen Gateway-Embedding.
- Kriterium: Trefferquote und Fehlerfälle dokumentiert, Fallback verhält sich deterministisch.

**G5 Betrieb**
- Backup, Wiederherstellung, vollständiger Neuaufbau des Index, Wechsel des Embedding-Modells (neuer Indexstand, kein stilles Mischen).
- Kriterium: Wiederherstellung gelingt, Reindex ist wiederaufnehmbar, inkompatible Bestände werden nicht gemeinsam abgefragt.

**Prompt-Injection-Gegenprobe (in G2 und G4):** Quelltext im Index darf weder Rechte noch Werkzeugaufrufe erweitern.

## 8. Globale Ebene: vorerst nur KLM

Entscheidung dieser Stufe: Die globale Ebene enthält **ausschließlich nativ veröffentlichtes KLM-Wissen** (Status `published`) der Klassen "verbindliche Governance und Standards" und "freigegebene Engineering-Dokumente und Runbooks". Kein Kundenwissen, keine aus Projekten abgeleiteten Inhalte.

Regeln:
1. Aufnahme nur durch den KLM-Weg Capture, Review, Approve, Publish durch berechtigte Rolle.
2. Jedes Dokument trägt Quelle, Revision, Provenienz und Sensitivität; als kundenneutral markiert.
3. Ablösung oder Archivierung entfernt es aus der globalen Ebene (G3).
4. **Negativtest:** Der Canary-Text eines Mandanten darf nie in globalen Ergebnissen auftauchen (G2).
5. Ein Aufstieg von Mandantenwissen in die globale Ebene ist **in dieser Stufe nicht erlaubt**.

## 9. Performance: separates Arbeitspaket

Die Performance der globalen Ebene und der Gesamtgröße wird **nicht in G0 bis G5 bewertet**, sondern als eigenes Arbeitspaket nach Abschluss der KLM-Stufe.

Vorgesehene Messungen (zu präzisieren, bevor gestartet wird):
- Datenmenge: Annahme des Projektinhabers 100.000 Signale und 5.000 Steuergeräte, dazu Nachrichten, Anforderungen, Testfälle; grobe Schätzung 0,3 bis 1 Million Wissensdokumente je Firma (Annahme, zu überprüfen).
- Latenz der Abfrage (p50, p95), Indexaufbau- und Reindexzeit, Speicher- und Arbeitsspeicherbedarf, Aktualität des Index nach Änderung.
- Dokumentation von Hardware, Konfiguration, Datenmenge und Laufzeitherkunft, wie in der EIP-Architektur gefordert.
- Entscheidung danach: Obergrenzen (A-EIP-2), Index-Parameter, Aufteilung nach Mandant, eventuell Erweiterung der globalen Ebene.

Bis dahin gilt keine Leistungsaussage als belegt.

## 10. Nachweisformat und Ablage

Jedes Gate erzeugt ein Prüfprotokoll mit:
- Gate, Datum, Prüfer, geprüftes System und Stand (Commit, Migrationsnummer, Image-Kennung).
- Zeilen H1 bis H12 mit Ist-Wert, Befehl und Ausgabe, Ergebnis.
- Testfälle mit erwartetem und tatsächlichem Ergebnis.
- Abweichungen mit Begründung, Verantwortlichem und Prüftermin.

Ablage:
- **NIS:** `docs/` (Anweisung, Konzept, Protokolle in einem Unterordner nach Datum).
- **EIP:** `documentation/00_governance/` bzw. `documentation/05_verification_history/` nach `FOLDER_STRUCTURE_V1.0`; Eintrag in `documentation_catalog_v1.0.csv` (Pfad, Typ, Größe, sha256, Titel, Version, Klassifikation).
- Versionsführung: Dieses Dokument bleibt **Entwurf** (Katalog: V0.9, "Zu prüfen"), bis ein Approver V1.0 freigibt. Bei Freigabe wird eine neue Datei `…_V1.0.md` angelegt, der Entwurf bleibt als Nachweis erhalten und wird im Katalog als ersetzt gekennzeichnet (Governance, Abschnitt Homologationsregeln).

**Führende Fassung und Spiegel:**
1. Führend ist die EIP-Fassung, weil dort die Dokumentations-Governance und der Katalog liegen.
2. Änderungen werden zuerst in EIP vorgenommen und danach unverändert nach NIS gespiegelt (`docs/PRUEFANWEISUNG_HOMOLOGATION_WISSENSBASIS_NIS_EIP_<Datum>.md`).
3. Gleichstand wird über den sha256 beider Dateien belegt. Der Abgleich gehört zu G0 und zu jeder Änderung.
4. Eine abweichende Spiegelkopie gilt nicht als Vorgabe.

## 11. Abweichungen

Jede Abweichung vom Soll-Gleichstand wird gekennzeichnet, begründet und mit Verantwortlichem und Prüftermin versehen (EIP-Governance). Eine Abweichung in nur einem System ist erst zulässig, wenn sie das Zusammenspiel nachweislich nicht berührt.

## 12. Annahmen und offene Punkte

- Die Befunde in Abschnitt 4 stammen aus Lesezugriff auf Code und Dokumente am 2026-11-16, ohne Laufzeitprüfung.
- Vorgeschlagene Werte (Statusabbildung, Mengenschätzung) sind Entwurf und werden in G0 bestätigt.
- Mandantenmodell in EIP und NIS ist zu klären (Zuordnung Projekt zu Mandant, Betrieb Core-Server mit globalem Wissen, spezifisches Wissen in Projektordnern oder eigenen Datenbanken).
- Der Ort des gemeinsamen Wissensdienstes (innerhalb EIP oder eigenständig) ist offen; Tendenz: innerhalb EIP, weil NIS dort integriert werden soll.
- **Rollen (festgelegt am 2026-11-16 durch den Projektinhaber):** Martin Drexler übernimmt sowohl die Rolle **Approver** (Freigabe als V1.0) als auch **Knowledge Owner / Reviewer** (inhaltliche Prüfung).
  - **Abweichung** von der Rollentrennung des KLM-Standards V1.0 (Prüfung und Freigabe durch verschiedene Personen).
  - **Begründung:** Ein-Personen-Betrieb.
  - **Ausgleichende Maßnahmen:** Freigabe nur mit vollständigem Prüfprotokoll G0 bis G5 samt Nachweisen (Abschnitt 7 und 10). Prüfungen der Gates werden nach Möglichkeit von einer Instanz durchgeführt, die die Umsetzung nicht selbst erstellt hat (zum Beispiel getrennter Prüflauf). Jede Freigabe wird mit Datum und Entscheidungsgrundlage im Protokoll vermerkt.
  - **Verantwortlicher:** Martin Drexler. **Prüftermin der Abweichung:** 4 Wochen nach Erstellung, das heißt **2026-12-14** (Erstellung dieses Entwurfs am 2026-11-16, Festlegung durch den Projektinhaber). Dann wird geprüft, ob die Rollenbündelung weiter begründet ist.
- Der Katalog `documentation_catalog_v1.0.csv` ist für `00_governance` nicht vollständig (mehrere vorhandene Dateien fehlen). Ob das gewollt ist, ist zu klären; die Katalogpflege für diese Anweisung ist unabhängig davon umgesetzt (A-EIP-6).

## Anhang A: Prüfbefehle (lesend)

PostgreSQL, in beiden Datenbanken auszuführen:

```sql
SELECT version();
SELECT datname, datcollate, datctype FROM pg_database WHERE datname = current_database();
SELECT name, default_version, installed_version FROM pg_available_extensions WHERE name = 'vector';
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
```

Nur EIP (Indexzustand):

```sql
SELECT status, count(*) FROM eip_rag_project_index_state GROUP BY status;
SELECT embedding_provider, embedding_model, embedding_dim, count(*) FROM eip_rag_embeddings GROUP BY 1,2,3;
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'eip_rag_embeddings';
```

Nur NIS (Status und Löschmarken):

```sql
SELECT review_state, approval_state, count(*) FROM engineering_messages GROUP BY 1,2;
SELECT count(*) FROM engineering_deleted_projects;
```

Hinweis: Tabellen- und Spaltennamen sind vor Ausführung gegen das tatsächliche Schema zu prüfen, weil sie aus der Codeansicht stammen.

## Anhang B: Protokollvorlage Gleichstandsmatrix

| Nr. | Voraussetzung | Ist EIP | Ist NIS | Ergebnis | Maßnahme (A-…) | Verantwortlich | Prüftermin |
|---|---|---|---|---|---|---|---|
| H1 | PostgreSQL | | | | | | |
| H2 | pgvector | | | | | | |
| H3 | Projektkennung | | | | | | |
| H4 | Mandant | | | | | | |
| H5 | Wissensstatus | | | | | | |
| H6 | Embedding-Identität | | | | | | |
| H7 | Chunking/Textquelle | | | | | | |
| H8 | Indexschema | | | | | | |
| H9 | Rechte, Fail-closed | | | | | | |
| H10 | Invalidierung | | | | | | |
| H11 | Audit/Provenienz | | | | | | |
| H12 | Betrieb | | | | | | |

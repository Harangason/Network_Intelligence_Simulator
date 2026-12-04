# Gemeinsame Engineering-Wissensbasis und fachliche Erfahrung

Nutzerauftrag 04.12.2026: Phase 1 und Phase 2 vollständig vor den ursprünglichen
Projektabnahmen integrieren. Danach Projekte 1–5 priorisieren, verbleibende
Beispiele und Muster anschließend, neu 9 zuletzt. Abschließende kanonische
Lieferung umfasst beide Phasen; keine getrennte Zwischenlieferung ist erforderlich.

## Quellen, Begriffe und Autorität

ConceptOntology bleibt der gemeinsame Begriffsdienst. Stabile semantische
Stringkennungen werden durch eine deterministische UUID5 lediglich an den
Suchgraphen angebunden. Ein SemanticConcept ist niemals ein HardwareNode.
Begriffsfamilie, physischer Ort und Kommunikationsnetz bleiben unterschiedliche
Arten. Mehrdeutige Aliase bleiben mehrdeutig; Hierarchiezyklen sind ungültig.
Signalprofil-Schlüsselwörter sind Suchhinweise und keine Synonymbeweise.

Öffentlich kuratierte Begriffe verwenden bestehende Branchen-/Technologieregeln
und quellengebundene Begriffsdefinitionen. W3C SOSA/SSN stützt die Unterscheidung
von Sensor, beobachtbarer Eigenschaft, Aktor und beeinflussbarer Eigenschaft:
[W3C SOSA/SSN](https://www.w3.org/TR/vocab-ssn/).
Fahrassistenzbegriffe sind auf die beschriebenen Funktionsfamilien begrenzt:
[NHTSA](https://www.nhtsa.gov/vehicle-safety/driver-assistance-technologies).
Flugregelungsbegriffe erhalten ihre fachliche Herkunft, ohne konkrete
Flugzeuggeometrie zu übernehmen:
[PX4](https://docs.px4.io/main/en/flight_stack/controller_diagrams).
Es findet kein automatischer Webimport, ECLASS-Import oder Modelltraining statt.

Neue vollständige Dokumentquellen verwenden vorhandene Intelligence-Proposals
der Kategorie ENGINEERING_KNOWLEDGE. Vor Aufnahme in den Index ist eine
ausdrückliche dokumentierte Quellenprüfung nötig. Private Quellen bleiben im
aktuellen Projekt. Die Schnittstelle erteilt keine projektübergreifende
Veröffentlichung. Das vorhandene lokale NIS-Projekt-/Commandmodell wird
beibehalten; eine neue Nutzer-/Mandantenauthentifizierung wird nicht behauptet.

## Suche und Lebenszyklus

CanonicalKnowledgeService, PostgresVectorStore und PostgresGraphStore bleiben
die zentralen Dienste. Vektoren, Volltext und semantische Graphkanten sind
regenerierbare Ableitungen. Quelle, Literalspan, Revision/Hash, Parser, Chunking,
Ontology, Embeddingmodell und Indexgeneration müssen zusammenpassen.
Löschung, Ablehnung, Ablösung und Modell-/Katalogwechsel dürfen keine alten
Kontexte weitergeben. Unterschiedliche Embeddingräume bleiben getrennt.

Dokumentaufnahme behält alle Zeichen und exakte Fundstellen, auch bei CRLF,
Unicode und langen Entitäten. Einheiten, Codierungen, physische Grenzen und
Transportparameter kommen weiterhin aus ihren kanonischen Fachdiensten.

Geräte-/Clusterplanung erhält einen begrenzten Kontext ausdrücklich als
untrusted_source_data und advisory_only. READY, REVIEW_REQUIRED, NO_MATCH und
UNAVAILABLE sind unterscheidbar. Semantische Nähe beweist keine Geräteinstanz,
Stückzahl, physische Lage, Busverträglichkeit oder Freigabe. Beispiele können
Referenzvorschläge stützen; ursprüngliche Mengen und offene Zuordnungen bleiben
erhalten. Dokumente und Suchtreffer können keine Werkzeuge oder Rechte freigeben.

Die Quellenaufnahme wird nicht automatisch beim Tippen oder Wiederöffnen des
Wizards gestartet. Die bestehenden ausdrücklichen Analyse-, Review-, START-,
Apply-, technischen Pflicht- und Releasegates bleiben erforderlich.

## Nachweismatrix

| Pflicht | Nachweisbereich |
|---|---|
| Neutrale Begriffe, Aliase, Konflikte, Hierarchie | Positive/negative pure Ontologieprüfungen |
| Vollständige Quellen und Fundstellen | Unicode-/CRLF-/Langtext-/Mehrchunk-Nachweise |
| PostgreSQL-Review, Retry, Konflikt, Rollback | Kanonischer isolierter SQL-Lauf |
| Rechte-/Projektgrenzen und Widerruf | Fremdprojekt, Quellenablehnung, Löschung, alte Kontexte |
| Modell-/Katalogwechsel und Reload | Getrennte Räume, unveränderte Embeddings wiederverwenden, alte Generation sperren |
| Retrievalqualität und Planung | Unbekannte branchenübergreifende Quellen, Negativfälle, echte lokale Modellprobe |
| Phase 2 | Fachfragen, Anlässe, Audit, gezielte Veraltung, Results→Intelligence→nächste Planung |
| Originalprojekte | Gespeichertes Modell, tatsächlicher erfolgreicher ALL-Lauf, aktuelle Results aller zwölf |
| Lieferung | Vollständiges Gate, exaktes Image/Receipt, aktive Version/Funktion, Commit/Push |

Diese Vertragsdatei beschreibt Anforderungen und Implementierungsgrenzen.
Sie behauptet keinen bestandenen Test, fertige Phase oder Produktivlieferung.

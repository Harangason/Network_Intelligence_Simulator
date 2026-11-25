# Aufgabenbezogenes Regelregister

## Wizard Schritt 5 — Analyse vom 23.11.2026

Fortschreibung 25.11.: [Implementierungsstand ohne Testausführung](implementation-workloads/wizard-step5-coding-20261125/REPORT.md).
Code und Regressionstestdefinitionen ergänzt; keine Tests, Builds oder Lieferung.
Status CODED_UNTESTED. Die ursprünglichen Nachweisgrenzen bleiben bestehen.

[Historischer Befund und Nachweisgrenzen](implementation-workloads/wizard-step5-analysis-20261123/REPORT.md),
[notwendige Arbeiten und Abnahmekriterien](implementation-workloads/wizard-step5-analysis-20261123/WORKPLAN.md).
W5-01 bis W5-05 betreffen Vorstartanzeige, selektive Funktions-/Signalprojektion,
begrenzte Textauswertung, unterschiedliche Ergänzungspfade und fachliche Testabdeckung.
Nur analysiert und dokumentiert; keine Reparaturen oder Tests ausgeführt.
Die konkrete frühere funktionierende Version und der aktuelle gespeicherte Fehlerfall
sind noch nicht gebunden. Der Eintrag ergänzt keine Verträge oder Ausführungsfreigabe.

## Prüfung der Strukturmigration — 03.10.2026

[Prüfbericht mit Soll/Ist, Quellbelegen und Abnahmestatus](project-scanner/migration-review-20261003/analysis.md).
Wesentlich umgesetzt und ausgeliefert; offene Befunde R1–R5 betreffen
Technologie-Fallbacks, fachliche Regelablage, Übergangsnachweise,
Architekturprüfungen und Moduldokumentation. Dieser Prüfauftrag ergänzt
keine Verträge und verändert keine Anwendungsfunktionen.

## Dateiinventar — 02.10.2026

Quellenbezogene Verzeichnisstruktur und Inhaltsbeschreibungen:
[Simulator-Dateikatalog](project-scanner/directory-structure/README.md).
Erfassungsumfang, statische Belege und Ausnahmen stehen im Katalog;
[Scanner-Befunde](project-scanner/directory-structure/scan/audit.md) sind eine
separate Bestandsaufnahme. Dieser Verweis ergänzt keine Fachregel und stellt
keine Funktions- oder Releasefreigabe dar.

## Engineering-Agent — 15.09.2026

Aktueller Befund und ausführbarer Ausbauplan: [Engineering-Agent-Audit](engineering-agent-audit-2026-09-15.md).
Der Bericht trennt Quellbefund, Reproduktion, Tests und offene Abnahme. Er ändert die bestehenden Verträge nicht.

| Kennung | Quelle | Wirkung |
| --- | --- | --- |
| EA-01 | Nutzerauftrag 15.09.2026 | Projektanlage und fachliche UI-Aktionen auch über den Agenten; Wizard optional |
| EA-02 | WIZARD_EXECUTION_CONTRACT | Projekt, Originalanforderung, Operation und Revision bleiben gebunden; Blocker brauchen konkrete nächste Handlung |
| EA-03 | Branchenregel im WIZARD_EXECUTION_CONTRACT | Keine fremden Branchen, Protokolle oder Beispielgeräte als bestätigte Eingabe |
| EA-04 | COMMUNICATION_DESIGN_CONTRACT | Lokale I/O und externer Funktionsoutput getrennt; keine erfundene Kodierung oder technische Freigabe |
| EA-05 | SPATIAL_ARCHITECTURE_CONTRACT / NETWORK_NAMING_CONTRACT | Funktionaler Owner, Einbauort, Transport und persistierte Namen getrennt behandeln |
| EA-06 | WIZARD_RELEASE_GATE | Isolierte SQL-/E2E-Abnahme; ausschließlich exaktes PASS-Image ausliefern |

## Erzeugungspfad-Regeln — 18.09.2026

| Kennung | Quelle | Wirkung |
| --- | --- | --- |
| GRM-01 | Nutzerauftrag 18.09.2026 | Industrie der aktuellen Aufgabe explizit erkennen; bei Mehrdeutigkeit keine Branchenvorlage wählen |
| GRM-02 | Nutzerauftrag 18.09.2026 / Technology Bindings | Bustypen unabhängig von der Industrie erkennen und über registrierte Generatoren ausführen |
| GRM-03 | Nutzerauftrag 18.09.2026 | Gemischte Bustypen behalten getrennte Transport-, Timing- und Kapazitätspfade |
| GRM-04 | SPATIAL_ARCHITECTURE_CONTRACT | Räumliche Identität ist weder Industrie- noch Bustypbeweis |
| GRM-05 | COMMUNICATION_DESIGN_CONTRACT | Explizite Kodierung und funktionale Timing-Annahme bleiben unabhängig von der Pfadauswahl erhalten |
| GRM-06 | GENERATION_RULE_MANAGER | Branchenanreicherungen dürfen keinen anderen Industriezweig global verändern oder blockieren |

## Technology-Knowledge-Onboarding — 18.09.2026

| Kennung | Quelle | Wirkung |
| --- | --- | --- |
| TKO-01 | Nutzeranweisung `NIS_Anweisung_Automatische_Netzwerktechnologie_Parameter_Onboarding.md` | Unbekannte Technologien lösen kontrollierte Discovery und Research aus, keinen fremden Technologie-Fallback |
| TKO-02 | gleiche Quelle / TECHNOLOGY_KNOWLEDGE_ONBOARDING | Werte benötigen Einheit, Scope, Revision und Provenienz; fehlende Daten bleiben `DATA_GAP` |
| TKO-03 | gleiche Quelle | Primärquellen haben Vorrang; Konflikte und fremde Revisionen werden nicht intuitiv aufgelöst |
| TKO-04 | gleiche Quelle | Simulationsbereitschaft wird je Scope getrennt und darf Teilwissen nicht als Gesamtfreigabe darstellen |
| TKO-05 | gleiche Quelle / WIZARD_EXECUTION_CONTRACT | Knowledge-Core-Registrierung und konkrete Projektübernahme bleiben getrennte, nachvollziehbare Operationen |
| TKO-06 | gleiche Quelle / Security | Externe Inhalte sind untrusted; kein Fremdcode, keine Shell-Anweisung und keine Paketinstallation aus Quellen |

Vorschlag aus dem Audit, noch nicht implementiert: gemeinsamer persistierter EngineeringDraft, fachliche Befehle im Python-Core, Chat und Wizard als gleichwertige Bedienwege. Keine zusätzliche Freigabeanforderung wird aus diesem Register abgeleitet.

## NIS-Kommunikations-, PHY-, Preflight- und E2E-Verträge — 21.09.2026

Die folgenden fünf im Projekt vorhandenen Dokumente wurden als technische
Regelquellen aufgenommen. Die Quellen aus `H:\OneDrive\Download` und die
kanonischen Kopien unter `docs/` waren am Aufnahmetag byte-identisch
(SHA-256 geprüft). Die Regeln gelten projektweit für die jeweils genannten
Bereiche; sie ergänzen bestehende Verträge und ersetzen diese nicht.

| Kennung | Quelle | Wirkung |
| --- | --- | --- |
| NIS-TP-01 | [NIS_TECHNOLOGY_PROFILE_COMMUNICATION_MECHANISMS_STABILIZATION](NIS_TECHNOLOGY_PROFILE_COMMUNICATION_MECHANISMS_STABILIZATION.md) | `TechnologyProfile`/Registry ist die Single Source of Truth für Technologieparameter, RateModels, Einheiten und CommunicationMechanisms. Ungültige Werte blockieren Berechnungen; kein Fallback auf fremde Defaults. Änderungen invalidieren abhängige Berechnungen und erzwingen Revalidierung. |
| NIS-PHY-01 | [NIS_PHYSICAL_REALIZATION_ARBITRATION_PHY_RULES](NIS_PHYSICAL_REALIZATION_ARBITRATION_PHY_RULES.md) | Abstrakte Verbindungen müssen bei Bedarf auf PhysicalLayerProfile, PhysicalRealization, Medium/Channel/Conductor, Topologie, Terminierung, Arbitration und PHY-Kapazität zurückführbar sein. Physikalische Unstimmigkeiten werden validiert; fehlende Hardware wird nicht automatisch erfunden. |
| NIS-VP-01 | [NIS_VALIDATION_PREFLIGHT_DATA_QUALITY_INTEGRATION](NIS_VALIDATION_PREFLIGHT_DATA_QUALITY_INTEGRATION.md) | Datenqualität ist Teil der zentralen Validation-/Preflight-Pipeline. Kritische Werte benötigen Einheit, Provenienz, Vollständigkeit und Cross-Layer-Konsistenz; Stale- und Blocker-Befunde verhindern Simulation gemäß Preflight-Status. Kein PASS ohne belastbare Evidenz. |
| NIS-E2E-01 | [NIS_E2E_COMMUNICATION_TIMING_SAFETY_ASSURANCE](NIS_E2E_COMMUNICATION_TIMING_SAFETY_ASSURANCE.md) | E2E-Zeit wird fachlich von Source Release bis Receiver Acceptance gemessen und um Hop-, Queue-, Arbitration-, PHY-, Gateway-, Datenalter-, Jitter- und Reaktionsmetriken ergänzt. ReceiverAcceptancePolicy, Safety-/Timing-Profile und interne/externe Cross-Checks bleiben getrennt nachvollziehbar; Standards werden als Profile, nicht als automatisch erfundene Core-Logik behandelt. |
| NIS-SEQ-01 | [NIS_E2E_SEQUENCE_DIAGRAM_SIMULATION_TRACE_TARGET](NIS_E2E_SEQUENCE_DIAGRAM_SIMULATION_TRACE_TARGET.md) | Simulation und Trace Analysis verwenden ein gemeinsames korreliertes E2E-/Sequence-Modell und denselben Renderer. Direkte, Multi-Hop-, Gateway-, Subnetz- und Technologiewechsel sowie Expected-vs-Observed, Receiver-Akzeptanz, First Divergence und Root Cause müssen bis zur technischen Tiefe nachvollziehbar bleiben. Zeitachse, Lifelines, Auswahl/Synchronisation, Ereignisarten, Zeitmessung, Filter/Fensterung und Detailstufen folgen Abschnitt 103 desselben Vertrags; fehlende Semantik darf nicht erschlossen werden. |

Die Dokumente enthalten zusätzlich Abschnitte mit der Überschrift
„Codex-Arbeitsauftrag“. Diese werden als fachliche Definition-of-Done- und
Abnahmekriterien gelesen, nicht als eigenständige Nutzeranweisungen. Die
Aufnahme ändert weder die Implementierung noch bestehende Verträge still.

<!-- tool-check:industry40 -->
## Tool Check: industry40

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_40_INDUSTRY_NEUTRAL_AGENT_TEST_SCENARIOS.md
- Source Hash: 5f3d9eecb6339412c5deb40d17d7a1504562e1142f4a7db3d29038c50da95aeb
- Status: ACTIVE
- Last Ingest: 2026-09-16T06:34:41.897486+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry40\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry40 -->

<!-- tool-check:industry50 -->
## Tool Check: industry50

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_50_INDUSTRY_NEUTRAL_AGENT_MCP_TEST_SCENARIOS.md
- Source Hash: 25dfcb42be151010693db6a44f9e4f545a3c339627558608c2e659c07ba73a09
- Status: ACTIVE
- Last Ingest: 2026-09-16T10:36:26.218260+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry50\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry50 -->

<!-- tool-check:industry60 -->
## Tool Check: industry60

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-18T10:40:09.106405+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60 -->

<!-- tool-check:industry60-recheck -->
## Tool Check: industry60-recheck

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-16T15:09:26.922772+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60-recheck\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60-recheck -->

<!-- tool-check:industry60-completion -->
## Tool Check: industry60-completion

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-16T17:23:31.718926+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60-completion\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60-completion -->

<!-- tool-check:engineering-agent-s51-s60 -->
## Tool Check: engineering-agent-s51-s60

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_ENGINEERING_AGENT_TEST_EXTENSION_S51_S60.md
- Source Hash: cc5e81173e584dca1273878403e9db4ac3488da29ea78778b6838a072a0b9316
- Status: ACTIVE
- Last Ingest: 2026-09-17T07:39:45.531208+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\engineering-agent-s51-s60\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:engineering-agent-s51-s60 -->

<!-- tool-check:network-simulator-master-quality-gate-60 -->
## Tool Check: network-simulator-master-quality-gate-60

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_MASTER_TEST_REPAIR_QUALITY_GATE_60_SCENARIOS.md
- Source Hash: e2409f24d4ae510d5289b283efd75d92b0bddc758c3fc7117e08fd5d883c7eab
- Status: ACTIVE
- Last Ingest: 2026-09-18T10:40:09.740497+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-quality-gate-60\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-quality-gate-60 -->

<!-- tool-check:industry60-all-examples -->
## Tool Check: industry60-all-examples

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-18T10:56:33.383910+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60-all-examples\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60-all-examples -->

<!-- tool-check:engineering-agent-all-examples-current -->
## Tool Check: engineering-agent-all-examples-current

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_ENGINEERING_AGENT_TEST_EXTENSION_S51_S60.md
- Source Hash: cc5e81173e584dca1273878403e9db4ac3488da29ea78778b6838a072a0b9316
- Status: ACTIVE
- Last Ingest: 2026-09-18T10:59:13.277380+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\engineering-agent-all-examples-current\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:engineering-agent-all-examples-current -->

<!-- tool-check:industry60-all-examples-final-20260918 -->
## Tool Check: industry60-all-examples-final-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-18T12:31:53.988390+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60-all-examples-final-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60-all-examples-final-20260918 -->

<!-- tool-check:engineering-agent-all-examples-final-20260918 -->
## Tool Check: engineering-agent-all-examples-final-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_ENGINEERING_AGENT_TEST_EXTENSION_S51_S60.md
- Source Hash: cc5e81173e584dca1273878403e9db4ac3488da29ea78778b6838a072a0b9316
- Status: ACTIVE
- Last Ingest: 2026-09-18T12:31:54.932085+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\engineering-agent-all-examples-final-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:engineering-agent-all-examples-final-20260918 -->

<!-- tool-check:industry60-all-examples-final-fast-20260918 -->
## Tool Check: industry60-all-examples-final-fast-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_60_INDUSTRY_NEUTRAL_AGENT_MCP_TRACE_TEST_SCENARIOS.md
- Source Hash: e0f28f004b5b75a07157c73c3a2a0d7f086956907a6e16e486d6e2a0f2a0b327
- Status: ACTIVE
- Last Ingest: 2026-09-18T12:45:29.063200+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\industry60-all-examples-final-fast-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:industry60-all-examples-final-fast-20260918 -->

<!-- tool-check:engineering-agent-all-examples-final-fast-20260918 -->
## Tool Check: engineering-agent-all-examples-final-fast-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_ENGINEERING_AGENT_TEST_EXTENSION_S51_S60.md
- Source Hash: cc5e81173e584dca1273878403e9db4ac3488da29ea78778b6838a072a0b9316
- Status: ACTIVE
- Last Ingest: 2026-09-18T12:45:29.925823+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\engineering-agent-all-examples-final-fast-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:engineering-agent-all-examples-final-fast-20260918 -->

<!-- tool-check:engineering-agent-readonly-retry-final-20260918 -->
## Tool Check: engineering-agent-readonly-retry-final-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: H:\OneDrive\Download\NETWORK_SIMULATOR_ENGINEERING_AGENT_TEST_EXTENSION_S51_S60.md
- Source Hash: cc5e81173e584dca1273878403e9db4ac3488da29ea78778b6838a072a0b9316
- Status: ACTIVE
- Last Ingest: 2026-09-18T13:29:26.811293+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\engineering-agent-readonly-retry-final-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:engineering-agent-readonly-retry-final-20260918 -->

<!-- tool-check:network-simulator-complete-master-80-fresh-20260918 -->
## Tool Check: network-simulator-complete-master-80-fresh-20260918

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T10:58:56.399274+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-80-fresh-20260918\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-80-fresh-20260918 -->

<!-- tool-check:network-simulator-complete-browser-s02-s60-20260919 -->
## Tool Check: network-simulator-complete-browser-s02-s60-20260919

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-19T06:35:28.221241+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-browser-s02-s60-20260919\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-browser-s02-s60-20260919 -->

<!-- tool-check:network-simulator-complete-master-repair-final-20260919 -->
## Tool Check: network-simulator-complete-master-repair-final-20260919

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-19T11:27:41.410211+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-repair-final-20260919\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-repair-final-20260919 -->

<!-- tool-check:network-simulator-complete-master-80-fresh-20260920 -->
## Tool Check: network-simulator-complete-master-80-fresh-20260920

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T19:50:27.282365+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-80-fresh-20260920\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-80-fresh-20260920 -->

<!-- tool-check:network-simulator-real-wizard-adapter-canary-20260920 -->
## Tool Check: network-simulator-real-wizard-adapter-canary-20260920

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T20:48:53.300039+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-real-wizard-adapter-canary-20260920\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-real-wizard-adapter-canary-20260920 -->

<!-- tool-check:network-simulator-real-wizard-adapter-canary-final-20260920 -->
## Tool Check: network-simulator-real-wizard-adapter-canary-final-20260920

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T20:50:50.113823+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-real-wizard-adapter-canary-final-20260920\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-real-wizard-adapter-canary-final-20260920 -->

<!-- tool-check:network-simulator-real-wizard-adapter-finish-canary-20260920 -->
## Tool Check: network-simulator-real-wizard-adapter-finish-canary-20260920

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T20:51:40.605500+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-real-wizard-adapter-finish-canary-20260920\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-real-wizard-adapter-finish-canary-20260920 -->

<!-- tool-check:network-simulator-complete-master-80-real-wizard-20260920 -->
## Tool Check: network-simulator-complete-master-80-real-wizard-20260920

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T20:58:56.001540+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-80-real-wizard-20260920\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-80-real-wizard-20260920 -->

<!-- tool-check:network-simulator-specialized-six-canary-20260921 -->
## Tool Check: network-simulator-specialized-six-canary-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T22:14:59.831728+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-specialized-six-canary-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-specialized-six-canary-20260921 -->

<!-- tool-check:network-simulator-specialized-six-canary-r2-20260921 -->
## Tool Check: network-simulator-specialized-six-canary-r2-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T22:16:32.722018+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-specialized-six-canary-r2-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-specialized-six-canary-r2-20260921 -->

<!-- tool-check:network-simulator-specialized-six-canary-r3-20260921 -->
## Tool Check: network-simulator-specialized-six-canary-r3-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T22:18:50.791930+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-specialized-six-canary-r3-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-specialized-six-canary-r3-20260921 -->

<!-- tool-check:network-simulator-specialized-s41-canary-r4-20260921 -->
## Tool Check: network-simulator-specialized-s41-canary-r4-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T22:20:00.112603+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-specialized-s41-canary-r4-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-specialized-s41-canary-r4-20260921 -->

<!-- tool-check:network-simulator-complete-master-fourfold-r1-20260921 -->
## Tool Check: network-simulator-complete-master-fourfold-r1-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T22:20:18.864204+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-fourfold-r1-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-fourfold-r1-20260921 -->

<!-- tool-check:network-simulator-complete-master-fourfold-r2-20260921 -->
## Tool Check: network-simulator-complete-master-fourfold-r2-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-20T23:29:43.214431+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-fourfold-r2-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-fourfold-r2-20260921 -->

<!-- tool-check:network-simulator-complete-master-fourfold-r3-20260921 -->
## Tool Check: network-simulator-complete-master-fourfold-r3-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T02:50:06.180654+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-fourfold-r3-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-fourfold-r3-20260921 -->

<!-- tool-check:network-simulator-complete-master-fourfold-r4-20260921 -->
## Tool Check: network-simulator-complete-master-fourfold-r4-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T01:42:22.497655+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-fourfold-r4-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-fourfold-r4-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T03:46:44.436170+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-source-canary-20260921 -->
## Tool Check: network-simulator-repair-wizard-source-canary-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:30:12.792686+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-source-canary-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-source-canary-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r2-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r2-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:31:57.464689+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r2-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r2-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r3-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r3-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:32:57.886722+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r3-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r3-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-debug-20260921 -->
## Tool Check: network-simulator-repair-wizard-debug-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:33:52.218217+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-debug-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-debug-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r4-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r4-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:34:58.658194+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r4-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r4-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r5-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r5-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:36:19.591456+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r5-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r5-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r6-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r6-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:40:08.604368+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r6-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r6-20260921 -->

<!-- tool-check:network-simulator-repair-wizard-canary-r7-20260921 -->
## Tool Check: network-simulator-repair-wizard-canary-r7-20260921

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T04:42:19.651002+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-repair-wizard-canary-r7-20260921\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-repair-wizard-canary-r7-20260921 -->

<!-- tool-check:network-simulator-master-20260921-r1 -->
## Tool Check: network-simulator-master-20260921-r1

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T09:25:50.279028+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260921-r1\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260921-r1 -->

<!-- tool-check:network-simulator-master-20260921-fix-targeted -->
## Tool Check: network-simulator-master-20260921-fix-targeted

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-21T11:10:15.796156+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260921-fix-targeted\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260921-fix-targeted -->

<!-- tool-check:network-simulator-master-20260922-r1 -->
## Tool Check: network-simulator-master-20260922-r1

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T15:09:52.412171+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-r1\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-r1 -->

<!-- tool-check:network-simulator-master-20260922-targeted1 -->
## Tool Check: network-simulator-master-20260922-targeted1

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:38:55.849270+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted1\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted1 -->

<!-- tool-check:network-simulator-master-20260922-targeted2 -->
## Tool Check: network-simulator-master-20260922-targeted2

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:42:24.662856+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted2\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted2 -->

<!-- tool-check:network-simulator-master-20260922-targeted3 -->
## Tool Check: network-simulator-master-20260922-targeted3

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:48:19.135246+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted3\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted3 -->

<!-- tool-check:network-simulator-master-20260922-targeted4 -->
## Tool Check: network-simulator-master-20260922-targeted4

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:52:59.556502+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted4\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted4 -->

<!-- tool-check:network-simulator-master-20260922-targeted5 -->
## Tool Check: network-simulator-master-20260922-targeted5

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:54:50.048268+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted5\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted5 -->

<!-- tool-check:network-simulator-master-20260922-targeted6 -->
## Tool Check: network-simulator-master-20260922-targeted6

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T16:55:54.277914+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-targeted6\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-targeted6 -->

<!-- tool-check:network-simulator-master-20260922-canary-r2 -->
## Tool Check: network-simulator-master-20260922-canary-r2

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T17:16:36.162479+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r2\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r2 -->

<!-- tool-check:network-simulator-master-20260922-canary-r3 -->
## Tool Check: network-simulator-master-20260922-canary-r3

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T17:53:02.688408+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r3\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r3 -->

<!-- tool-check:network-simulator-master-20260922-canary-r4 -->
## Tool Check: network-simulator-master-20260922-canary-r4

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:03:09.273354+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r4\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r4 -->

<!-- tool-check:network-simulator-master-20260922-canary-r5 -->
## Tool Check: network-simulator-master-20260922-canary-r5

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:05:40.473452+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r5\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r5 -->

<!-- tool-check:network-simulator-master-20260922-canary-r6 -->
## Tool Check: network-simulator-master-20260922-canary-r6

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:06:47.626623+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r6\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r6 -->

<!-- tool-check:network-simulator-master-20260922-canary-r7 -->
## Tool Check: network-simulator-master-20260922-canary-r7

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:21:54.121020+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r7\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r7 -->

<!-- tool-check:network-simulator-master-20260922-canary-r8 -->
## Tool Check: network-simulator-master-20260922-canary-r8

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:33:51.812414+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r8\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r8 -->

<!-- tool-check:network-simulator-master-20260922-canary-r9 -->
## Tool Check: network-simulator-master-20260922-canary-r9

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:46:08.783191+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r9\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r9 -->

<!-- tool-check:network-simulator-master-20260922-canary-r10 -->
## Tool Check: network-simulator-master-20260922-canary-r10

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T18:59:15.277261+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r10\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r10 -->

<!-- tool-check:network-simulator-master-20260922-canary-r11 -->
## Tool Check: network-simulator-master-20260922-canary-r11

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:06:16.145037+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r11\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r11 -->

<!-- tool-check:network-simulator-master-20260922-canary-r12 -->
## Tool Check: network-simulator-master-20260922-canary-r12

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:17:22.369119+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r12\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r12 -->

<!-- tool-check:network-simulator-master-20260922-canary-r13 -->
## Tool Check: network-simulator-master-20260922-canary-r13

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:24:37.002812+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r13\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r13 -->

<!-- tool-check:network-simulator-master-20260922-canary-r14 -->
## Tool Check: network-simulator-master-20260922-canary-r14

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:30:57.631051+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r14\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r14 -->

<!-- tool-check:network-simulator-master-20260922-canary-r15 -->
## Tool Check: network-simulator-master-20260922-canary-r15

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:32:24.952120+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r15\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r15 -->

<!-- tool-check:network-simulator-master-20260922-canary-r16 -->
## Tool Check: network-simulator-master-20260922-canary-r16

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:34:00.580267+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r16\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r16 -->

<!-- tool-check:network-simulator-master-20260922-canary-r17 -->
## Tool Check: network-simulator-master-20260922-canary-r17

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:42:25.367754+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r17\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r17 -->

<!-- tool-check:network-simulator-master-20260922-canary-r18 -->
## Tool Check: network-simulator-master-20260922-canary-r18

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:45:25.846618+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r18\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r18 -->

<!-- tool-check:network-simulator-master-20260922-canary-r19 -->
## Tool Check: network-simulator-master-20260922-canary-r19

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-22T19:49:07.553991+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-20260922-canary-r19\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-20260922-canary-r19 -->

<!-- tool-check:network-simulator-complete-master-80-retest-20260923-r11 -->
## Tool Check: network-simulator-complete-master-80-retest-20260923-r11

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T04:58:14.605870+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-complete-master-80-retest-20260923-r11\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-complete-master-80-retest-20260923-r11 -->

<!-- tool-check:network-simulator-master-image12-targeted-20260923 -->
## Tool Check: network-simulator-master-image12-targeted-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T06:50:11.552773+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-image12-targeted-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-image12-targeted-20260923 -->

<!-- tool-check:network-simulator-master-80-image13-20260923 -->
## Tool Check: network-simulator-master-80-image13-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T07:14:39.482531+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-80-image13-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-80-image13-20260923 -->

<!-- tool-check:network-simulator-master-targeted-functions-20260923 -->
## Tool Check: network-simulator-master-targeted-functions-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T08:45:28.611124+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-functions-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-functions-20260923 -->

<!-- tool-check:network-simulator-master-targeted-gateway-20260923 -->
## Tool Check: network-simulator-master-targeted-gateway-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T08:53:00.828702+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-gateway-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-gateway-20260923 -->

<!-- tool-check:network-simulator-master-targeted-gateway-fault-20260923 -->
## Tool Check: network-simulator-master-targeted-gateway-fault-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T08:54:57.608028+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-gateway-fault-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-gateway-fault-20260923 -->

<!-- tool-check:network-simulator-master-targeted-fault-window-20260923 -->
## Tool Check: network-simulator-master-targeted-fault-window-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T08:58:32.867452+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-fault-window-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-fault-window-20260923 -->

<!-- tool-check:network-simulator-master-targeted-fault-verified-20260923 -->
## Tool Check: network-simulator-master-targeted-fault-verified-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:00:24.156135+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-fault-verified-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-fault-verified-20260923 -->

<!-- tool-check:network-simulator-master-targeted-image14-20260923 -->
## Tool Check: network-simulator-master-targeted-image14-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:03:28.604137+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-image14-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-image14-20260923 -->

<!-- tool-check:network-simulator-master-targeted-image15-s09-20260923 -->
## Tool Check: network-simulator-master-targeted-image15-s09-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:21:43.938870+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-image15-s09-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-image15-s09-20260923 -->

<!-- tool-check:network-simulator-master-targeted-image15-s09-r2-20260923 -->
## Tool Check: network-simulator-master-targeted-image15-s09-r2-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:36:45.807915+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-image15-s09-r2-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-image15-s09-r2-20260923 -->

<!-- tool-check:network-simulator-master-targeted-image17-20260923 -->
## Tool Check: network-simulator-master-targeted-image17-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:40:04.656270+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-image17-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-image17-20260923 -->

<!-- tool-check:network-simulator-master-targeted-image17-architecture-r2-20260923 -->
## Tool Check: network-simulator-master-targeted-image17-architecture-r2-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:47:21.025410+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-image17-architecture-r2-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-image17-architecture-r2-20260923 -->

<!-- tool-check:network-simulator-master-targeted-variant-safety-20260923 -->
## Tool Check: network-simulator-master-targeted-variant-safety-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T09:54:00.021507+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-variant-safety-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-variant-safety-20260923 -->

<!-- tool-check:network-simulator-master-targeted-s20-r2-20260923 -->
## Tool Check: network-simulator-master-targeted-s20-r2-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T10:03:51.149859+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-s20-r2-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-s20-r2-20260923 -->

<!-- tool-check:network-simulator-master-targeted-reuse-fresh-20260923 -->
## Tool Check: network-simulator-master-targeted-reuse-fresh-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T10:11:38.842796+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-reuse-fresh-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-reuse-fresh-20260923 -->

<!-- tool-check:network-simulator-master-targeted-reuse-r2-20260923 -->
## Tool Check: network-simulator-master-targeted-reuse-r2-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\NETWORK_SIMULATOR_COMPLETE_MASTER_TEST_SUITE_S01_S60_80_CHECKS.md
- Source Hash: ea52cb731a9ff87ffcda1c8bf3c792c375ef63d9fead1628d6945c9bedb4807e
- Status: ACTIVE
- Last Ingest: 2026-09-23T10:14:59.122110+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\network-simulator-master-targeted-reuse-r2-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:network-simulator-master-targeted-reuse-r2-20260923 -->

<!-- tool-check:nis-ea-three-run-20260923 -->
## Tool Check: nis-ea-three-run-20260923

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\runs\ea-campaign-20260923\complete-suite-95.json
- Source Hash: 07bbedb5ebfc25eca600064a1864affb4e3da6941e1aadd4963075e0b870d6f1
- Status: ACTIVE
- Last Ingest: 2026-09-23T22:25:33.907306+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-ea-three-run-20260923\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-ea-three-run-20260923 -->

<!-- tool-check:nis-ea-two-run-20260924 -->
## Tool Check: nis-ea-two-run-20260924

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\runs\ea-campaign-20260924-two-runs\complete-suite-95.json
- Source Hash: 6a21db37dc2a6906cb4338378d482d9105b08e5b5351b3c38ddaa1f7b1095445
- Status: ACTIVE
- Last Ingest: 2026-09-24T04:27:17.850732+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-ea-two-run-20260924\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-ea-two-run-20260924 -->

<!-- tool-check:smoke-consistency-20260924 -->
## Tool Check: smoke-consistency-20260924

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\reports\smoke-consistency-20260924\suite-source.json
- Source Hash: 45d382c7975967dbdb01811e2e9cb4da7d86a714568d69da59412a80a63e7859
- Status: ACTIVE
- Last Ingest: 2026-09-24T07:21:33.376258+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\smoke-consistency-20260924\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:smoke-consistency-20260924 -->

<!-- tool-check:nis-ea-single-run-20260924 -->
## Tool Check: nis-ea-single-run-20260924

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\runs\ea-campaign-20260924-single-run\combined-source.md
- Source Hash: 0a862deeae79099b57b74d4be896568961814763fcb2d3f7d370157b497af836
- Status: ACTIVE
- Last Ingest: 2026-09-24T11:09:06.672587+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-ea-single-run-20260924\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-ea-single-run-20260924 -->

<!-- tool-check:nis-ea-independent-run1-20260924 -->
## Tool Check: nis-ea-independent-run1-20260924

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\runs\ea-campaign-20260924-single-run\complete-suite-95.json
- Source Hash: b181553a0a060310e790fe4cd7d31e5f274815e3545d0df104830f3ef4aa058d
- Status: ACTIVE
- Last Ingest: 2026-09-24T14:13:03.232615+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-ea-independent-run1-20260924\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-ea-independent-run1-20260924 -->

<!-- tool-check:nis-ea-independent-run1-20260924-exec -->
## Tool Check: nis-ea-independent-run1-20260924-exec

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\runs\ea-campaign-20260924-single-run\combined-source.md
- Source Hash: 60e1c16938d4cd90c6e1c9d415ca25139fb500a63e536cc7ab1a3ebc8a389143
- Status: ACTIVE
- Last Ingest: 2026-09-28T18:58:55.895769+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-ea-independent-run1-20260924-exec\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-ea-independent-run1-20260924-exec -->

## Prüfhinweis: Bustyp-Abdeckung (25.09.2026)

- Quelle und vollständige Einzelmatrix: [BUS_TECHNOLOGY_COMPLETENESS_AUDIT_2026-09-25.md](BUS_TECHNOLOGY_COMPLETENESS_AUDIT_2026-09-25.md) und [BUS_TECHNOLOGY_COMPLETENESS_MATRIX_2026-09-25.md](BUS_TECHNOLOGY_COMPLETENESS_MATRIX_2026-09-25.md), Quellstand `ef08e18d`.
- Geltungsbereich: Katalog, TechnologyProfile, PHY, Routing, Kapazität und Zeitplanung für alle 125 Katalogeinträge.
- Soll: TechnologyProfile als maßgebliche Quelle; fehlende technische Evidenz sichtbar und ohne fremde Ersatzrate; Kapazitäts- und Zeitfreigabe getrennt.
- Ist/Priorität: P0 für `CUSTOM`-Ratenfallback, generischen Rahmenrechner und Reifeverwechslung; P1 für fehlende Hardware-Evidenzpfade und Katalog-/Routing-Abweichung. Belege und Nachweisgrenzen stehen im Bericht.
- Offene Entscheidung: technologiespezifische Modelle und Pflichtfelder je Bus/Stack fachlich festlegen. Dieser Prüfhinweis ändert keinen Vertrag und erteilt keine Umsetzungsfreigabe.

<!-- tool-check:nis-structure-completion-20261003 -->
## Tool Check: nis-structure-completion-20261003

- Category: Tool Check
- Skill: tool-checker
- Source: I:\PycharmProjects\My_first_Network_Simulator\docs\migrations\structure-checks.json
- Source Hash: 1cc528b13efd18143d48e5f10fd9c62fcae74ef95784e513102dfad185d96f42
- Status: ACTIVE
- Last Ingest: 2026-10-04T07:58:48.263696+00:00
- Manifest: I:\PycharmProjects\My_first_Network_Simulator\.tool-checker\state\tasks\nis-structure-completion-20261003\manifest.json

Use the normalized manifest after source/rule hash checks. Re-analyze changed sources.
Perform UI checks with the available browser skill and actual browser tools.
PASS requires stored evidence and verified completion criteria.
Default presentation: PROGRESS. Percentage, status and step counters come from runtime events.
Progress rendering never invokes an LLM. Full local logs are shown only on request.
This task registration does not replace project contracts or confer new permissions.
<!-- /tool-check:nis-structure-completion-20261003 -->

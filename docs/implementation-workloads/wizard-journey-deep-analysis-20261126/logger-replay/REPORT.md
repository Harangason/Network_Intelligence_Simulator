# Vorhandener Logger und erneutes Öffnen des kleinen Projekts

26.11.2026. Status: **LOCAL_DIAGNOSTICS_VERIFIED / ORIGINAL_REPLAY_WAITING_FOR_SOURCE**.

Auftrag: bestehenden NIS-Logger für Ablaufverfolgung und Fehlerdokumentation nutzen, danach das kleine Benutzerprojekt erneut prüfen und beide Befunde als Reparaturgrundlage verbinden. Die unveränderte Wiederholung und deren erfolgreiche Simulation sind **noch nicht durchgeführt**: Der ursprüngliche Eingabetext konnte im verfügbaren Projekt-/Browserzustand nicht wiederhergestellt werden und ist beim Benutzer angefragt. Es wurde kein Ersatztext erfunden.

## 1. Logger wiederverwendet und gezielt erweitert

Bestehende Infrastruktur bleibt `frontend/src/features/agent/lib/agent-diagnostics-log.ts`, API `/api/agent/diagnostics`, Kategorien `workflow` und `error`, Dateien `backend/runtime/agent-diagnostics/workflow-status.txt` und `agent-errors.txt`. Das globale optionale Agent-Logging wurde nicht umgeschaltet. Keine neue Logdatenbank, Registry oder Ausführungszustandsmaschine.

Geänderte Anwendung: `frontend/src/features/agent/ui/agent-chat-core.tsx` und neuer zentraler Clienthelfer `frontend/src/features/agent/lib/wizard-diagnostics.ts`. Gezielte Tests: `wizard-diagnostics.test.mjs`.

Neue Diagnoseereignisse:

| Ereignis | Bedeutung und Grenze |
| --- | --- |
| wizard-readiness-changed | Beruhigter Wechsel von Schritt/Phase, Startblockern oder Busy-Gründen; Quellhash, Mengen und Reviewzustand. Kein angenommener Auftrag. |
| wizard-start-clicked / wizard-start-blocked | Klick von tatsächlich weiterverarbeiteter Startanforderung beziehungsweise lokaler Sperre unterscheiden. Eine deaktivierte Schaltfläche erzeugt keinen Klick; die Sperren werden trotzdem über readiness erfasst. |
| wizard-start-preparation-began / -finished | Begleitoperationen vor dem eigentlichen START zeitlich eingrenzen. |
| wizard-assignment-learning-began / -finished | Warten auf vorhandenes Zuordnungslernen sichtbar machen. |
| context-prepared | Ersetzt die missverständliche frühere Logbezeichnung context-submitted; protokolliert begrenzte Metadaten statt vollständigem Auftrag/Prompt. |
| wizard-command-not-dispatched | Kommando wegen bereits laufender Operation nicht gesendet. |
| wizard-command-dispatched | Sendepfad betreten, mit Aktion, Operation-ID und Revision. Noch keine Serverannahme. |
| wizard-command-accepted | Erst nach bestätigtem Receipt oder erfolgreichem normalen Conversation-Abgleich. |
| wizard-command-failed | Fehlerart, Operation/Revision, Dauer und bereits beobachteter Receipt; keine rohe Fehlermeldung mit potenziellen Prompt-/Zugangsdaten. Vorhandene fachliche Fehlerdarstellung bleibt bestehen. |

Die readiness-Ereignisse werden nach 350 ms beruhigter Eingabe dedupliziert und nach Projektwechsel nicht mehr für das alte Projekt gesendet. Quelltext wird für die neuen readiness-Ereignisse nur lokal gehasht. Bei fehlendem Web Crypto, etwa auf einem unverschlüsselten LAN-Zugang, bleiben Sperren sichtbar und der Hash wird ausdrücklich unavailable. Es wird dann kein Text als Ersatz exportiert.

Diagnoseverbindungen sind auf 2,5 Sekunden begrenzt. Die neuen begrenzten Hintergrundereignisse nutzen keepalive; ältere möglicherweise große Diagnoseobjekte behalten gewöhnliches fetch. Fehlgeschlagene neue Diagnoseübertragung meldet ausschließlich sichere Korrelationsmetadaten an die Browserkonsole. Sie startet weder einen Retry noch ein Wizardkommando und ändert keine fachliche Freigabe. Die bestehenden START-/Review-/Apply-Gates wurden nicht gelockert oder repariert.

Diese Ergänzung ist lokal geprüft, **noch nicht produktiv enthalten**. Der später auszuliefernde Stand benötigt den kanonischen Releaseweg. Die vorhandene Produktinstanz wurde für die folgende lesende Untersuchung nicht ersetzt.

## 2. Tatsächlicher zweiter Laufzeitbefund

Projekt `20261126154610191-e245725b`, wie vom Benutzer mit „das letzte angelegte Projekt“ zugeordnet. Das vorhandene Produkt wurde normal geöffnet, ohne START oder Apply.

1. Vorherige Serverbelege aus dem Elternbericht blieben erhalten: kein gespeicherter Draft, kein Wizardrequest, keine Modellobjekte.
2. Im verfügbaren In-App-Browser zeigte die normale Wizard-Wiederherstellung sowohl unter `localhost:13500` als auch unter `127.0.0.1:13500` den Namen „Neues Projekt“, eine **leere Projektbeschreibung**, leere Hinweise und keine wiederhergestellte Quelle.
3. Die regulär geöffnete fünfte Seite zeigte null Gateways, Controller, Sensoren und Aktoren. „Auftrag starten“ war deaktiviert. Sichtbare Startsperren: **„Bitte die Projektbeschreibung ergänzen.“** und **„Die verbindlichen Geräteanzahlen fehlen oder sind ungültig.“**
4. Die Produktübersicht enthält weiterhin sechs „Wird erst nach dem Start ermittelt“-Platzhalter. Der Checkout-Entwurf und das Produkt sind weiterhin zu unterscheiden.
5. Der Wizard wurde geschlossen. Kein neuer Simulationsjob, kein START/Apply, keine Datenbankkorrektur, kein Build, kein Deployment, kein Neustart und keine Bereinigung wurden ausgeführt.

Die damaligen sieben Clusterereignisse mit dem Controller und den vier Teilnehmern bestehen weiterhin. In den gesicherten vorhandenen Projektlogs stehen unverändert sieben workflow-Ereignisse und null error/question/agent-Ereignisse. Die neue lokale Instrumentierung war nicht im laufenden Produkt, daher ist dieser Browserabschnitt **kein Laufzeitnachweis der neuen Loggerereignisse**.

Wichtige Grenze: Die leere Wiederherstellung beweist nicht, wann oder warum der Text verschwand. Ein anderer Browser, ein anderes Profil oder eine andere frühere Sitzung bleiben möglich. Es wird kein gesicherter Lösch-/Persistenzfehler behauptet. Der Befund zeigt aber, dass eine globale Projekt-ID allein aktuell keine über diesen Browserzugang wiederherstellbare Originalanforderung liefert.

### Nebenwirkung des normalen Wizardzugangs, ausdrücklich erhalten

„Fähigkeiten und Wizards“ hat nicht nur eine lokale Liste geöffnet, sondern die normale Gesprächsanfrage **„Zeige mir deine Fähigkeiten.“** abgesendet. Die vorhandene Fähigkeitsantwort wurde angezeigt. Der Nachher-GET enthält deshalb current_requirement mit diesem Text und den separaten Explain-Workload `6617d00f-3e43-450b-80b1-a5b62e99f381` mit Status INCOMPLETE. Das ist kein Wizard-START und keine Modellerzeugung. Der Verlauf wurde weder gelöscht noch rückwirkend als unverändert ausgegeben.

Der anschließend verwendete, im Quellcode geprüfte Zugang „Arbeitsbereich öffnen“ nutzt die getrennte Navigation `open(action, false)`; „Auftrag im Chat starten“ wurde nicht ausgeführt. Zwei automatische Freigabeablehnungen wegen uneindeutiger UI-Zuordnung beziehungsweise als gleich eingestufter URL wurden durch lesende Prüfung von Beschriftung/Implementierung sowie tatsächlicher URL und leeren Eingabefeldern geklärt. Kein abgewiesener Auftragsstart wurde indirekt ausgeführt.

## 3. Ressourcen und Belege

Mit Adapter-/Abschlusschat `01a20983-66d8-78d3-a2b4-c6ded9c3c915` und EIP-Chat `01a11fb3-c627-7580-8623-9220505981fd` wurde ausschließlich der enge Lese-/eventuelle Autoanalyseabschnitt abgestimmt. Beide EIP-Gegenstellen meldeten eigene Nichtbelegung; das ist keine Behauptung globaler Maschinenfreiheit.

Tatsächlich gelesene Produktkonfiguration: local, `http://host.docker.internal:11436/v1`, `qwen3.5:9b`, Fastmodell `llama3.1:8b`. Vor dem Browserabschnitt: Ollama serve PID 52732, kein llama-server.exe, `/api/ps` models leer. Abschließend um **21:03:36 UTC** dieselbe Lage, siehe `provider-after-browser.json`. Keine automatische Quellenanalyse war sichtbar. Daraus wird kein Modellvergleich oder bestandener nativer Modelllauf abgeleitet.

Browserende und Übergabe wurden dem koordinierenden Chat gemeldet. Dieser hat danach einen eigenen direkten Benutzerauftrag zur einfachen normalen Simulation erhalten; dafür ist ein eigenes Projekt vorgesehen. Es ist kein Nachweis oder Ersatzlauf für dieses Benutzeroriginal. Dieser Auftrag wartet auf den genauen Originaltext und startet während jener Nutzung keine konkurrierende Inferenz.

Der geschützte PREPARED-Stack AA008 und die im anderen Chat ausstehende konkrete Archiv-/Bereinigungsentscheidung wurden nicht angetastet. Kein zusätzlicher Diagnosestack wurde als Umgehung aufgebaut. Eine spätere isolierte Wiederholung mit der neuen Instrumentierung muss über die kanonische Vorbereitung und aktuelle Quellenbindung erfolgen.

## 4. Tatsächlich ausgeführte lokale Prüfungen

| Prüfung | Ergebnis / Aussage |
| --- | --- |
| Erste sechs gezielte Loggertests | PASS; ursprünglicher Stand ohne ergänzte HTTP-LAN-Gegenprobe |
| Sieben endgültige gezielte Loggertests innerhalb der vollständigen Frontendsuite | PASS: Startsperre trotz fünf identifizierter Geräte, Hash/Quellenbegrenzung, explizite Kürzung, HTTP-LAN-Ausfall, Korrelation/503, Loggerausfall, tatsächlicher Timeout |
| Vollständige Frontendsuite am finalen Diagnosecode | **760 PASS, 0 FAIL, 0 SKIP**; `frontend-tests-final.log` |
| TypeScript, final | Exit 0; `typecheck-final.log` |
| git diff --check | Exit 0; Zeilenende-Hinweis CRLF/LF ist kein Prüffehler |
| SQL-/Backend-/Browser-E2E-/native Modell-/Releasegateprüfung mit neuer Instrumentierung | **Nicht ausgeführt**; kein entsprechender PASS |

Die erste Typprüfung fand zwölf Diagnosen, weil der vorhandene React-State `performance` die Browser-Uhr verdeckt. Die neue Zeitmessung wurde auf `globalThis.performance.now()` korrigiert; der ursprüngliche Toolausgang und seine Abschrift bleiben erhalten. Die ursprünglichen bestandenen Zwischenläufe wurden getrennt vom endgültigen Lauf gespeichert.

## 5. Gemeinsame Reparaturgrundlage aus beiden Befunden

Der erste Befund steht in `../REPORT.md`; dieser zweite Befund ersetzt ihn nicht.

| Priorität | Erste Analyse | Zweiter Laufzeit-/Loggerbefund | Erforderliche Reparatur und Abnahme |
| --- | --- | --- | --- |
| 1 | Kein angenommener START; letzte konkrete Sperre fehlte im Log | Aktuell leere Quelle und explizite Mengen-/Beschreibungsperre | Originaleingabe und Feldentscheidungen verlässlich wiederherstellen; Entwurfsverlust/Profilgrenzen untersuchen; Sperren vollständig verfolgen |
| 1 | Vorschau wechselte zwischen V, Ventil, Sensoren und fehlendem Controller | Historische sieben Ereignisse erhalten; ursprünglicher Text aktuell nicht reproduzierbar | Stabile Identitäten, keine Geräte aus unfertigen Präfixen; abhängige Entscheidungen gezielt invalidieren; Originaltext zuerst sichern |
| 1 | UI-Status vor START-Receipt; Begleitlernen davor | Neue Instrumentierung trennt Vorbereitung, Dispatch, Annahme und Fehler | Annahme zum eindeutigen Ausführungsübergang machen; Begleitlernen darf keinen unkontrollierten Startstillstand verursachen |
| 2 | Verteilt abgefragte Anschlüsse, Messgrößen, Kodierungen | Echte fünfte Seite bleibt erreichbar, Start bleibt konkret gesperrt | Eine zusammenhängende Lückenübersicht; bestätigte Entscheidungen erhalten; notwendige Fachfragen bündeln |
| 2 | Fachgeneratoren existieren; einfache Testfälle haben zusätzliche Vorbelegung | Kein gültiger aktueller Originaltext für unveränderte Gegenprobe | Den echten 2/1/2-Auftrag ohne versteckte Ersatz-JSONs über Review/Apply bis zur tatsächlichen Simulation prüfen |
| 2 | Checkout und laufendes Produkt unterschiedlich; letzter Gate-FAIL | Alte Platzhalter im Produkt erneut sichtbar; neue Logs nur lokal | Am exakt finalen Image prüfen und ausschließlich vollständigen PASS ausliefern |
| 3 | Unnötige Bedien-/Zwischenschritte | Fähigkeitsübersicht erzeugt Gesprächsanfrage und Explain-Workload | Prüfen, ob reine Navigation ohne fachlichen Auftrag möglich sein soll; bestehende Daten nicht löschen oder still überschreiben |

## 6. Anforderungen-/Nachweismatrix und offene Fortsetzung

- **Projekt/Identität:** bestehende Projekt-/Lauf-/Operationskennung verwenden; asynchrone readiness-Ereignisse nach Projektwechsel unterdrücken. Lokale Prüfung vorhanden, echter Browserprojektwechsel mit neuem Logger noch offen.
- **Rechte/Scope:** vorhandene API bleibt maßgeblich; keine neue Export-/Leseschnittstelle und keine erweiterten Rechte. Die Änderung ist keine neue serverseitige Rechteabnahme.
- **Quellen/Revision/Audit:** neue Ereignisse loggen Quellhash und Operation/Revision; der vollständige Prompt wird nicht als zusätzliche Diagnosequelle kopiert. Bestehende Belege und Fehler bleiben erhalten.
- **Idempotenz:** Diagnoseausfall wiederholt keine Operation; Receipt-Prüfung und bestehender Recoveryweg unverändert. Lokale Transportfehlerprüfung bestanden, native Wiederholung offen.
- **Fehler/Unavailable:** Logger-Timeout und Hash-Unavailable explizit geprüft. Neue Loggerereignisse dürfen keinen erfolgreichen Modell-/Simulationszustand behaupten.
- **Persistenz/Betrieb:** vorhandener Dateilogger wiederverwendet; projektbezogene vorhandene Logs separat dauerhaft als Evidenz gesichert. Eine Migration, Rotationsregel oder neue Persistenz wurde nicht erfunden. Überleben des vorhandenen Produktlogpfads bei Containerersetzung ist damit nicht neu abgenommen.
- **KI/Retrieval:** für diese deterministische Diagnose keine Modell-/Embedding-/Indexpflicht. Kein Modell geändert, geladen oder zum Test angefragt; daher kein Modellqualitätsnachweis.
- **Auslieferung:** offen. Originaltext fehlt, native Wiederholung und vollständiges Gate fehlen; geschützter vorhandener Diagnosestack bleibt erhalten. Keine neue Version oder Produktivübernahme behauptet.

Fortsetzung: unveränderten Originaltext entgegennehmen und quellengebunden sichern; aktuelle gemeinsame Belegung abstimmen; kanonischen isolierten Diagnosestand mit den Loggerbytes bereitstellen, sobald dessen Voraussetzungen geklärt sind; echten Bedienweg inklusive Startsperren/Fehlern aufzeichnen; erst daraus die fachlichen Reparaturen ableiten und gezielt plus vollständig prüfen. Die normalen SQL-, Quellen-, Review- und Releasegrenzen bleiben bestehen.

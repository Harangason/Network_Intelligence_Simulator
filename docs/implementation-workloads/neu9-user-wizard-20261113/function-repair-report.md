# Funktionsausführer vor Anschlussplanung

Status: lokale Reparatur in Validierung, noch nicht produktiv ausgeliefert. Der tatsächliche neu-9-Wizard ist weiterhin nicht abgeschlossen.

Der unveränderte native Referenzlauf hatte alle neun intern akzeptierten Funktionsentscheidungen an Aktoren gebunden. Die vorhandene endgültige Referenzprüfung hätte diese Entscheidungen abgewiesen; der interne Funktionsschritt prüfte diese Grenze jedoch noch nicht. Zusätzlich enthielt die Funktionsauswahl im UI ausschließlich Controller und ließ das vorhandene Gateway weg.

Die Reparatur verwendet dieselbe Quellen-/Profil- und Ausführerprüfung im internen Funktionsschritt und im endgültigen Review. Anschlussplanung erhält keine Sensoren, Aktoren oder unbekannten Geräte als logische Ausführer. Bestätigte Zuordnungen bleiben erhalten. Der native Kontext stellt die ausgewählten ursprünglichen Funktionsbefunde und zulässigen aktuellen Geräte zusätzlich wörtlich dar; die vollständige Originalquelle und das Inventar bleiben erhalten. Kandidaten und bestätigte Entscheidungen sind ausdrücklich getrennt.

Der UI-Selektor berücksichtigt Controller und Gateways. Das allgemeine Controller-Prädikat und damit die getrennte ECU-/Gateway-Zählung bleiben unverändert. Es entstehen keine neuen Modell-, Persistenz-, Rechte- oder Apply-Pfade.

## Bisherige Nachweise

- 307 gezielte Backend-Regressionen bestanden. Danach wurde die Darstellung der Kandidaten gegenüber bestätigten Zuordnungen präzisiert; für diese aktuelle Fassung sind 23 weitere gezielte Tests bestanden.
- TypeScript-Prüfung bestanden; scoped `git diff --check` bestanden. Ruff ist nicht installiert und wurde nicht nachinstalliert.
- Der ergänzte Browserfall prüft über normale UI-Aktionen die Auswahl und Übernahme des Gateways bei weiterhin genau einer ECU und einem Gateway. Er verwendet ausdrücklich einen typisierten Dokument-Handoff und ist kein nativer Modellnachweis. Seine Ausführung im kanonischen isolierten Release-Gate steht noch aus.
- Der native Regressionstest verwendet den unveränderten aufbewahrten Kontext des tatsächlichen fehlgeschlagenen Laufs, alle 251 Geräte, die vollständige Quelle und die konfigurierte lokale Modellrolle. Er schreibt keine kanonischen Projektdaten und ersetzt keinen UI-/Neun-Stufen-Nachweis. Seine aktuelle Fassung läuft noch.

## Weiterer nativer Befund und explizite Auswahl

Die terminale Antwort der ersten vollständigen fachlichen Gegenprobe liegt unverändert unter `native-function-clarified-context/`. Trotz der ausdrücklichen Unterscheidung von Kandidaten und bestätigten Zuordnungen wählte das Modell für jede der vier angeforderten Funktionen alle 51 zulässigen Controller/Gateways aus. Die fachliche Assertion schlug fehl; die Antwort wurde nicht in das tatsächliche Projekt übernommen. Eine zulässige Geräteart allein ist kein Beleg der richtigen fachlichen Zuordnung.

Die private native Darstellung verlangt nun `ATOMIC_SINGLE` mit einer skalaren `executor_device_id`, `ATOMIC_DISTRIBUTED` mit ausdrücklich mehreren verschiedenen Ausführern oder `COMPOSITE` mit Teilfunktionen. Die unveränderte kanonische Darstellung bleibt `ATOMIC` beziehungsweise `COMPOSITE`; NIS normalisiert ausschließlich die explizite Auswahl und erfindet keine Ausführer. Verteilte Ausführung wird nicht auf einen einzelnen Host gekürzt. Widersprüchliche Einzel-/Mehrfachfelder, fehlende Entscheidungen und doppelte verteilte Ausführer bleiben Fehler.

63 gezielte Tests dieser Fassung sind bestanden (`function-selection-explicit-initial.xml`). Die vorhandenen semantischen Assertions bleiben erhalten; native Testantworten verwenden den geänderten privaten Wire-Vertrag. Die komplette Referenz-Regression aus 34 Testmodulen und der neue native Lauf unter `native-function-explicit-selection/` laufen noch. Vor dem neuen nativen Lauf wurde außerdem die reine Probe-Darstellung an den produktiven Ausschluss des separaten leeren `communication`-Felds aus `current_candidate` angeglichen; Quelle und Inventar blieben unverändert.

Der zweite native Lauf ist inzwischen terminal: Die Auswahl ist korrekt einzeln dargestellt, aber das konfigurierte Llama wählt für alle vier Funktionen die erste ECU. Die ursprünglichen Gateway-Funktionen sind damit weiterhin fachlich falsch zugeordnet. Die unveränderte Gateway-Assertion schlägt erneut fehl; es gibt keinen nativen semantischen PASS und keine kanonische Übernahme. Weitere identische Llama-Versuche werden nicht als Reparatur wiederholt.

Eine lesende Bestandsprüfung belegt, dass `qwen3.5:9b` bereits lokal installiert ist und zum vorhandenen strikten Qwen35-Renderer-/Tokenizervertrag passt. Die ebenfalls installierte `qwen3.8:27b`-Variante meldet einen anderen Renderer und erfüllt diesen Vertrag nicht. Es wurde kein alternatives Modell geladen oder zur Generierung genutzt. Da die Projektkonfiguration ausschließlich Llama freigibt, ist der konkrete lokale 9B-Vorschlag in `model-change-proposal.json` zur Nutzerentscheidung gestellt. Die komplette Referenz-Regression läuft unabhängig weiter.

## Freigegebene und geprüfte Qwen-Hauptrolle

Der Nutzer bestätigte anschließend ausdrücklich: „Ja, 9B prüfen und bei PASS nutzen“. Der danach gestartete native Versuch mit dem bereits installierten `qwen3.5:9b` hat alle neun ursprünglichen Funktionsbefunde bestanden: acht Aufgaben am Gateway und Motorstromüberwachung auf einem Controller. Alle drei Aufrufe haben die exakten nativen Tokenprüfungen bestanden. Die vollständige ursprüngliche Quelle und alle 251 Inventargeräte blieben erhalten; es gab keine kanonischen Projektschreibzugriffe. Originalantworten und vollständiger Prüfbericht liegen unter `native-function-qwen35-trial/`.

Alle 34 Referenz-Testmodule sind abgeschlossen: 671 Tests bestanden. Nach der ausdrücklich bedingt freigegebenen und nun positiv geprüften Modellwahl wurden ausschließlich die vorhandene Projekt-Allowlist/Reasoning-Rolle und das kanonische NIS-Hauptmodell auf Qwen9 ergänzt beziehungsweise umgestellt. Llama8 bleibt Fast-Modell; lokale Provider- und No-Cloud-Regeln bleiben erhalten. 35 gezielte Konfigurations-, Release-Umgebungs- und Funktionsfälle mit Qwen9/Llama8 sind zusätzlich bestanden.

Der erste Lieferlauf wurde nach dieser neuen Nutzerentscheidung vor dem Image-Bau beendet. Sein ursprünglicher Receipt blieb ohne terminalen Status erhalten; er wurde weder in PASS noch künstlich in FAIL umgeschrieben. Prozessende und die exakte Bereinigung seiner eigenen, als `networkis.test=disposable` gekennzeichneten SQL-Testdatenbank sind separat dokumentiert. Es entstand kein veraltetes Kandidatenimage; ein anderer vorhandener Teststack blieb unberührt.

Der neue vollständige Lauf ist `delivery-ee6d2718c91a/8e3d68bd8969`, mit Quell-SHA256 `879cdcb714dc96af6710f998c28d6d85d97245ae6c16888bcd99e9ea077dd85c` und expliziter Umgebung `LOCAL_AI_MODEL=qwen3.5:9b`, `LOCAL_AI_FAST_MODEL=llama3.1:8b`. Er ist noch aktiv. Produktive Übernahme und der tatsächliche neu-9-Wizard bleiben offen; neun native Funktionsbefunde sind kein Neun-Stufen-E2E-Nachweis.

Die ursprünglichen Fehlerantworten, fehlgeschlagenen Testläufe und das korrigierte Testfixture bleiben erhalten. Das zunächst ungültige Gateway-Testfixture wurde an den unveränderten Parservertrag angepasst; Parserregeln und bestehende Zyklusassertionen wurden nicht abgeschwächt.

## Noch offen

Native fachliche Zuordnungsprüfung, vollständiges Release-Gate, exakte Produktivauslieferung, betroffener UI-Nachweis und Fortsetzung des tatsächlichen neu-9-Entwurfs bis zu allen neun gespeicherten Workflow-Artefakten einschließlich ALL-Scope-Simulation und Reload. Eine erfolgreiche Teilprüfung ist kein Abschluss des Benutzerauftrags.

# Kontextabbruch bei der tatsächlichen Anlage von neu 9

Der originale UI-Durchlauf erreichte nach 34 nativen Modellantworten die erste Anschlussplanung. NIS lehnte den vollständigen Kontext vor der nächsten Inferenz ab: Byte-Obergrenze einschließlich Reserven 137.474 bei unverändertem Maximum 131.072. Der Diagnosekontext enthält 251 Geräte und neun Funktionen, keine Ports. Dies ist kein abgeschlossener Referenzentwurf und kein Neun-Stufen-Nachweis.

Die vorhandene exakte Tokenzulassung war auf den Qwen35-Renderer beschränkt. Das projektseitig konfigurierte `llama3.1:8b` konnte sie nicht nutzen. Der echte native Zählnachweis mit dem vollständig erhaltenen Diagnosekontext ergab 54.986 Eingabe-Tokens; die tatsächliche Providerantwort bestätigte denselben Wert. Quelle, Modell, Kontextmaximum sowie 8.192 Ausgabe- und 2.048 Framing-Reserve bleiben erhalten.

Die Reparatur erweitert ausschließlich die bestehende Tokenzulassung und Hostbrücke. Ollama rendert seine durch Hash gebundene Llama-Chatvorlage über `_debug_render_only`, mit `truncate=false` und `shift=false`; der bereits geladene, eindeutig gebundene Worker liefert die tatsächlichen Token-IDs. Backend und Host prüfen unabhängig den Prompt-Hash. Vor und nach Zählung beziehungsweise Antwort bleiben Modell-, Vorlagen-, Prozess-, Binär-, Modellblob-, Kontext- und Request-Identität gebunden. Eine fehlende, unbekannte oder veraltete Bindung lässt die konservative Ablehnung bestehen. Es entsteht kein zweiter Tokenizer und keine neue Fachpersistenz.

Die technische Grundlage ist Ollama v0.33.1: [Chat-Render-only-Vertrag](https://github.com/ollama/ollama/blob/v0.33.1/api/types.go), [Render-only-Pfad](https://github.com/ollama/ollama/blob/v0.33.1/server/routes.go), [native Tokenisierung und Completion](https://github.com/ollama/ollama/blob/v0.33.1/llm/llama_server.go). Unbekannte Provider-Versionen oder Chatvorlagen erhalten keine exakte Zulassung. Ein Modellname allein genügt nicht.

## Bindung an die Projektgrundlagen

| Grundlage | Bindung dieser Änderung |
|---|---|
| Identität und Projektgrenzen | Bestehender auftragslokaler ReferenceTokenBudget; keine neuen projektübergreifenden Kontexte oder Modellschreibrechte |
| Rechte und validierte Kommandos | Tokenbeobachtung erweitert keine Review-/Apply-Rechte; kanonische Modellkommandos unverändert |
| Quellen und Revisionen | Vollständige Originaldaten und Request-Hash; Vorlagen-/Modellblob- und Implementierungshashes gebunden |
| Konflikte und Wiederholung | Auswahl vor Versand frisch gezählt, Antwort erneut gegen dieselbe Identität geprüft; Drift führt zur Ablehnung |
| Audit und Fehler | Originaler UI-Fehler und Diagnoseartefakt erhalten; fehlender Beleg bleibt Fehler, kein PASS |
| Persistenz und Invalidierung | Nur bestehender requestlokaler Ableitungscache; keine Migration, neue Fachpersistenz oder langlebige Freigabe |
| Betrieb und Wiederherstellung | Bestehende Hostbrücke und kanonischer exakter Image-Release; Produktion und Modellprovider bleiben während lokaler Prüfung unverändert |
| Embeddings/Retrieval | Nicht anwendbar: deterministische Eingabezulassung eines vorhandenen lokalen Auftrags, kein Wissensindex |

Die gezielten Mocktests prüfen Grenzen und Fehlerfälle; die nativen Nachweise prüfen den echten Provider, Worker und vollständigen Kontext. Beides ersetzt nicht den noch offenen tatsächlichen Wizard-Abschluss. Release, Produktivübernahme und anschließender UI-Durchlauf werden erst nach ihren wirklichen Nachweisen als bestanden markiert.

# neu 9: native Inventarantwort am 16.11.2026

Nach regulärem Wiederanlauf über start-networkis.ps1 sind NIS, Ollama und Hosttelemetrie erreichbar. Aktives unverändertes Release: e20f37611de59f808105820b8d2a4996c7aec6efcccdf7064e8bd6e47ade406a; Hauptmodell Qwen3.5:9b, Fast Llama3.1:8b. Kein Download und kein Cloud-Modell.

Der tatsächliche UI-Durchlauf hat die Originaldatei mit 11.578 Zeichen erneut angehängt, die 15-teilige native Dokumentprüfung abgeschlossen und 78 Befunde regulär übernommen (4 Geräte-, 9 Funktions-, 65 Anforderungsbefunde). Automotive wurde ausdrücklich ausgewählt, Architekturvariante4 ebenfalls. Verbindliche Zahlen: 1 Gateway,50 ECUs,100 Sensoren,100 Aktoren;25LIN,10CAN-FD,5Ethernet. Kanonisches Modell vor START weiterhin leer; GET-Nachweis ist gespeichert.

Die erste native Referenz-Inventarantwort bricht bei 8192 Ausgabetokens ab. Die vollständig gesicherte Antwort enthält 33.206 Zeichen und wiederholt im purpose-Feld des ersten Sensors die Phrase „Battery Status: indirekt beeinflussbar“ 172-mal. Es wurden keine unvollständigen Daten übernommen.

Ursache: reference_model_output_schema entfernt positive String-/Array-Obergrenzen aus dem generischen nativen Decoder. Die private Stufe setzt die rationale-Grenze240 bereits wieder ein, bislang jedoch keine purpose-Grenze. bound_choices setzt jetzt für den Stringzweig des nullable purpose-Felds ebenfalls240. Der öffentliche500-Zeichen-Vertrag, null, vollständige Quellen, Identitäten, Mengen, Owner- und Quellenvalidatoren bleiben unverändert. Kein Abschneiden von Modellausgaben und keine Erhöhung der8192Ausgabetokens.

Native Gegenprobe mit dem vollständigen aufbewahrten Originalquellenkontext und acht ursprünglichen Sensoridentitäten: terminale vollständige Antwort,964Ausgabetokens,174,5Sekunden,alle8Sensoren valide,keine offenen Findings. Exakte Token-Bindung geprüft. Diese isolierte Gegenprobe verwendet den historischen vollständigen Kontext; sie ersetzt nicht die erneute aktuelle78-Fakten-UI-Planung, keine Projektübernahme und keine Neun-Stufen-Abnahme.

Gezielte Regressionen sowie die übrigen31Referenz-Testmodule laufen noch. Vollständiges Release-Gate, neue exakte Auslieferung und tatsächlicher neu9-Wizard samt ALL-Simulation stehen aus. Das Produktivimage enthält diese neue Decoder-Korrektur noch nicht.

Öffentliche Converter-Referenz zur Stringlängen-Grammatik: https://github.com/ggml-org/llama.cpp/blob/master/common/json-schema-to-grammar.cpp . Die tatsächliche Eignung des installierten Providers wird durch die native lokale Gegenprobe belegt, nicht allein durch diese Referenz.

## Gebundene technische Grundlagen

Die Änderung betrifft ausschließlich ein regenerierbares privates Antwortschema und fügt weder Identitäten noch Persistenz oder Registries hinzu. Projekt-/Tenant-Scope, serverseitige Rechte, Quellenrevisionen, bestehende Commands, Operations-IDs und Apply-Konfliktkontrolle laufen unverändert über die vorhandenen Dienste; kein neuer Schreibpfad ist erforderlich. Vollständige Originalquellen und Referenzen bleiben im Kontext. Öffentliche Validierung und Fehlerzustände behalten ihre Sperrwirkung; Ausgabegrenzenfehler übernehmen weiterhin keine Daten. Der bisherige Retry-/Review-Weg bleibt zuständig. Eine Migration/Indexinvalidierung ist nicht anwendbar, da weder kanonisches Datenmodell noch Suchindex geändert werden. Audit/Recovery werden durch Originalantwort, Before/After/Diff, native Tokenbindung und den fortsetzbaren UI-Entwurf belegt. Betriebsauslieferung benötigt ein neues vollständiges PASS-Receipt für das geänderte Anwendungsimage; das bisherige Receipt wird nicht als Nachweis der neuen Änderung ausgegeben.

Alle34Referenzmodule sind abgeschlossen:184gezielte+493übrige=677PASS,0Fehler,1bestehendePydantic-Warnung. NativeGegenprobe8SensorenPASS. VollständigesRelease-Gate wird jetzt gestartet; tatsächlicherWizard-Abschluss bleibt offen.

ErstevollständigeGateRunde delivery-4295a17f3b6f/56374cec562e terminalFAIL:22957PASS,56Untertests,1FAIL,2Skip,1bestehendeWarnung in75:07. EinzigerFehler: zweiunregistrierteNISDokumente(vorGateStartangelegt11:41/11:54). OriginalReceiptundLogbleibenunverändert. KeinImagegebaut/ausgeliefert. KanonischerGeneratorhatCSV4119→4121regeneriert;allealtenÜbergängeundFremddokumentbyteserhalten,18StrukturtestsPASS. KeineAssertion-/Scopeabschwächung. VollständigeGateWiederholungfolgt, Anwendungsreparaturunverändert.

# Kommunikationsidentität und Datenherkunft

Lokaler Übernahmestand vom 02.12.2026 vor Imagebau und Releaseabnahme.
Dieser Bericht behauptet keinen vollständigen Release- oder Produktiv-PASS.

Die lokale KI konnte dieselbe Nachrichten-ID für eine Primärmessung und einen
weiteren Rückmeldewert ausgeben. Ein zweiter tatsächlicher Lauf zeigte außerdem
eine verkürzte Empfänger-ID. Die bestehende Validierung verhinderte eine
Übernahme; die Planung blieb dadurch blockiert.

Der allgemeine Decoder bindet Primäridentitäten an bestehende Messquellen und
codiert zusätzliche Schlüssel in einem getrennten Namensraum. Geräte- und
Anschlussidentitäten stammen aus dem vorhandenen Plan. Eigenständige gleiche
Werte bleiben getrennt; es gibt keine projektspezifische Mengenregel und kein
stilles Entfernen oder Umbenennen akzeptierter Nachrichten. Vorwärtsreferenzen
bleiben bis zum vollständigen Nachweis ausdrücklich partiell.

Die vorhandenen Projekt-, Rechte-, Review-, Audit- und Speicherwege werden
erweitert. Die nullable Herkunft in der bestehenden Konfiguration benötigt
keine neue Fachtabelle. Quellen- und Vertragsrevisionen invalidieren abgeleitete
Entscheidungen; alte Daten werden durch Lesen nicht verändert. Frontend und
Backend erhalten verständliche Herkunftsentscheidungen mit unveränderter
Projekt-/Quellen-/Revisionskontrolle. Interne technische Nachweise sind keine
JSON-Benutzeroberfläche.

| Anforderung | Lokaler Nachweis und Grenze |
|---|---|
| Eindeutige Identitäten ohne Datenverlust | Native Fehleroriginale als portable Fixtures; private Codec-, Duplicate- und Mehrseitenregressionen |
| Vorwärtsreferenzen und Retry | Normaler Planerpfad, offene Anfrage vor späterem Sender, Richtungsfehler und bestehende Checkpointtests |
| Quellen-/Projektgrenzen | Positive und negative Service-/SQL-Tests einschließlich Review, Reload, Replay und veränderter Quelle |
| Zusätzliche Werte bleiben prüfpflichtig | Explizite Quellenklärung, Primärmessprüfung oder reguläres Verwerfen; keine automatische Modellfreigabe |
| Lesbare Oberfläche und Wiederaufnahme | Typisierte Formulare und gespeicherter Entwurfszustand; Frontend- und Browserregressionen im normalen Prüfsatz |
| Alle zwölf Originalfälle einschließlich neu 9 | Gespeicherte erfolgreiche Simulation und Results bleiben vor Auslieferung separat nachzuweisen |
| Produktivlieferung | Vollständiger kanonischer Gate, exaktes PASS-Image, Liveprüfung sowie Commit/Push bleiben verpflichtend |

Ausgeführte lokale Vorprüfungen: Ein breiter Zwischenstand ergab 398 PASS und
13 erhaltene negative Originale. Die betroffenen Fixture-/Fehlereinspeisungen
wurden nachvollziehbar angepasst; deren 13 gezielte Nachtests bestanden.
Der anschließende allgemeine Schlüsselcodec bestand 23 gezielte Prüfungen,
einschließlich des tatsächlichen erfassten Modellfehlers und des normalen
Planer-/Anfragereferenzpfads. Diese Nachweise sind keine zwölf nativen Projekte
und ersetzen weder erfolgreiche Simulation noch Releasegate.

Kanonischer Nachlauf vor dem Sourcefreeze: 83 Backendtests und 873 Frontendtests bestanden; TypeScript beendet mit Exit0. Der gezielte echte lokale Modellnachtest bestand die gebundene Primärmess-/Identitäts-/Empfängerprüfung, lieferte jedoch nur eine partielle Seite mit einem weiterhin offenen Zusatzkanal. Das ist ausdrücklich kein erfolgreicher Gesamtprojekt- oder Simulationslauf. Die ursprüngliche Frontend-VM-Funktionsprüfung (872PASS/1FAIL) bleibt erhalten; nach Einbindung des tatsächlichen Herkunftsprüfers prüft sie zusätzlich den gesperrten unbestätigten Übernahmeweg.

## Vollprüfung und gebündelter Nachlauf

Die vollständige Backendprüfung des Commitstands 03fc2778 endete regulär mit
23.494 PASS, 30 FAIL, drei ausdrücklich übersprungenen Fällen, einer bekannten
Warnung und 97 bestandenen Subtests. Der große Routing-/Kapazitätstest mit 552
Geräten wurde vollständig ausgeführt. Vor dem Fehlerende wurde kein Image
gebaut. Originalreceipt und Protokolle unter
F:/CodexOrdner/NIS-Archive/release-gates/60dfbc8cd9a6 bleiben unverändert.

Die Befunde betreffen veraltete Test-Fehlereinspeisungen, konkrete offene
Feedback-Herkunft, fehlende Strukturzuordnung neuer Dateien und den zu frühen
Abbruch vor strukturierten Kollisionshinweisen. Es werden weder technische
Validatoren gelockert noch pauschal offene Befunde entfernt. Tatsächliche
Doppelschlüssel werden als rohe JSON-Duplikate eingespeist; über Seiten hinweg
werden wirklich bereits belegte Zusatzidentitäten verwendet. Ein zusätzlicher
unbelegter Rückmeldewert wird als eigener offener Wert erhalten, nicht als
zweite automatisch bestätigte Primärmessung ausgegeben.

Zusätzliche allgemeine Grenzgegenproben fanden den Unterschied zwischen
privater Schlüssel- und öffentlicher ID-Länge sowie eine fälschliche Begrenzung
auf 16 einzelne Quellenklärungen. Getrennte Reparaturkopien bestanden die
zugehörigen drei beziehungsweise zwei RED/GREEN-Fälle; dazu bestanden sechs
angepasste Negativmutatoren und acht präzise Herkunfts-/Befunderhaltungsfälle.
Vier zusätzliche aktuelle Kollisionsgegenproben reproduzierten das fehlende
strukturierte Retryfeedback. Die ursprünglichen Fehlnachweise bleiben erhalten.

Diese Vorprüfungen sind keine übertragene Abnahme des jetzt gebündelten
Quellstands. Kanonischer Nachlauf, vollständiges neues Releasegate, alle zwölf
unveränderten Originalprojekte bis zur erfolgreichen Simulation und aktuellen
Results sowie exakte Produktivübernahme und Push bleiben verpflichtend.


## Tatsächlicher Browserbefund zur Entwurfsspeicherung

Der zweite vollständige Gate des Commitstands 7ff20eea bestand die komplette
Backendprüfung mit 23.542 PASS, drei ausdrücklichen SKIP und 97 bestandenen
Subtests. Die Browserrunde wies anschließend einen Produktvertragsfehler nach:
Der konkrete UI-Speicherzustand enthält immer referenceOriginDraft, auch als
leeren Entwurf. Dieses Feld fehlte in der strikten serverseitigen Feldliste.
Die tatsächlichen normalen PUT-Anfragen wurden mit HTTP409 abgewiesen; dadurch
blieben Quellenannahme und Navigation blockiert. Beide Aufrufseiten werden
über den bestehenden revisionierten Intake-Service verbunden. Unbekannte
Felder oder fremde Projekte werden dadurch nicht allgemein zugelassen.

Die Prüfung bindet die realen serialisierten UI-Feldnamen an den Serververtrag
und verwendet zusätzlich zwei tatsächliche Browser-PUT-Inhalte als isolierte
API-Gegenprobe. Herkunftsentscheidungen bleiben bearbeitbare Eingaben, keine
serverseitige Fachfreigabe. Positiv-/Negativnachweise zu CSRF, Projektgrenze,
Wiederholung, Konfliktkontrolle, Reload und unveränderter Annahmeautorität werden
getrennt vom Browser-, Modell-, Simulations- und Releaseergebnis geführt.

Ein separater großer Browserfall erreichte die reale Simulation, überschritt
jedoch seine unveränderte 20-Minuten-Gesamtfrist. Der Readiness-Poll begann erst
1196,74 Sekunden nach Fallstart; ein Fehler der regulären 120-Sekunden-
Bereitschaftsfrist ist damit nicht bewiesen. Die Ursache der vorangehenden langen
API-Aufrufe bleibt bis zu einer konkreten Laufzeitzuordnung UNKNOWN. Weder
Zeitgrenzen noch Fachprüfungen werden zur Herstellung eines PASS gelockert.

Die vollständige Browserrunde endete mit 67 PASS und 71 FAIL. 67 Fehler zeigen
die gleiche Speicherablehnung im Seitenzustand; drei weitere sind durch die
tatsächlichen Netzwerkaufzeichnungen derselben Ursache zugeordnet. Dazu gehört
die Wiederaufnahme: Der leere Anfangsentwurf wurde angenommen, spätere normale
Speicherungen mit dem zusätzlichen Feld wurden abgewiesen. Der unabhängige
große Lauf scheiterte an der Gesamtfrist. Alle drei großen getrennten
Parameter-Rückkehrprüfungen bestanden; das ersetzt keinen Gesamtabschluss.

Die gezielte isolierte API-/SQL-Gegenprobe reproduzierte acht Fehler bei acht
bestandenen Negativfällen. Mit derselben gebundenen Reparaturkopie bestanden
alle 16 Fälle, ohne Fehler oder SKIP. Darin enthalten sind zwei echte erfasste
Browser-PUT-Inhalte. Beide eigenen Testdatenbanken wurden danach positiv als
entfernt bestätigt; kanonische Quellen blieben unverändert. Dies ist ein
API-/Servicebeleg, kein neuer Browser-, Originalprojekt- oder Release-PASS.

Die frische vollständige Abnahme des korrigierten Stands bleibt offen.
Kein Produktiv-PASS.


## Kanonische Speicherprüfung und Laufzeitbefund

Die Speicherkorrektur bestand 66 kanonische Backendtests in neun Dateien sowie
874 Frontendtests, TypeScript und die Diffprüfung. Ein durch das automatische
Codex-App-Update unterbrochener Backendlauf blieb als Original erhalten; sein
eigener tmpfs-PostgreSQL wurde regulär gestoppt und positiv als entfernt geprüft.
Der anschließende Backendnachlauf endete ohne Fehler oder SKIP.

Der unveränderte große Routing-/Kapazitätsfall bestand separat. Die erste
Profilaufzeichnung fehlte wegen einer abweichenden pytest-Kennung; ihr
Instrumentfehler bleibt getrennt vom fachlichen PASS erhalten. Die korrigierte,
vor Testbeginn an Datei und Funktion gebundene Aufzeichnung bestand ebenfalls.
Sie erfasste 106.853 SQL-Ausführungen und umfangreiche tiefe Kopien. Die
Profilzeiten enthalten Instrumentierungsaufwand und sind kein Hardwarebenchmark.

Die Metadatenoptimierung verwendet vorhandene getrennte Profilfeld-Abfragen.
Ein zunächst untersuchter defensiver Default-Memo-Fastpath wurde trotz bestandener
Inhaltsgegenproben nach der echten Größenmessung wieder verworfen: Die letzten
Projektsnapshots enthielten 117 beziehungsweise 141 MB, der Defaultkatalog nur
4.427 Bytes. Der zusätzliche Gesamtgraph-Guard kostete etwa zwei beziehungsweise
drei Sekunden. Diese Aufzeichnung begründet keine behauptete Katalogursache
für die gesamte Browser-Zeitüberschreitung.

Neun explizite Snapshotfälle prüfen Projektbytes, Manifest, FunctionBlock,
Quellenhash und Originalschutz. Eine getrennte technische Kopier-/Abrufgegenprobe
bleibt außerhalb der kanonischen Tests. Zwei falsche Fixture-Erwartungen
über zusätzliche Katalogkeys wurden anhand des bestehenden Identitätsvertrags
korrigiert; die ursprünglichen Fehler bleiben erhalten. Die gebundene F-
Gesamtregression bestand 134 Fälle ohne Fehler oder SKIP, einschließlich
bestehender Registry-, physischer Anschluss-, Wizard-, Export-/Restore- und
Snapshotprüfungen.

Ein sicherer unveränderter Ersatz der sequenziellen Routingfreigabe durch
Batchanlage wurde nicht belegt: Spätere Routen könnten frühere Prüfungen
beeinflussen und die Auditfolge ändern. Deshalb bleibt dieser Ablauf bestehen.
Kanonischer Nachlauf des Optimierungsbündels, die vollständige Browserrunde,
alle zwölf Originalsimulationen, exakte Produktivlieferung und Push bleiben offen.


## Einmalig erzeugter Export ohne zusätzliche Vollkopie

Das vorherige kanonische Bündel bestand 149 Fälle ohne Fehler oder SKIP,
einschließlich des unveränderten großen Modells. Die messende Beobachtung
änderte keine Testausgabe; sie erfasste nur Größen und Zeitaufwand. Die
Fallzeit von 459,365 Sekunden gegenüber einem früheren unprofilierten Lauf
von 476,05 Sekunden ist kein kontrollierter Hardwarevergleich.

RequestUnit.finish erzeugt seinen Export unmittelbar vor dem Staging frisch
und verwendet ihn einmalig. Die interne Projektionsmethode darf ausschließlich
dieses eigene Exportobjekt konsumieren. Die öffentliche stage_snapshot-Methode
behält ihre vollständige defensive Kopie und verwendet danach denselben
Projektionskörper. Hash, Pfade, Manifest, FunctionBlock, Transaktion und
Wiederherstellung bleiben im bestehenden Speicherweg; es gibt keinen Cache,
keinen zweiten Store und kein neues Dateiformat.

Die neuen echten isolierten SQL-Gegenproben müssen die Objektidentität mit
dem tatsächlichen Export, die Gleichheit mit der öffentlichen defensiven
Projektion sowie unveränderte Datenbank-/Workflowquellen und Rollback prüfen.
Dieser letzte interne Nachlauf und die vollständige Release-/Original-/
Produktivabnahme stehen vor der Auslieferung noch aus.


## Finaler lokaler Nachlauf des internen Exportpfads

Der kanonische Nachlauf bestand nach einer korrigierten Testadapterannahme
alle 60 Fälle ohne Fehler oder SKIP. Die erste Runde mit 59 PASS und einem
FAIL bleibt erhalten: Der In-Memory-Stageadapter gab POSIX-Pfade zurück,
während der echte Windows-Speicherweg native relative Pfade erzeugt. Die
Projektbytes und ihr Hash waren bereits gleich. Der Adapter verwendet jetzt
denselben vorhandenen Pfadvalidator; keine Gleichheitsassertion wurde entfernt.

Der erfolgreiche Nachlauf prüft echte Exportobjektidentität, die defensive
öffentliche Projektion, FunctionBlock-/Manifest-/Dateiinhalt, unveränderte
Datenbank- und Workflowquellen, Wiederherstellung sowie Fehlerrollback.
Sein eigener PostgreSQL wurde positiv als entfernt bestätigt. Die 874
Frontendtests und TypeScript betreffen die unveränderten UI-Bytes dieser
Fassung; die vollständige Releaseprüfung wiederholt die vorgeschriebenen
Prüfungen am abschließenden Commit.

Dieser lokale Stand ist weiterhin kein Browser-, Originalprojekt-,
Release- oder Produktiv-PASS. Alle zwölf unveränderten Originalfälle
einschließlich neu 9, gespeicherte erfolgreiche ALL-Simulation und aktuelle
Results, exakte PASS-Image-Übernahme sowie Commit/Push bleiben verpflichtend.


## Gebündelter Nachlauf zu den tatsächlichen Browserbefunden

Das komplette Gate7e836143f38d auf Commit008a5b50 endete am02.12.2026 um19:31UTC
negativ, bei unveränderten Quellen/Tests/Git. Backend23567PASS/3SKIP/97Subtests,
Browser129PASS/9FAIL. Die kleine Neuanlage, gespeicherte Wizard-Wiederaufnahme,
der große50/250/250-Fall mit Simulationsneustart(17,6min), alle drei großen
Rücksprungprüfungen und AMEND-Fälle bestanden. Diese virtualisierten/teilweise
kontrollierten Prüffälle sind keine native Abnahme der zwölf Originalquellen.

Die neun Browser-Erstfehler betrafen veraltete Tabellen-/Feld-/Regionsselektoren,
einen falsch verschachtelten Kartenlocator sowie zwei legitime leere Herkunftslisten
im exakten Accept-Mockvertrag. Die angepassten Tests behalten konkrete Mengen,
Requestinhalte, Anschluss-/Cluster-/Persistenzprüfungen, passive Quellenbearbeitung
und Abbruchbedingungen bei. Nicht erreichte Folgeassertions bleiben neu auszuführen.

Zusätzlich bestätigte die reale Oberfläche eine doppelte Aktor-Erkennung aus
derselben Rollennennung. Eine reine Gegenprobe zeigte dasselbe Problem bei einem
Sensor. Die lokale Extraktion bindet die implizite Erkennung nun an die ursprüngliche
Textposition, dieselbe Rolle, eine belegte Einzelmenge und denselben literalbenannten
Alias. Andere literale Erkennungswege, andere Rollen, wiederholte Nennungen,
abweichende Mengen und Satzgrenzen verhindern eine unbelegte Zusammenführung.
Umlaut- und UTF16-Offsets erhalten den Originaltext; der bestehende Normalizer
und die branchenübergreifenden Quellen-/Raumkontexte bleiben erhalten.

Es gibt keine neue Registry, Fachpersistenz, Migration, Modellrolle oder Freigabe.
Bestätigte Referenzmodelle werden weiterhin vor dieser lokalen Heuristik über den
bestehenden Pfad aufgelöst; kanonische bestehende Modelle werden nicht umgebaut.
Rechte, Review, Audit und serverseitige Fachvalidatoren bleiben unverändert.
Ein benannter Antrieb und ein getrennt genanntes Funktionsobjekt werden ohne
Identitätsbeleg nicht verschmolzen. Die ursprüngliche zusätzliche Testannahme einer
Gesamtmenge1 erwies sich dort bereits am unveränderten Ausgangsstand als unbelegt:
Die Quelle zählt einen Antrieb und ein Ventil, der Parser meldet2. Die negative
Gegenprobe bewahrt beide Befunde und diese Menge; Originale und Korrekturbegründung
sind getrennt erhalten, die App wurde für dieses Testorakel nicht verändert.

Der gezielte F-Nachweis nutzt die tatsächlichen reinen Frontendfunktionen und
vorhandenen Abhängigkeiten: Original2PASS/1FAIL, Kandidat3PASS/0FAIL in drei
Gruppen mit14Quellvarianten, einschließlich getrennter Teilnehmer/Rollen/Mengen
und Umlaut/Emoji. Er ist kein Browser-, Modell-, Simulations- oder Release-PASS.
Vor Produktivübernahme bleiben die kanonische lokale Regression, der vollständige
Gate auf dem neuen gebündelten Commit und alle zwölf erfolgreichen nativen
Originalsimulationen samt aktuellen Results und genauer Produktionsbindung Pflicht.

Unveränderliche lokale Originale und genaue Folgebelege:
`user-annotations-general-repair-20261201/communication-value-origin-repair-20261201/`
unter dem Auftragsevidenzordner, insbesondere `fullgate-7e-terminal-evidence-20261202.json`,
`occurrence-alias-candidate-20261202/attempt02-oracle-correction/` und
`FINAL_GATE_7E_BROWSER_REPAIR_PLAN.md`. Dieser historische Vorabbericht ersetzt
keinen späteren PASS-Beleg und keine bestätigte laufende Produktversion.

## Nativer Nachlauf am 03.12.2026 und Korrekturstand 1.2.3

Der vollständige Gate D9 hat den Commit `11fc1bd6` mit Version 1.2.2 bestanden:
882 Frontendprüfungen, 23567 Backendprüfungen sowie 97 Subtests und drei explizite
Skips, 138 Browserfälle und beide HTTP-Abnahmen mit vollständigem ALL-Scope.
Dieser unveränderte Beleg gilt nicht für die nachfolgende Produktänderung.

Der erste unveränderte Originalfall wurde anschließend im tatsächlichen isolierten
Browser auf genau diesem Image ausgewertet. Intake und Quellenbindung waren
gespeichert; der Geräteplan scheiterte auf einer fortgesetzten Kommunikationsseite.
Die Quelle blieb unverändert. Zwei bereits angenommene zusätzliche Nachrichten
wurden korrekt zurückgewiesen, aber die konkrete Korrekturrückmeldung fehlte:
Das native Schema darf das ungenutzte Feld `communication` weglassen. Der Decoder
behandelte dies als leeres Feld, die vorgelagerte Feedbackerkennung verwendete
eine abweichende Prüfung. Beide Pfade verwenden jetzt dieselbe leere Vorgabe.

Eine einzelne echte qwen3.5:9b-Stufenprüfung mit der ursprünglichen Fehleranfrage
und der ergänzten kanonischen Kollisionsrückmeldung lieferte eine abgeschlossene
Seite mit zwei leeren Platzhaltern für die bekannten Nachrichten. Der Decoder
zählte diese bislang ebenfalls als neue Identitätsbelegung. Nur nichtleere Werte
deklarieren jetzt neue Nachrichten. Ein leerer Platzhalter widerruft keinen
vorhandenen Request; tatsächliche Existenz, Gegenrichtung, neue ungenutzte
Anfrageplätze, Syntaxgrenzen und aktive Kollisionen werden weiterhin geprüft.
Die reine lokale Wiederprüfung derselben tatsächlichen Antwort ergibt null neue
Nachrichten, fünf unveränderte vorhandene Nachrichten und unveränderte offene
Fachfragen. Sie enthält keinen neuen Modellaufruf und keine Projektfreigabe.

Nachweise sind getrennt erhalten: erste Regression 8 PASS/2 erwartete FAIL für
das fehlende Leerfeld; nach der ersten Korrektur 88 PASS. Die erweiterte Prüfung
ergab 106 PASS und zwei Fehler der neuen Transportfixture an einer überfüllten
Vierer-Seite. Die Fixture verschiebt nun eine tatsächlich weitere Nachricht über
die normale unvollständige Seite auf den nächsten Aufruf und prüft deren vollständige
Rückgabe; alle neun Nachrichtendefinitionen und alle Kollisionsassertionen bleiben
erhalten. Der gezielte Nachlauf dieser zehn Fälle ist PASS. Die übrigen 98 Fälle
blieben unverändert und bestanden bereits auf demselben Produktcode. Dies ist
kein einzelner vollständiger 108-Fälle-PASS-Lauf und kein vollständiges Releasegate.

Der gescheiterte PREPARED-Stack `df4d5dbd532b` wurde einschließlich Datenbank,
Dateien und nativen Antworten archiviert. Die kanonische Datenbankwiederherstellung
und die unabhängige Datei-/Inhaltsprüfung sind belegt. Nach ausdrücklicher
Nutzerzustimmung wurden ausschließlich seine zwei Container, sein leeres Netz
und sein unreferenziertes Volume regulär entfernt. Images, Originalreceipt und
Produktionsidentitäten blieben erhalten.

Alle Originalfehler, Kontroll-/Nachtestbelege und die tatsächlichen Modellantworten
liegen unverändert im lokalen Auftragsevidenzordner unter
`communication-value-origin-repair-20261201/native-optional-envelope-repair-20261203/`.
Version 1.2.3 benötigt einen neuen kanonischen Gate und die zwölf vollständigen
Originalabnahmen bis zur gespeicherten erfolgreichen Simulation und sichtbaren
Results. Diese Ziele und die anschließende exakte Produktivlieferung sowie Push
bleiben offen; die bisherige Produktion enthält diese Korrekturen noch nicht.


## Ergänzung 03.12.2026: Schema und belegte Zusatzidentitäten (1.2.4)

Der echte neue Originalfall01 auf 1.2.3 ist erneut an einer bereits vergebenen Zusatzidentität gescheitert. Das konkrete Kollisionsfeedback war diesmal vorhanden. Ursache des erneuten Modellverhaltens bleibt unbekannt; belegt ist eine Vertragsabweichung: Das private Antwortschema erlaubte aktive Werte unter bereits belegten extra:<Schlüssel>-Identitäten, die der vorhandene strikte Decoder zwingend ablehnt.

Das vorhandene Schema bindet syntaktisch zulässige belegte Zusatzschlüssel jetzt optional an null. Es benennt oder ersetzt keine Identität und übernimmt keine abgewiesene Zeile. Freie neue Schlüssel, unbelegte Schlüssel mit primärähnlicher Schreibweise, echte seitenübergreifende Anfragebezüge, die gemeinsame Vier-Nachrichten-Grenze und sämtliche bisherigen Decoder-/Fachprüfungen bleiben erhalten. Es entstehen keine zusätzliche Registry oder Persistenz und keine neue Modellrolle. Quelle, Rechte, Modelloptionen, Byteguard, Kontextgröße und Wiederholungsgrenze wurden nicht geändert.

Die neue echte Gegenprobe auf dem zuvor unveränderten Produktcode war RED (ein erwarteter Testfehler). Nach dem kleinen Schemafix bestanden 90 gezielte Integrations-/Mocktransportregressionen ohne Fehler oder Skip. Ein anfänglicher Nachlauf wurde vor jeglichem Testkörper wegen eines falsch geschriebenen Testpfads beendet; sein Exit4 und alle Originalfehler bleiben erhalten. Die Testdatenbank wurde regulär entfernt und ihre Absenz bestätigt.

Der einzelne echte qwen3.5:9b-Nachtest verwendete die vollständige erhaltene Eingabe des fehlgeschlagenen Requests und dieselben Modelloptionen. Nur das aus dem angewandten kanonischen Schema-AST erzeugte Belegungsfragment wurde geändert. Die Antwort bestand Schema und Identitätsdecoder: 2 neue Zeilen, Seite abgeschlossen=True, 5 offene Befunde erhalten. Die bestehende Stellkodierungsprüfung wies beide neuen Befehlszeilen anschließend korrekt ab; die bisherigen Kommunikationsdefinitionen blieben erhalten. Der tatsächliche Einzelaufruf endete deshalb negativ. Ein weiterer Produktdefekt als Ursache dieser Modellkodierung ist nicht belegt; der reguläre begrenzte Korrekturpfad ist im nächsten vollständigen Wizardlauf zu prüfen. Das ist kein vollständiger Projekt- oder Simulationsnachweis.

Belegbasis außerhalb des Git-Produktinhalts: native-optional-envelope-repair-20261203/known-extra-schema-repair-20261203, green-regression/control.json, native-occupied-schema-probe/assessment.json und unabhängige Terra-Quellenreviews. Der vorherige vollständige Gate4e20793b38d7 bleibt FAIL: Browser133 überschritt die unveränderte Gesamtfrist von1200s; die übrigen137Browserfälle bestanden, die nachgelagerten HTTP-Gates liefen nicht. Keine Frist- oder Assertionssenkung und kein alter PASS-Transfer. Alle zwölf ursprünglichen erfolgreichen Modell-/Simulationsläufe, erneutes vollständiges Gate, exakte Produktübernahme und origin/main-Push sind weiterhin offen. D028 wurde vollständig gesichert, tatsächlich isoliert wiederhergestellt, unabhängig anhand der Archive geprüft und nach spezifischer Nutzerzustimmung regulär stillgelegt. Images und Produktion blieben erhalten.

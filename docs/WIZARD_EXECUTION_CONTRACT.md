# Verbindlicher Wizard-Ablauf und Regressionsschutz

## Projektgebundener Eingabeentwurf und Wiederaufnahme (27.11.2026)

Ein angelegtes Wizardprojekt besitzt bereits vor START einen versionierten
Eingabeentwurf im bestehenden Conversation-Projektzustand. Quellen, Feldentscheidungen,
Auswahlen und letzter Wizardschritt werden dort über serverseitige Projektrechte,
CSRF-Sitzung, Transaktion und Audit gespeichert. Operations-ID und erwartete Revision
verhindern doppelte Wirkungen und stilles Überschreiben durch andere Fenster.
Ein Eingabeentwurf erteilt keine Modell-/Vorschlagsfreigabe und startet keinen Worker.
Auch bearbeitete Herkunftsentscheidungen gehören in diesen Entwurf. Der Speicherweg
prüft ihre bekannte Feldstruktur, Projekt-/Quellenbindung und Nachrichtenzugehörigkeit.
Eine gespeicherte Auswahl ist keine Annahme eines Referenzentwurfs: Der vorhandene
Annahmebefehl prüft weiterhin den aktuellen serverseitigen Entwurf, seine Revision,
Quellen und Fachbefunde. Wohlgeformte alte Eingaben bleiben zur erneuten Prüfung
lesbar; sie erteilen keine Freigabe für einen neueren Entwurf.
Nach START bleiben Ausführung und Revision ausschließlich über die bestehenden
Wizardkommandos autoritativ; spätere editierbare Eingaben sind zusätzlich an diese
Anforderungsrevision gebunden. Verspätetes Speichern vor START darf sie nicht ersetzen.

Galerie und direkter Projektlink öffnen einen vorhandenen unvollständigen Wizard
am gespeicherten Schritt. Beim Wiederöffnen wird keine neue Quellenanalyse oder
automatische Fortsetzung ausgelöst. Benutzer können die Auswertung ausdrücklich
fortsetzen. Abgeschlossene Ausführungen führen zum Modell. Ladefehler sind keine
leeren Projekte; Speicherfehler bleiben sichtbar und Schließen/Navigieren wartet
auf die Speicherung. Der Browsercache ist ergänzende Wiederherstellung, nicht die
einzige Projektquelle. Ein lokaler Altentwurf wird nur bei fehlendem Serverentwurf
unter der normalen Revisionskontrolle übernommen. Keine neue KI-/Embeddingpflicht.

Große Entwurfsinhalte werden weder in Galerie/Entry-Metadaten noch normalen
Conversation-Abfragen dupliziert. Reine Wiederaufnahme muss ohne Inferenz möglich
sein. Der Nachweis umfasst einen neuen Browserkontext und einen regulären Neustart
der isolierten Anwendung; produktive Datenbanken bleiben als Testziel verboten.

Grundlage: Stabilitätsbefund vom 14.09.2026 und anschließende Nutzerfreigabe.
Gilt für Auftragsdialog, Chattransport, Python-Agent, MCP-Fachdienste,
Vorschläge, Projektzustand und Releaseprüfungen. Die Fachverträge für
Kommunikation, räumliche Zuordnung und Netzbenennung gelten zusätzlich.

## Quellengebundene Gerätemengen und Basisangaben (01.12.2026)

Schritt 1 zeigt Basisangaben als Gerätezahlen; Gerätetypen werden weiterhin aus
der Originalquelle ermittelt und im Cluster geprüft oder angepasst. Die Auswahl
der Kommunikationstechniken und ihre erste Mengeneingabe gehören in Schritt 2.
Leere Eingaben bleiben offen; eine belegte Null ist ein bekannter Wert. Schreiben,
Navigation und Wiederaufnahme starten keine Quellenanalyse. Der Quellenknopf
bestätigt die Eingabe ausdrücklich; spätere Entscheidungen bleiben davon getrennt.

Der gemeinsame Quellenparser erhält Originalzeichen, Fundstellen und Systemkontexte.
Er unterscheidet installierte Einzelaufzählungen von Typen, Beispielen, Alternativen
und Anforderungen. Eine kleine LLM darf für einen belegten Listeneintrag eine
Geräteinstanz mit Anzahl eins vorschlagen oder seine Art/Menge offenlassen; der
normale Reviewweg bleibt maßgeblich. Eine Wortliste allein beweist keine Fähigkeit.

Mengenbefunde tragen Quellenhash und Parserrevision. Widersprüche werden nach
Gerätefamilie und Quellenbereich geklärt, nicht durch Maximalwerte oder globale
Summen verdeckt. Die aktuelle serverautorisierte Projektidentität, sämtliche
ursprünglichen Belege und ausdrücklich gewählte Listenmitglieder werden gebunden.
Unklare Bereichsüberschneidungen bleiben UNKNOWN; offene Kategorien verwenden die
bestehenden Geräterückfragen. Legacybefunde erhalten keine neue ungebundene
Gesamtmengenautorität. Rohbefunde bleiben erhalten; nur die abgeleitete Planungsmenge
verwendet bestätigte Entscheidungen. Gesamtsollwerte werden auf das Gesamtinventar
geprüft, nicht als Gleichheitsbedingung auf jedes einzelne Generierungsprofil.

Entwürfe und Entscheidungen nutzen bestehende Conversation-/Intake-Persistenz,
Revisionskontrolle, Projektrechte und Audit. Es entsteht keine zweite Fachablage.
Quellenänderungen invalidieren die gebundenen Entscheidungen. Gerätezahl, Funktion,
physischer Ort und Kommunikationsanschluss bleiben unabhängige Fachangaben; die
bestehenden Cluster-, Freigabe-, Preflight- und Simulationsgates bleiben erhalten.
Technische Prüfdetails werden als beschriftete Angaben und Tabellen dargestellt,
große Sammlungen vollständig durchblätterbar. JSON bleibt internes Transportformat.

## Auftrag und Steuerung

1. Ein bestätigter Auftrag besitzt Projekt-ID, Lauf-ID, vollständige Eingabe,
   Zielschritt und unveränderliche Revision. `START` speichert diese Angaben
   gemeinsam mit Gespräch und Ausführung. Scheitert die Speicherung, darf
   kein davon unabhängiger Agentenlauf starten.
2. `CONTINUE` verwendet die gespeicherte Eingabe und das gespeicherte Ziel.
   Die Formulierung der sichtbaren Chatnachricht steuert weder Ziel noch
   Freigaben. `AMEND` erzeugt eine neue Revision und erhält Ursprung und
   Ergänzungen. Eine Ergänzung gilt nicht als Freigabe neuer Vorschläge.
3. Eine Operation besitzt eine eindeutige ID. Wiederholung derselben Operation
   hat dieselbe Wirkung; dieselbe ID mit anderen Eingaben wird abgelehnt.
   Dazu zählen auch Frage-ID und ausgewählte Optionen. Der Server bestätigt
   die Annahme ausdrücklich. Ein HTTP-Sendeversuch allein ist keine Annahme.
4. Ausführungszustand und Auftragsrevision werden ausschließlich über dafür
   vorgesehene Backendkommandos geändert. Allgemeine UI-Kontextänderungen
   dürfen einen modernen Wizardlauf nicht überschreiben. Veraltete
   Revisionen dürfen weder Änderungen freigeben noch einen neueren Auftrag
   beenden oder abbrechen.
5. Nur der aktuelle Ausführungsbesitzer darf Fortschritt melden. Verspätete
   Heartbeats/Antworten dürfen abgeschlossene, blockierte oder abgebrochene
   Zustände nicht wieder auf laufend setzen. Wiederanlauf aktualisiert
   Ausführung und Gesprächsreservierung konsistent. Die unterstützte lokale
   Bereitstellung hat einen Backendprozess; mehrere unabhängige Backend-
   Instanzen benötigen eine gesondert geprüfte Besitzkoordination.

## Entscheidungen und Fachobjekte

6. Strukturierte Rückfragen werden mit gespeicherter Frage-ID, Status und
   Options-IDs dargestellt und beantwortet. Anzeigeprosa ist keine Auswahl-ID.
   Reload lädt offene Fragen und Entscheidungen aus dem Projektzustand.
7. Vorschläge beziehen sich auf alle relevanten Quellrevisionen und die
   Generatorversion. Unveränderte Wiederholung erzeugt keinen neuen Entwurf.
   Ein Nachfolger kennzeichnet die vorherige Fassung als abgelöst; eine alte
   Freigabe darf nicht auf die neue Fassung übertragen werden. Auch ein
   ungültiger Vorschlag bleibt mit seinen konkreten Befunden nachvollziehbar.
8. Logische Funktion/Kommunikationsschnittstelle und physischer Anschluss
   werden gemeinsam anhand des tatsächlichen Transportwegs aufgelöst.
   Der letzte Gatewayabschnitt bestimmt den Empfangstransport. Unbekannte
   oder mehrdeutige Bindungen bleiben Befunde. Es werden keine Empfänger,
   Gatewayfähigkeiten oder Kodierungen erfunden, um Validierung zu bestehen.
9. Signalunterauswahl verkleinert keinen bestehenden physischen Frame.
   Payloadgrenzen gelten pro tatsächlich durchlaufenem Transportabschnitt.
   Unabhängige Busauslastungen dürfen nicht zu einer fiktiven Auslastung
   eines einzelnen Busses addiert und dagegen freigegeben werden.
10. Jeder blockierte Schritt zeigt Ursache, betroffene Objekte und mögliche
    nächste Handlung. Freigaben laufen durch das vorhandene Review-/Apply-
    Verfahren. Ansichten lesen und schreiben stets das zum Auftrag gehörende
    Projekt; ein Wechsel des aktiven Projekts ist keine Umhängung des Auftrags.

### Branche und Technik erhalten

Die explizite Branche des aktuellen Auftrags bleibt in Parser, Geräteauswahl,
Generator und Vorschlag verbindlich. Technologievorkommen wie CAN oder Ethernet
sind kein Beweis für Automotive. Ohne passende bestätigte Technologievorgabe
oder freigegebenes Branchen-Default dürfen fehlende Anschlüsse keine Ersetzung
durch CAN, LIN oder Automotive-Ethernet auslösen. Nicht unterstützte Anschlüsse
bleiben klärungsbedürftig. Bekannte Technologien werden über ihre
Registeridentität aufgelöst. Bestätigte Geräteanzahlen und konkrete Gerätearten
(etwa Ventile) dürfen nicht mit fachfremden Vorlagengeräten aufgefüllt werden.

## Abnahme und Auslieferung

11. „Bis Schritt 9 geprüft“ erfordert alle neun erwarteten Schritte und deren
    tatsächlich gespeicherte Artefakte zu passenden Quellrevisionen. Der
    gesamte bestätigte Testumfang bleibt erhalten. Eine erforderliche
    Freigabe darf im E2E über reguläre UI-Aktionen erfolgen. Simulierte
    Schreibantworten, direkt gesetzte Erfolgsstatus oder nachträglich
    reparierte erzeugte Testdaten sind kein vollständiger E2E-Nachweis.
12. Datenbanktests laufen ausschließlich in isolierten Testdatenbanken und
    expliziten Projektkontexten. Der Launcher `scripts/run-isolated-tests.py`
    stellt eine Wegwerf-PostgreSQL-Instanz bereit; pytest verweigert
    Produktdatenbanken vor Testmodulimporten.
13. `scripts/run-release-gate.py` verbindet Typ-, Frontend-, Backend-, Browser-
    und HTTP-Prüfungen mit einem unveränderlichen Kandidatenimage. Die
    Bereitstellung über `scripts/deploy-verified-release.py` akzeptiert nur
    einen vollständigen erfolgreichen Nachweis für genau dieses Image.
    Vorbereitete Entwicklungsstacks sind ausdrücklich kein Release-PASS.
14. Pflichtfälle sind kleiner vollständiger Auftrag, gespeicherter aktueller
    Großauftrag, Interface-/Framefehler, Rückfragen, veraltete Revisionen,
    doppelte Operationen und Wiederaufnahme. Ein historischer Erfolg belegt
    keine spätere geänderte Quelle. Warnungen sind fachlich auszuwerten;
    fehlende Artefakte und technische Ausführungsfehler sind kein Erfolg.

Konkrete Testausführungen und Grenzen werden im jeweiligen Abnahmebericht
festgehalten. Dieser Vertrag allein behauptet keine bestandene Prüfung.


## Gespeicherte Parameterprüfung (Nutzerauftrag 2026-11-05)

Alle 125 bestehenden Technologien und ihre aktuellen Katalogwerte wurden vom
Nutzer ausdrücklich geprüft. Die jeweiligen `review.json` speichern diese Werte
mit dem Fingerprint der nativen Parameterfelder und dem Prüfzeitpunkt. NIS übernimmt
unveränderte Werte ohne erneute Parameterabfrage. Änderungen an Kommunikationswerten
invalidieren nur die betroffene Technologie; eine explizite Bestätigung des neuen
Werts bleibt über die vorhandene Parameter-API gespeichert. Neue oder geänderte
Profile erben keine veraltete Freigabe. Unbekannte Referenzen werden nicht erfunden;
die Katalogprüfung ist kein Geräte-, PHY- oder Konformitätsnachweis.

Geräteanschluss-, Messgrößen- und Stellbefehlauswahl verändern die Metadaten des
Entwurfs, nicht dessen Quellidentität. Bereits geprüfte Systemzuordnungen, Busnamen
und manuelle Stückzahlen bleiben dabei erhalten. Der letzte Eingabeschritt führt
mit „Weiter“ zur Statusübersicht. Nur „Auftrag starten“ prüft sämtliche Startsperren.

Eine erneute Prüfung nach einer Profiländerung muss durch das reguläre Speichern
der aktuellen Projektwerte abschließbar sein. Die Wertebestätigung enthält die
aktuelle Profilrevision; alte Bestätigungen werden nicht als neue Prüfung gewertet.
Eine solche Projektbestätigung erteilt keine globale Katalog- oder PHY-Freigabe.

## Vorschau vollständiger Beispieldokumente

Eine gegliederte Beispielquelle bleibt vor der Übernahme typisierter Dokumentbefunde
eine Quelle mit genanntem Sollumfang. Die reine Wizard-Vorschau darf daraus weder
lexikalische Textfunde noch ergänzte Branchentemplates als konkrete Geräte ausgeben
und keine gerätebezogenen Anschlussfragen daraus ableiten. Sie führt stattdessen
zur vorhandenen lokalen Dokumentauswertung und Quellenprüfung.
Stückzahlantworten ohne typisierte Befunde ersetzen diese Prüfung nicht.

Die vollständige Oberfläche des Geräteumfangs bleibt auch für ungeprüfte
Beispielquellen wie „neu 9“ sichtbar: Funktionszuordnung, Stückzahlen,
Kommunikationssysteme und Systemcluster werden nicht durch einen Hinweis ersetzt.
Fehlende geprüfte Befunde erscheinen als offene Zustände, nicht als erfundene
Teilnehmer. Die vorhandene Dokumentauswertung, Quellenübernahme und
Referenzplanung sind auch direkt in diesem Schritt bedienbar. START bleibt bis
zur vollständigen Prüfung gesperrt. Die Analyse startet ausschließlich nach ausdrücklicher Quellenübernahme.

Vollständiger Quelltext und ausdrücklich genannte Sollzahlen/Technologien bleiben
erhalten. Geprüfte Dokumentbefunde und angenommene Referenzentwürfe verwenden ihre
normalen vorhandenen Wege. Kurze eindeutige strukturierte Aufträge und bereits
bestätigte Erzeugungsaufträge behalten ihren Ablauf. Das Anzeigen bereits geprüfter Quellen löst keine erneute Analyse oder
Projektmodelländerung aus.


### Verbindliche Originalquelle und optionale Ergänzungen (17.11.2026)

Eine im Wizard angegebene Datei oder Textquelle bleibt die vollständige Grundlage
für Geräte, Funktionen und Umfang. Wörter wie „Beispielprojekt“, Überschriften oder
Moduszeilen innerhalb der Quelle aktivieren keine Beispielvorlagen. Ohne separat
geprüfte und übernommene Referenzannahmen startet der Wizard im REAL_PROJECT-Modus.
Die vollständige Quellenanalyse und Prüfung erkannter Angaben bleiben erforderlich;
fehlende Gerätefunktionen oder Zuordnungen werden nicht automatisch erfunden.
Optionale Referenzergänzungen stehen ausschließlich bei den Projektanmerkungen.
Ausführende Controller/Gateways werden bei tatsächlich erkannten Funktionsbefunden
im Geräteumfang zugeordnet; eine leere große Erklärungskarte entfällt.
Der Technologiekatalog bleibt vollständig sichtbar und durchsuchbar. Suche ändert
keine Auswahl oder Freigabe; nicht ausführbare Profile bleiben entsprechend gesperrt.

### Fachliche Ausarbeitung einer Originalquelle (17.11.2026)

Nach ausdrücklicher Auswahl von „Geräteplan aus Quelle erstellen“ arbeitet der
vorhandene zentrale Entwurfsplaner die vollständig geprüften Quellenanforderungen
im REAL_PROJECT-Modus aus. Der Zugang verlangt keine Beispielvorlage oder
Referenz-Checkbox. Stückzahlen, belegte Werte und bestätigte Zuordnungen bleiben
verbindlich. Neue Details sind begründete prüfbare Auslegungsannahmen, keine
Originalbelege oder Hardwarequalifikation. Die bestehende Entwurfsrevision,
Quellen-/Katalogbindung, Prüfung und Übernahme gelten unverändert. START behält
REAL_PROJECT bei; der Entwurf ersetzt weder Modell-Review/Apply noch Preflight,
Simulation oder deren Nachweise. EXAMPLE_PROJECT bleibt ein gesonderter expliziter
Planungsmodus und darf aus Quellenwörtern nicht automatisch aktiviert werden.

### Ausdrückliche Quellenanalyse und funktionale Cluster (30.11.2026)

Die modellgestützte Dokumentanalyse startet erst nach „Quelle übernehmen und
analysieren“. Schreiben, Einfügen, Fokuswechsel und Dateiauswahl starten keinen
solchen Auftrag. Das Einlesen ausgewählter Dateien ist eine eigene ausdrückliche
Aktion; bei Bildern kann es lokale Bildauswertung auslösen. Kurze strukturierte
Aufträge verwenden „Quelle übernehmen“ ohne unnötigen Modellaufruf. Fehler und
Abbruch bleiben sichtbar; Navigation startet keinen zweiten Versuch. Quellen- oder Projektwechsel brechen alte
Anfragen ab; verspätete Antworten werden verworfen.

Nach Übernahme geprüfter Mengenbefunde arbeitet der vorhandene REAL_PROJECT-
Planer fehlende konkrete Teilnehmer und Zuordnungen erst nach ausdrücklicher
Anforderung aus, sobald Industrie und Kommunikationsvorgaben geklärt sind. Mengen wie „100 Sensoren“
bleiben Sollumfang; daraus entstehen keine nummerierten Ersatzidentitäten.
Der Geräteplan wird weiterhin ausdrücklich geprüft und übernommen. Danach
verwenden die vorhandenen Systemcluster dessen benannte Teilnehmer, Funktionen
und Sensor-/Aktor-Owner. Früheres Projektwissen überschreibt diese geprüften
Zuordnungen nicht. Funktionszuordnungen aus dem Plan erscheinen in den
Controllerzweigen; doppelte manuelle Zuordnungskarten entfallen. Analyse und
Planung autorisieren keinen START, kein Apply und keinen Hardware-/Timingnachweis.

Bei einer ausdrücklichen Wiederholung verwenden Dokumentanalyse und Referenzplaner
bereits validierte lokale Modellantworten erneut, wenn Projekt, Quelle, Modell,
Provider, Code und die vollständige Modellanfrage übereinstimmen. Die Antwort
durchläuft nochmals die normale Validierung. Ein gespeichertes Zwischenergebnis
ist keine Aussage über den fertigen Entwurf. Eine projektspezifische Datenbanksperre
kennzeichnet den aktiven Referenzplaner. Nach einem Serverabbruch kann eine neue
Anfrage einen zurückgelassenen RUNNING-Zustand übernehmen, sobald die Sperre frei ist.

PDF-Seiten ohne lesbaren Text werden im Wizard lokal gerendert und mit dem
konfigurierten Bildmodell als prüfpflichtige Transkription gelesen. Textseiten
behalten ihren Text und jede Seite ihre Nummer. Benötigen mehr als acht Seiten
Bildauswertung, fordert der Wizard zum Aufteilen der Datei auf.


### Mengenbasis im Wizard (fortgeschrieben 01.12.2026)

Unter der Projektbeschreibung stehen die Gerätezahlen als „Basisangaben“.
Kommunikationstechniken und ihre erste Mengeneingabe gehören in Schritt 2.
Beide verwenden weiterhin dieselben equipmentEdits/communicationSystemEdits
und den versionierten Projektentwurf. Leere Eingaben bleiben offen, eine
ausdrückliche Null bleibt Null. Mengen erzeugen keine Geräte, Funktionen oder
Cluster. Nach Quellenänderung bleiben alte Mengen ungebunden sichtbar, bis die
Quelle ausdrücklich übernommen und die Befunde erneut abgeglichen wurden.

### Abgeleitete Quellenmengen und lokale Antwortkorrektur (01.12.2026)

Die Quellenmengenrevision inventory-source-v2 bindet Klauselwortlaut und exakte
Originalspans. Optionale Bestände und Kapazitätsgrenzen sind Anforderungen;
explizit installierte unabhängige Klauseln behalten ihre physische Mengenangabe.
Die bisher registrierten zusätzlichen Compute-Familien ergänzen den allgemeinen
Controllerumfang; ausdrücklich enthaltene Teilmengen bleiben UNKNOWN, statt
doppelt gezählt zu werden. Die ganze normative Aussage bleibt REQUIREMENT, auch
wenn ein separat belegter passiver Controller-Funktionsträger seine eigene
quantifizierte Fundstelle erhält. Daraus folgt keine Freigabe zur Modelländerung.
Neue Parserrevisionen invalidieren abgeleitete Mengenfragen und Entscheidungen;
Originalquelle, Review-/Projektbindung und Audit werden weiterverwendet.

Kommunikationsantworten verwenden dieselbe Messgrößen-/Befehlsbindung wie der
abschließende Referenzvalidator, bevor die jeweilige Teilantwort zwischengespeichert
wird. Spätere Vorwärtsverweise und Vollständigkeit bleiben abschließende Prüfungen.
Ein bereits gültiger Entwurf mit offenen Prüfpunkten geht in REVIEW_REQUIRED;
die offenen Befunde bleiben erhalten. Nur echte Validierungsfehler lösen die
begrenzte Profilkorrektur aus. Dies ersetzt weder Review/Apply, technische Gates,
Hardware-/Timing-/Safety-Nachweise noch erfolgreiche native Simulation.


### Kommunikationsidentität und Datenherkunft (02.12.2026)

Der native Kommunikationsdecoder reserviert Primärmessidentitäten aus der
vorhandenen bestätigten Messauswahl. Sender, Messrolle und Herkunft werden vom
NIS gebunden; Port-, Empfänger-, Wire- und Auslegungsentscheidungen bleiben
prüfpflichtig. Zusätzliche native Schlüssel sind keine kanonischen IDs: Der
Decoder erzeugt daraus eindeutig `extra:<Schlüssel>`. Er überschreibt oder
verschmilzt keine Nachricht. Doppelte JSON-Schlüssel, doppelte kanonische IDs,
fremde Geräte und widersprüchliche Bindungen werden abgewiesen.

Ein expliziter Vorwärtsbezug auf eine noch fehlende Zusatzanfrage bleibt ein
partieller Zwischenstand. Er verwendet denselben Zusatzschlüssel im späteren
Senderabschnitt. Bekannte Gegenstellenbeziehungen werden vor einem Checkpoint
erneut geprüft; die vollständige Prüfung verlangt die tatsächliche Anfrage mit
passender Richtung. Ein Checkpoint ist kein freigegebenes Kommunikationsmodell.

Eine Bezeichnung als Rückmeldung oder Status ist kein Herkunftsbeleg. Bekannte
Messungen, bestätigte Aktorbefehle und bestehende Funktionsausgaben nutzen ihre
kanonische Bindung. Zusätzliche Werte bleiben offen, bis eine ausdrücklich
eingegebene Quellenklärung den konkreten Sender, Anschluss und Wert bindet oder
die unbelegte Zusatznachricht regulär verworfen wird. Modellbegründungen werden
nicht als menschliche Quellenklärung eingesetzt. Pflichtmessungen, originale
Anforderungen und technische Gates bleiben erhalten.

Herkunftsentscheidungen werden über den bestehenden Entwurfs-/Reviewdienst an
Projekt, Quelle, Request und Entwurfsrevision gebunden. Die geprüfte Bindung
wird in der vorhandenen Message-/Signal-Konfiguration persistiert; es entsteht
keine konkurrierende Datenhaltung. Ältere Entwürfe bleiben lesbar und können vor
erneuter Verwendung eine Herkunftsprüfung benötigen. Die Anzeige allein ändert
weder das bestehende Modell noch startet sie Quellenanalyse oder Planung.

Die zulässige Länge zusätzlicher privater Schlüssel wird aus der bestehenden
öffentlichen Nachrichten-ID-Grenze abzüglich des Codecpräfixes abgeleitet.
Schema, Prompt, Decoder und Vorwärtsbezüge verwenden dieselbe Grenze; es findet
keine Kürzung, Identitätsersetzung oder Erweiterung der öffentlichen ID statt.

Der strikte JSON-Parser erhält den genauen Objektpfad eines verworfenen
Doppelschlüssels. Nur direkte gültige Nachrichtenschlüssel und tatsächlich
bereits belegte Zusatzidentitäten erhalten strukturierte Kollisionshinweise.
Duplikate in anderen Datenfeldern bleiben entsprechende allgemeine
Validierungsfehler. Keine abgewiesene Antwort wird übernommen oder als
Checkpoint gespeichert; Quelle, Sender, Seite, Bestand und Wiederholungsgrenze
bleiben unverändert.

Die Anzahl einzelner Quellenklärungen zur Herkunft zusätzlicher Kanäle wird an
der bestehenden öffentlichen Kommunikationskapazität begrenzt. Dies ändert nicht
die Grenze für ursprüngliche Quelldokumente. Jede einzelne Erklärung behält
ihren wörtlichen Text, ihre Identität und Prüfsumme; die gemeinsame Textgrenze
sowie Projekt-, Quell-, Request-, Wire- und Revisionskontrollen gelten weiter.


### Quellenintention und bestätigte Typenlisten (03.12.2026)

Die Quellenmengenrevision inventory-source-v4 verwendet tatsächlich als Geräte
klassifizierte Originalfundstellen für positive Bestandsmengen. Normative
Wiederholungen, Zweckabsätze und Beispiele bleiben mit ihren Zitaten erhalten,
erzeugen aber keine zweite installierte Population. Eigenständig belegte Geräte,
ausdrückliche Null und getrennte Compute-Familien bleiben erhalten. Die bereits
bestehende belegte passive Controller-Funktionsträgerregel bleibt maßgeblich.

Eine Aufzählung benannter Typen unter einer Gerätefamilie ist keine automatische
Einzelinstanz und keine zusätzliche Gesamtmenge. Der bestehende Reviewweg bietet
eine Abdeckung nur bei eindeutig gleicher Familie, Rolle, Elternmenge und
Systembereich als Kandidat an. Die ausdrückliche Auswahl bindet Eltern- und
Mitgliedsbeleg, vollständigen Quellenhash, Parserrevision und aktuelles Projekt.
Der Server erzeugt die Kandidaten erneut und weist fremde, veraltete, mehrdeutige
oder unbestätigte Entscheidungen ab. Getrennte zusätzliche Gerätefamilien werden
nicht durch die Elternmenge ersetzt. Ungeklärte Mitglieder bleiben UNKNOWN.

Diese Entscheidungen werden im vorhandenen Wizardentwurf gespeichert und im
normalen Dokument-/Referenzpfad erneut validiert. Ein abgedecktes Listenmitglied
muss an dieselben tatsächlichen Teilnehmer der bestätigten Elternmenge gebunden
sein; fehlende Mitglieder bleiben blockierende Befunde. Es entstehen keine neue
Fachpersistenz, automatische Freigabe, räumliche Zuordnung oder Cluster allein
aus einer Mengeneingabe.

Bei einer Kommunikationsseite ohne neue Nachricht und ohne Abschluss erhält die
lokale KI ausschließlich für diesen typisierten Fehler begrenzte Rückmeldung zu
ausgewählten Sendern, Seite und akzeptiertem Bestand. Originalquelle, Senderwahl,
Zwischenergebnis, Versuchslimit und abschließende Fachprüfung bleiben unverändert.
Eine leere Fortsetzung wird nicht automatisch in einen Abschluss umgewandelt.

Die Frontenddarstellung verwendet für generische Inventarüberschriften dieselbe
Notations- und Rollenbasis wie der Backend-Quellenbereich. Benannte Anlagen,
Controller und Gatewaystandorte bleiben getrennte Identitäten. Eindeutige
wörtliche Funktionszuordnungen dürfen nicht an einer bloßen Inventarüberschrift
scheitern. Zahlwörter stammen in beiden Laufzeiten aus dem vorhandenen gemeinsamen
Vokabular; daraus folgt keine automatische Mengen- oder Funktionsfreigabe.


### Unabhängige Quellenklauseln und Kommunikationsangaben (04.12.2026)

Die Quellenmengenrevision `inventory-source-v5` ersetzt v4 für abgeleitete
Mengenfragen und Abdeckungsentscheidungen. Der vorhandene Reviewvalidator
ermittelt diese erneut; gespeicherte Entscheidungen mit unpassender Revision
werden nicht übertragen. Der unveränderte Originaltext bleibt maßgeblich.

Eine ausdrücklich belegte Null bleibt auch mit nachfolgendem Satz als Abwesenheit
erhalten und erzeugt kein Gerät. Unabhängige Bestands- und Anforderungssätze auf
derselben Zeile erhalten getrennte wörtliche Quellenbezüge. Null und positive
Menge derselben Familie bleiben ein sichtbarer Konflikt. Beispiele, Optionen,
Kapazitätsgrenzen und normative Abschnitte begründen keinen installierten Bestand.

Eine kollektive funktionale Zugehörigkeit kann sich nur bei genau passender
ausdrücklicher Anzahl auf bereits belegte Geräte desselben Quellenbereichs
beziehen. Fehlende, mehrdeutige oder fremde Vorgänger bleiben offen. Daraus folgen
weder zusätzliche Geräte noch eine räumliche Zuordnung oder Clusterfreigabe.

Eine Kommunikationsüberschrift erklärt nachfolgende Parameter- und Fließtexte
nicht zu Schnittstellennamen. Ausdrückliche Schnittstellenangaben und reine
Namenslisten bleiben erhalten; unbekannte deklarierte Anschlüsse bleiben
ungeklärt. Bitraten, Kodierung und Wertebereiche bleiben Quelleninhalt und
werden weiterhin durch die vorhandenen Technik- und Kommunikationsgates geprüft.


Ein gespeicherter Dokumentvorschlag kann auch bei unverändertem Text ausdrücklich
erneut geprüft werden, etwa nach einer geänderten Parserrevision. Eingabe,
Fokuswechsel, Schrittnavigation und Wiederaufnahme bleiben passiv. Die bewusst
ausgelöste erneute Prüfung verwirft die alte Dokumentübernahme, deren Review-
Entscheidungen und den bisherigen Referenzentwurf; vollständige Originalquelle
und fachliche Basisangaben bleiben erhalten. Neue Vorschläge müssen erneut
bestätigt werden. Ein Fehler oder Abbruch der neuen Prüfung stellt die alte
Freigabe nicht wieder her.

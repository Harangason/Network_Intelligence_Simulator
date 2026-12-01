# Quellenmengen und Kommunikationskorrektur — 01.12.2026

Status: implementiert, Prüfung und Auslieferung noch offen. VERSION 1.2.1 ist der
noch nicht ausgelieferte gebündelte Stand; Produktion bleibt 1.2.0.

Die originale Vollrunde c1aad8004763 scheiterte mit 15 Fehlern bei 23.384
bestandenen Tests, drei ausdrücklich übersprungenen Livefällen und 97 bestandenen
Untertests. Sämtliche Originalbelege bleiben erhalten. In einem tatsächlichen
isolierten Lauf des ersten Originalprojekts wurde eine Feuchtekommunikation dem
Temperatursensor zugeordnet. Die Schlussprüfung wies dies korrekt ab; die frühe
Antwortprüfung hatte die bekannte Messgrößenbindung noch nicht geprüft.

Die bestehende Validierung ist jetzt als gemeinsame Funktion sowohl in der frühen
Kommunikationsstufe als auch unverändert in der Schlussprüfung gebunden. Der
getrennte Mock-Provider-/SQL-Nachweis bestand 324 Tests. Echte offene Reviewpunkte
lösen keine erneute vollständige Geräteplanung aus. Die reale isolierte
Referenzoperation wurde regulär abgebrochen, ihr CANCELED-Zustand gespeichert.
Dies ist kein erfolgreicher Simulationslauf; alle zwölf Originalläufe bleiben
Pflicht. Originaldateien und 22 akzeptierte Antworten wurden erhalten.

Der bisherige gemeinsame Katalog wird um neutrale physikalische Schreibvarianten
und zusammengesetzte Gatewayfamilien ergänzt. Die autoritative Quellenaggregation
übernimmt die bereits registrierten zusätzlichen Compute-Familien. Explizite
Inklusion wird nicht still addiert. Kapazität/Option und physischer Bestand erhalten
getrennte Klauselabsichten mit unveränderten Originalspans. Sensor-Messstellen,
Messknoten und Positionsrückführungen verwenden dieselbe Mengenquelle. Benannte
Controller-/Gatewayscopes und explizite Funktionen im Beispielkontext bleiben
erhalten; Beispielmengen werden weiterhin nicht als Hardware übernommen.

| Grundlage | Bindung / erforderlicher Nachweis |
|---|---|
| Identität und Rechte | Bestehendes serverautorisiertes Projekt, Review-/Commandpfade; keine neue Berechtigung |
| Originalquelle/Revision | Originalbytes und Fundstellen, Parserrevision inventory-source-v2, abgeleitete Fragen neu berechnen |
| Konflikt/Retry | UNKNOWN/CONFLICT statt Maximalwert oder erfundener Hardware; lokale Antwortkorrektur, Schlussgates erhalten |
| Persistenz/Audit | Bestehender Wizardentwurf und Audit; kein neues Fachschema oder paralleler Store |
| Modelle/Retrieval | Modellrollen unverändert; deterministische Mengenlogik braucht keine neuen Embeddings |
| Betrieb/Wiederherstellung | Geschützter PREPARED7aa-Stand vor Ersatz gesichert und Datenbank tatsächlich wiederhergestellt; exakte Löschfreigabe gesondert |
| Prüfung | Quellen-/Review-/Bestandsregression, 40 Branchenfälle, negative Mengenfälle, vorhandene Reference- und Strukturtests, Frontend, aktuelles Vollgate |
| Abschluss | Zwölf Originale einschließlich neu9 bis gespeichertes Modell, tatsächliche Simulation und aktuelle Results; exaktes PASS-Image produktiv prüfen, Commit/Push |

Erste kanonische Quellen-/Geräteregression: 547 bestanden, zwei fehlgeschlagen,
ein ausdrücklich übersprungener Livefall. Beide Fehler wurden erhalten und gezielt
korrigiert; tatsächlicher Nachtest und vollständiges Releasegate sind noch offen.
Frontend am ersten Reparaturstand: 867 bestanden. Die neue Gatewayvokabel braucht
auch dort ihren Nachtest. Mock-/Quellen-/Laufzeitnachweise sind keine austauschbaren
PASS-Aussagen. Phase1 und Phase2 des Wissensausbaus folgen erst nach dieser Lieferung.


## Lokaler Abschluss vor dem Kandidaten

Die spätere Abschnittsgrenze ist allgemein korrigiert: Eine unstrukturierte
Kommunikationsliste endet vor einem neuen Absatz mit belegter physischer
Inventarangabe; strukturierte Kapitel und reine Schnittstellenlisten bleiben
getrennt. Gezählte Sensor-/Aktorüberschriften binden ihre tatsächlichen
Listenmitglieder, ohne Kapitelnummern oder parallele Gesamtmengen zu Mitgliedern
zu machen. Diese Quellenrolle ist keine technische Gerätequalifikation.
Optionen, Beispiele und Typangaben erzeugen auch ohne eigene Zahl keinen
vermeintlichen Bestand. Vollständige bestehende Listen behalten ihre Namen und
Anschlüsse; unvollständige unquantifizierte Listen erlauben keine erfundene
Verteilung des Gesamtsolls. Explizit gezählte Teilbestände bleiben separat erhalten.

Die abschließenden gezielten Nachweise sind voneinander abzugrenzen:

| Nachweis | Tatsächlicher Umfang |
|---|---|
| Quellen-/Draft-/40-Branchen-/Struktur-Nachlauf 04 | 326 bestanden, ein ausdrücklich übersprungener Live-Modellfall |
| Nachlauf 06 nach dem letzten Intentfilter | Dieselben 326 bestehenden Fälle bestanden; vier neue zusätzliche Testannahmen waren unzulässig und bleiben als FAIL erhalten |
| Korrektur der neuen Testannahmen | Unvollständige unquantifizierte Listen dürfen keine Verteilung1 pro Typ behaupten. Mengen-/Optionsschutz bleibt unverändert geprüft; Namenerhalt wird mit expliziten Einzelmengen und vollständigen Listen geprüft |
| Vollständige unveränderte Originalquelle / Mock-Modell 07 | Zuvor fehlgeschlagener vollständiger Quellenprojektionsfall bestanden; echte isolierte SQL-Anbindung, keine native Inferenz |
| Abschließende Mengen-/Listen-Gegenproben 08 | 39 bestanden, kein Fehler und kein Skip; bestehender gültiger Bestand sowie Optionen, Dezimalwerte und Kapazitätsgrenzen |
| Frontend 03 | 868 bestanden, kein Fehler/Skip; Typprüfung Exit0 |
| Getrennter Kommunikations-/Reviewfix | 324 bestanden; Mock-Provider/SQL, keine native Simulationsaussage |

Die Zahlen überschneiden sich; sie werden nicht zu einer fiktiven Gesamtzahl
addiert. Originale negative Logs/XML/Receipts bleiben außerhalb der versionierten
Quellen im zugehörigen lokalen Arbeitsbeleg erhalten. Auch die ursprüngliche
Vollrunde c1aad8004763 bleibt FAIL und wird nicht umgeschrieben.

Der geschützte Diagnosestack7aa9119f078a wurde nach exakter Nutzerfreigabe,
Datei-/Datenbanksicherung mit tatsächlicher Wiederherstellung und unabhängiger
Prüfung regulär entfernt. Frischer Vergleich vor Entfernung bestätigte denselben
Datei- und Datenbestand; ergänzende Logs wurden gesichert. Alle vier exakten
Ressourcen sind abwesend. Beide Images, die ursprüngliche PREPARED-Receipt,
Produktion und Rückfallstände bleiben erhalten. Die laufende Archivaufnahme
behauptet keine Quieszenz und keine Image-Layerprüfung.

Der Stand wird als ungeprüfter Releasekandidat gebunden. Noch offen bleiben das
neue vollständige kanonische Releasegate, die zwölf nativen Originalläufe bis
Simulation/Results, die genaue produktive Imageübernahme und origin/main-Push.
Keine historische PASS-Receipt wird auf diese neuen Anwendungsbytes übertragen.

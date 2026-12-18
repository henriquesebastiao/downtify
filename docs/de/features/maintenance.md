---
icon: lucide/activity
---

# Wartung

Manche Aufgaben gehen jeden Titel deiner Bibliothek durch: die Suche nach fehlenden Songtexten, nach defekten Dateien, die Messung der Lautheit. Bei einer großen Bibliothek brauchen sie viel Arbeitsspeicher, und auf einem kleinen Server können mehrere gleichzeitig den ganzen Speicher füllen. Die Seite **Wartung** zeigt diese Aufgaben an einem Ort und lässt sie **nacheinander** laufen, damit Downtify in dem Speicher bleibt, den du ihm gibst.

Nur Admins sehen die Seite (siehe [Benutzer & Anmeldung](users.md#admins-and-users)). Sie steht in der Seitenleiste direkt nach **Warteschlange**. Der Eintrag zeigt eine Zahl, solange Aufgaben laufen oder warten. Die Schaltfläche **Bibliothek verbessern** in der **Bibliothek** öffnet die Seite gleich beim Abschnitt **Bibliothek verbessern**.

## Was die Seite zeigt

- **Speicher**: wie viel Arbeitsspeicher Downtify gerade nutzt, das **Budget**, unter dem es bleiben will, und das Limit des Containers, falls es eins gibt. Wird der Speicher knapp, erscheint ein Hinweis.
- **Empfohlenes Container-Limit**: wie viel Speicher du dem Container geben solltest. **Warum?** zeigt, wofür jeder Teil dieser Zahl da ist. Sobald Downtify sich gemessen hat, folgt ein Wert **Gemessen**, berechnet aus der höchsten Nutzung, die es gesehen hat.
- **Speicher je Aufgabe**: wie viel Speicher Downtify im Leerlauf, beim Herunterladen, mit allen Download-Plätzen belegt, bei Beobachtungs-Prüfungen und bei jeder Aufgabe braucht (siehe [Speicher je Aufgabe](#memory-by-task)).
- **Warteschlange**: die großen Aufgaben, eine nach der anderen.
  - **Fokusmodus**: lässt normale Downloads warten, während die Aufgaben arbeiten. Siehe [Fokusmodus](#focus-mode).
  - **Läuft gerade**: jede große Aufgabe, die läuft, mit Fortschritt und, sobald genug Daten da sind, der ungefähren Restdauer. **Details** öffnet die eigene Ansicht der Aufgabe. Bei den Aufgaben mit einem eigenen Abschnitt auf dieser Seite (**Bibliothek verbessern**, **YouTube-Downloads verbessern**, **Bericht zu niedriger Bitrate**, **Doktor**, **Lautstärke**, **Bewertungen von Deezer** und **Künstlerbilder**) ist das ihr Abschnitt weiter unten. **Stoppen** beendet die laufende Aufgabe nach dem aktuellen Eintrag (einer Datei, einem Song, einem Künstler). Was sie schon erledigt hat, bleibt erledigt, und die nächste Aufgabe in der Reihe startet. Eine Aufgabe ohne eigenes Stoppen (niedrige Bitrate suchen, der Scan der Bibliotheksverbesserung) zeigt stattdessen **Pausieren oder stoppen**, was ihren Abschnitt öffnet.
  - **Als Nächstes**, dann die nummerierten Aufgaben: die Aufgaben, die auf ihren Zug warten, in der Reihenfolge. **↑** und **↓** schieben eine Aufgabe nach oben oder unten, **✕** nimmt sie heraus. Die Reihenfolge wird gespeichert und übersteht einen Neustart.
  - **Warteschlange pausieren**: Die laufende Aufgabe wird fertig, danach startet nichts Neues, bis du **Warteschlange fortsetzen** drückst. Das ist etwas anderes als das Pausieren der Downloads.
  - **Angehalten: wenig Speicher**: Der Speicher ist zu voll, um die nächste Aufgabe zu starten. Die Warteschlange geht von selbst weiter, sobald der Speicher reicht.
- **Durch einen Neustart gestoppt**: Aufgaben, die nach einem Neustart von Downtify nicht von selbst weitermachen konnten. Wo die Seite die Aufgabe selbst starten kann, startet **Erneut starten** sie von vorn. Sonst bringt dich **Öffnen** zur Ansicht der Aufgabe oder, wenn sie einen hat, zu ihrem Abschnitt auf dieser Seite.
- **Aufgabe starten**: die Aufgaben ohne Auswahl (die Doctor-Gesundheitsprüfung, die Suche nach defekten Songs, die Suche nach Formaten zum Umwandeln, der Lautheits-Scan, die Bewertungen von Deezer mit den gespeicherten Optionen und das Schärfen der Künstlerbilder). Aufgaben mit Auswahl, etwa das [Bibliotheks-Upgrade](library-upgrade.md) und der [Bericht über niedrige Bitraten](low-bitrate-report.md), haben stattdessen eigene Abschnitte auf dieser Seite: **Bibliothek verbessern**, **YouTube-Downloads verbessern** und **Bericht zu niedriger Bitrate**. Eine Aufgabe, die schon läuft oder wartet, zeigt **Läuft** oder **Wartet** statt einer Schaltfläche.
- **Bewertungen von Deezer**: Gibt deinen Songs in Navidrome Sterne nach ihrer Beliebtheit bei Deezer, mit seinen Optionen und dem Knopf **Jetzt ausführen**. Früher war es unter **Einstellungen → Navidrome**; siehe [Bewertungen von Deezer](navidrome-ratings.md).
- **Doktor**: die Prüfungen und Reparaturen des [Doktors](doctor.md): der Gesundheitscheck, Formate zum Umwandeln, kaputte Songs und unvollständige Alben. Früher war er unter **Einstellungen → Doktor**. Seine Kopfzeile sagt, wie viele Probleme der letzte Gesundheitscheck gefunden hat.
- **Lautstärke**: misst die Lautheit jedes Songs für die [Lautstärke-Normalisierung](playback-normalization.md) und zeigt, wie weit sie ist. Der Schalter, der die Normalisierung einschaltet, bleibt unter **Einstellungen → Allgemein**.
- **Künstlerbilder**: wann das tägliche Schärfen der [Künstlerbilder](artist-images.md) zuletzt lief, ein Knopf **Jetzt schärfen** und ob Künstlerfotos und Banner heruntergeladen werden. **In den Einstellungen ändern** bringt dich zu diesen beiden Schaltern.
- **KI-Helfer**: startet und stoppt den [KI-Helfer](doctor.md#ai-helper) des Doktors und listet seine Vorschläge. Seine Kopfzeile sagt **Läuft**, solange er an ist.
- **Zuletzt**: die letzten Aufgaben, die fertig wurden, gestoppt wurden, fehlschlugen, übersprungen oder durch einen Neustart gestoppt wurden. Eine Aufgabe wird **übersprungen**, wenn eine Aufgabe, die sie braucht, vorher fehlschlug oder gestoppt wurde, zum Beispiel **Umwandeln in MP3** nach **Formate zum Umwandeln suchen**. Ihre Zeile sagt, warum.

Die Seite aktualisiert sich alle paar Sekunden von selbst und stimmt daher auch nach dem Neuladen oder auf einem anderen Gerät. Die Abschnitte der Seite lassen sich einklappen: Drücke auf den Titel eines Abschnitts, um ihn zu öffnen oder zu schließen; die Seite merkt sich, welche offen sind. Ein geschlossener Abschnitt zeigt trotzdem, wie weit seine Aufgabe ist oder wie viele Songs sie gefunden hat. Die Ansichten der anderen Aufgaben bleiben, wo sie sind; sie zeigen jetzt an, wenn eine Aufgabe auf ihren Zug wartet. In der Seitenleiste hat **Wartung** einen kleinen Pfeil, der eine Liste ihrer Bereiche öffnet, sodass jeder mit einem Klick erreichbar ist (die Liste ist auch offen, solange du auf der Seite bist). Ein Punkt markiert einen Bereich, in dem ein Auftrag läuft oder wartet. Auf Handy und Tablet übernimmt das eine Chip-Leiste oben auf der Seite.

## Welche Aufgaben warten

Jede Aufgabe, die deine ganze Bibliothek prüft oder ändert, läuft durch die Warteschlange, egal von wo du sie startest:

- das [Bibliotheks-Upgrade](library-upgrade.md), Scan und Lauf (Songtexte, Cover, Tags und so weiter);
- [YouTube-Downloads verbessern](youtube-upgrade.md);
- [Songs ohne slskd-Kopie erneut prüfen](youtube-upgrade.md#rechecking);
- jede Aufgabe des [Doctor](doctor.md), etwa die Gesundheitsprüfung, die Suche nach defekten Songs, die Umwandlung in MP3, die Prüfungen von slskd und Navidrome und das Zusammenführen von Duplikaten;
- die Suche nach [niedrigen Bitraten](low-bitrate-report.md) und das Ersetzen von Songs durch bessere Kopien;
- der Lautheits-Scan ([Lautstärke-Normalisierung](playback-normalization.md));
- [Bewertungen von Deezer](navidrome-ratings.md);
- das Schärfen der [Künstlerbilder](artist-images.md).

Es läuft immer nur eine. Startest du eine, während eine andere läuft, kommt sie ans Ende der Warteschlange, und die Ansicht sagt **In der Warteschlange: läuft nach** und nennt die Aufgabe davor. Sie startet von selbst, wenn sie dran ist. Eine Korrektur an einem einzelnen Song, etwa [Audio ersetzen](replace-audio.md), ist kurz und kommt deshalb an den Anfang der Warteschlange. Geplante Läufe (das nächtliche YouTube-Upgrade, wiederholte Sternebewertungen und das tägliche Schärfen der Künstlerbilder) kommen ans Ende der Warteschlange, wenn sie fällig sind, auch wenn sie pausiert ist. Sie werden nie doppelt eingereiht. Eine pausierte Aufgabe fortzusetzen ist auch ein Start: Das Fortsetzen der Lautheitsanalyse oder eines Bibliotheks-Upgrades, dessen letzter Schritt fehlgeschlagen ist, wartet genauso auf seine Reihe. Forderst du die Lautheitsanalyse oder die Sternebewertungen erneut an, während eine wartet, ändert das die wartende: Deine neueste Wahl gilt.

Nichts geht verloren: Die Warteschlange wird gespeichert. Nach einem Neustart geht sie von selbst in derselben Reihenfolge weiter, und eine Aufgabe, die lief, startet zuerst wieder. Schlägt eine Aufgabe fehl oder wird sie gestoppt, geht die Warteschlange weiter. Nur die Aufgaben, die sie brauchten, werden übersprungen.

Diese warten **nicht** und werden nie aufgehalten:

- **Downloads und Watch-Prüfungen.** Eine Aufgabe, die auf ihren Zug wartet, bremst oder stoppt nie einen Download, und **Warteschlange pausieren** pausiert keine Downloads. Sollen die Downloads warten, schalte den [Fokusmodus](#focus-mode) ein.
- **Sicherungen und die Wanted-Prüfung.** Sie brauchen mehr Netzwerk als Speicher, und eine Sicherung soll nie hinter einem langen Scan warten. Solange sie laufen, zeigt das Feld Warteschlange sie getrennt unter **Läuft außerdem, außerhalb der Warteschlange**.

## Fokusmodus

Der **Fokusmodus**, oben im Feld **Warteschlange**, gibt den Wartungsaufgaben Vorfahrt: Normale Downloads warten, bis die Warteschlange leer ist. Nutze ihn, wenn eine große Aufgabe schneller fertig werden soll. Er ist aus, bis du ihn einschaltest, und bleibt nach einem Neustart an. Er startet nie von selbst eine Aufgabe, aber beim Einschalten wird eine pausierte Warteschlange fortgesetzt.

Solange er an ist:

- **Was wartet:** normale Downloads, Watch-Prüfungen, Podcast-Folgen und Songs, die über [Aurral](aurral.md) angefragt werden. Bereits laufende Downloads werden erst fertig. Nichts geht verloren: Wartende Songs bleiben in derselben Reihenfolge in der [Download-Warteschlange](download-queue.md).
- **Was weitergeht:** die Aufgaben in der Warteschlange, wie immer eine nach der anderen.
- **Wer die zusätzlichen Plätze bekommt:** nur Aufgaben, die herunterladen. Das sind [YouTube-Downloads verbessern](youtube-upgrade.md), **Ersetzen** im [Bericht zu niedriger Bitrate](low-bitrate-report.md) und [Audio ersetzen](replace-audio.md). Sie können alle Download-Plätze nutzen, [Parallele Downloads](download-settings.md#parallel-downloads) und [Plätze für die Wartung](download-settings.md#slots-for-maintenance) zusammen. Andere Aufgaben laufen mit normalem Tempo, ohne Konkurrenz durch Downloads.

Der Fokus schaltet sich etwa 15 Sekunden nach der letzten Aufgabe von selbst aus. Dann starten die Downloads wieder, und eine [Benachrichtigung](notifications.md) sagt es dir. Schaltest du ihn bei leerer Warteschlange ein, wartet er auf deine erste Aufgabe. Er endet auch, wenn:

- du den Schalter ausschaltest oder **Warteschlange pausieren** drückst;
- ein Admin auf der Seite **Warteschlange** der Downloads **Fokus ausschalten und fortsetzen** drückt. Dann starten die Downloads wieder, auch wenn du sie vorher pausiert hattest;
- eine Aufgabe 10 Minuten lang pausiert ist, damit die Downloads nicht ewig auf sie warten.

Waren die Downloads beim Einschalten schon pausiert:

- **Du hast sie pausiert:** Die Aufgaben können trotzdem herunterladen, solange der Fokus an ist. Danach bleiben die Downloads pausiert, wie zuvor.
- **Downtify hat sie pausiert** (der Datenträger ist fast voll, slskd ist nicht im Soulseek-Netzwerk oder der Doctor prüft slskd): Diese Pause gilt weiter, also warten auch die Aufgaben, die herunterladen.
- **Ein Bibliotheks-Upgrade lief gerade:** Das Pausieren der Downloads hat es mitpausiert, und der Fokus setzt es nicht fort. Drücke dort selbst **Fortsetzen**, sonst endet der Fokus nach 10 Minuten.

## Das Speicherbudget

Das **Budget** ist der Speicher, unter dem Downtify bleiben will. Wähle unter **Speicher** auf der Seite:

- **Automatisch** (Standard): 85 % des Speicherlimits des Containers. Ohne Container-Limit die Hälfte des Speichers der Maschine; die Seite sagt dann, dass kein Limit gefunden wurde, und empfiehlt, eines zu setzen.
- **Von Hand**: eine Zahl in GB, von 0,1 bis 1024. Nutze das, wenn die automatische Zahl für dein Setup nicht passt. Die Zahl 0 bedeutet automatisch.

Der als „genutzt“ angezeigte Wert ist der Speicher, den der Container wirklich braucht; er zählt für den Fall, dass der Speicher ausgeht. Nicht dabei ist der Cache, den dein System allein durch das Lesen von Musikdateien füllt und der bei Bedarf wieder freigegeben wird. Eine Anzeige, die den Cache mitzählt, etwa die eines NAS, kann eine größere Zahl zeigen. Er umfasst die Programme, die Downtify startet (ffmpeg, yt-dlp, Deno), auch ohne Container-Limit.

Downtify prüft den Speicher alle paar Sekunden und ordnet ihn drei Stufen zu. Die großen Aufgaben dieser Seite, die [Download-Warteschlange](download-queue.md) und die [Beobachtungs-Prüfungen](playlist-monitor.md) folgen ihnen alle:

| Stufe      | Genutzter Speicher     | Große Aufgaben             | Downloads und Beobachtungs-Prüfungen                                                                                                  |
| ---------- | ---------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Normal     | Unter 70 % des Budgets | Laufen nacheinander.       | Wie in den Einstellungen festgelegt.                                                                                                  |
| Vorsichtig | 70 % bis 85 %          | Eine nach der anderen.     | Die Hälfte der [parallelen Downloads](download-settings.md#parallel-downloads) gleichzeitig und eine Beobachtungs-Prüfung statt zwei. |
| Halten     | Über 85 %              | Keine startet; sie warten. | Kein neuer Download, keine Beobachtungs-Prüfung und keine stündliche Dateiprüfung startet.                                            |

Was bereits läuft, wird nicht gestoppt: Eine Stufe hält nur zurück, was als Nächstes starten würde, und alles geht von selbst weiter, wenn der Speicher wieder sinkt. Die Warteschlange zeigt, wenn sie auf Speicher wartet oder langsamer herunterlädt; beides gilt nicht als Pause.

Eine kurze Spitze wird nicht für einen Anstieg gehalten. Eine Stufe zählt erst, wenn der Speicher etwa 10 Sekunden an ihrer Marke geblieben ist (einige Messungen hintereinander), sodass eine Spitze von ein, zwei Sekunden, die eine Messung zufällig erwischt, nichts ändert. Die Ausnahme sind 95 % des Budgets: Dort beginnt das Halten bei der ersten Messung, weil Warten zu spät sein könnte.

Die Stufen haben einen Abstand, damit Aufgaben nahe einer Grenze nicht alle paar Sekunden starten und stoppen. „Vorsichtig“ endet erst unter 65 %. „Halten“ endet erst unter 60 % und frühestens 30 Sekunden nach dem Beginn.

Wenn ein Halten beginnt, geht eine Nachricht **Memory nearly full** an deine [Benachrichtigungs](notifications.md)-Kanäle. Sie sagt, wie viel Speicher Downtify brauchte, was lief (zum Beispiel „downloading (all 6 slots busy) and running Doctor“) und wie viel Speicher du Downtify stattdessen geben solltest: ein Container-Limit von so vielen GB oder ein höheres Budget, wenn du es von Hand gesetzt hast. Wäre das mehr, als der Computer hat, schlägt sie weniger parallele Downloads vor. Derselbe Rat für dieselbe Arbeit kommt höchstens einmal am Tag. Beginnt ein Halten zum ersten Mal, während große Aufgaben warten, sagt eine eigene Nachricht **Speicher**, dass sie warten.

Jede Aufgabe auf dieser Seite meldet diesen Kanälen außerdem, wann sie startet, wie weit sie ist und wann sie fertig ist oder fehlschlägt: die Doctor-Aufgaben, das Bibliotheks-Upgrade, die Lautheitsmessung, die Suche bei niedriger Bitrate und die Sternebewertungen (die Zeitpunkte wählst du je Aufgabe). Die Warteschlange hat eine eigene **Wartung**-Nachricht: eine Aufgabe wartet, bis sie dran ist, eine wartende Aufgabe konnte nicht starten, oder ein Neustart hat Aufgaben beendet (eine Minute nach dem Start gesendet, ohne die, die von selbst weiterlaufen).

::: info Noch nicht mitten in einer Aufgabe
Vorerst entscheidet das Budget, wann Aufgaben **starten**. Eine Aufgabe, die schon läuft, wird nicht mittendrin pausiert; jede Aufgabe lernt das, wenn sie auf kleine Häppchen umgestellt wird. Gib dem Container bis dahin etwas Luft (siehe unten).
:::

## Speicher je Aufgabe

Downtify notiert seinen Speicher alle paar Sekunden und hält ihn je Art von Arbeit fest, über die letzten 20 Läufe jeder Art, auch über Neustarts hinweg:

| Zeile                       | Wann sie zählt                                                            |
| --------------------------- | ------------------------------------------------------------------------- |
| Leerlauf (nichts läuft)     | Kein Download, keine Beobachtungs-Prüfung und keine große Aufgabe läuft.  |
| Herunterladen               | Mindestens ein Download läuft.                                            |
| Alle Download-Plätze belegt | So viele Downloads laufen, wie **Parallele Downloads** erlaubt.           |
| Beobachtungs-Prüfungen      | Mindestens eine Beobachtung wird geprüft.                                 |
| Jede große Aufgabe          | Während diese Aufgabe läuft (Doktor, Bibliotheks-Upgrade, Lautheit usw.). |

Für jede Zeile zeigt die Tabelle den **Durchschnitt**, den **üblichen Höchstwert** (den Durchschnitt des Höchstwerts jedes Laufs, mit dem Abstand zum Leerlauf), den **höchsten** je gesehenen Wert und auf wie vielen **Läufen** er beruht. Eine Zeile, die gerade läuft, zeigt auch ihren aktuellen Höchstwert. Jeder Wert ist der gesamte Speicher von Downtify, während diese Arbeit lief, gestartete Programme eingeschlossen; gleichzeitig laufende Arbeit zählt also mit.

Um den Container zu bemessen, gib Downtify mindestens den **höchsten** Wert, mit Reserve. Der Wert **Gemessen** unter dem empfohlenen Limit nimmt dir das ab: die höchste gesehene Nutzung, unter der Stufe Vorsichtig (70 %) des automatischen Budgets (85 % des Limits) gehalten, auf ganze GB aufgerundet. Ein Lauf zählt erst, wenn er in mindestens zwei Messungen gesehen wurde, daher füllt sich die Tabelle wenige Sekunden nach dem Start von Downtify.

## Das empfohlene Container-Limit

Die Seite addiert vier Teile und rundet die Summe auf ganze GB auf:

| Teil                         | Größe                                                                         |
| ---------------------------- | ----------------------------------------------------------------------------- |
| Downtify selbst              | Etwa 340 MB                                                                   |
| Deine Bibliothek             | Etwa 12 MB pro 1.000 Songs                                                    |
| Gleichzeitige Downloads      | Etwa 60 MB pro [paralleler Download](download-settings.md#parallel-downloads) |
| Platz für eine große Aufgabe | Etwa 840 MB                                                                   |

Plätze für Wartungs-Downloads (Einstellungen → Downloads) zählen hier als parallele Downloads. Die Größen stammen aus Messungen von Downtify mit einer Bibliothek von 70.000 Songs; die Größe für Downloads ist geschätzt, weil bei dem Test keine Downloads liefen. Beispiel: 70.000 Songs und 8 parallele Downloads ergeben 340 + 840 + 480 + 840 = 2.500 MB, die Seite empfiehlt also **3 GB**. Sieh es als guten Startpunkt, nicht als Versprechen: Echte Bibliotheken haben längere Tags, größere Cover und mehr Duplikate als die Testbibliothek.

## Ein Speicherlimit für den Container setzen

Ohne Limit kann Downtify den ganzen Speicher des Servers nutzen, und alles andere darauf leidet. Mit einem Limit sieht Downtify, wie viel Platz es hat, und hält die Aufgaben darin.

### Docker Compose

Füge dem Dienst `downtify` in deiner `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)) `mem_limit` hinzu und führe `docker compose up -d` aus, um es anzuwenden:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Mit einfachem `docker run` fügst du `--memory` hinzu:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS und andere NAS-Oberflächen

Öffne das Menü der Downtify-App und wähle **Einstellungen** (in manchen Versionen **Bearbeiten** oder **Konfigurieren**). Suche das Speicherlimit, meist ein Schieberegler oder ein Feld in MB oder GB nahe der CPU-Einstellung, setze es auf die empfohlene Größe und speichere. Die App startet mit dem neuen Limit neu. Die Namen unterscheiden sich je nach Version und NAS-Marke; jedes Feld, das ein Speicherlimit für den Container setzt, tut dasselbe wie `mem_limit`.

Öffne nach dem Neustart die Seite Wartung: Sie sollte das Limit neben dem Budget zeigen, und das Budget unter **Automatisch** sollte 85 % davon betragen.

## Gut zu wissen

- Eine Aufgabe läuft nicht schneller, weil du ihr mehr Speicher gegeben hast; das Budget entscheidet nur, wie viele gleichzeitig laufen und wann eine neue starten darf.
- Ein pausiertes Bibliotheks-Upgrade behält seinen Platz, bis du es fortsetzt oder stoppst; andere große Aufgaben warten so lange dahinter.
- Suche und Player warten nie auf Speicher. Downloads und Beobachtungs-Prüfungen laufen nur weniger gleichzeitig oder warten, solange der Speicher hoch ist (siehe die Stufen oben).
- Wird der Speicher auf deinem System nie gelesen (zum Beispiel läuft Downtify unter Windows ohne Container), sagt die Seite, dass sie den Speicherverbrauch nicht lesen kann, und die Aufgaben laufen nur nacheinander, jeweils eine.

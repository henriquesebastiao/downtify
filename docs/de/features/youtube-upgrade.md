---
icon: lucide/youtube
---

# YouTube-Downloads verbessern

YouTube und YouTube Music liefern Audio mit etwa **128–160 kbps**. Downtify speichert es in deinem gewählten Format, etwa MP3 320, aber die Angabe kann nicht zurückbringen, was die Quelle nicht hatte: Die Datei sagt 320 kbps, der Klang bleibt bei etwa 128. Echte Kopien mit 320 kbps kommen von Soulseek (slskd).

**YouTube-Downloads verbessern** findet diese Songs und ersetzt jeden **automatisch** durch eine echte Kopie von Soulseek: Es gibt nichts zu prüfen. Jede ersetzte Datei kommt in den [Musik-Papierkorb](music-trash.md), du kannst es also rückgängig machen. Hat Soulseek keine Kopie, die gut oder sicher genug ist, bleibt der Song einfach die YouTube-Kopie, und die Seite sagt, warum.

Nur Admins können es nutzen (siehe [Benutzer & Anmeldung](users.md#admins-and-users)). Es braucht [slskd](slskd-navidrome.md) und den [Musik-Papierkorb](music-trash.md).

## Öffnen

Öffne es über **Wartung → YouTube-Downloads verbessern**.

Das Öffnen des Abschnitts liest und schreibt nichts. Nichts wird ersetzt, bevor du **Starten** drückst (oder **Jede Nacht weitermachen** einschaltest).

## Was gefunden wird

- **Songs, die Downtify von YouTube oder YouTube Music heruntergeladen hat.** Downtify merkt sich, woher jeder Download kam.
- **Ältere verlustbehaftete Songs ohne bekannte Quelle** (heruntergeladen, bevor Downtify das festhielt). Jeder wird **einmal** geprüft: Wo seine hohen Frequenzen enden und wie er erstellt wurde. Eine YouTube-Umwandlung oder eine Grenze um 16 kHz verrät eine Quelle geringer Qualität, egal was die Angabe sagt. Dafür braucht der Server FFmpeg; ohne FFmpeg werden nur Songs mit bekannter YouTube-Quelle verbessert.

Songs von Soulseek, Deemix oder aus einem Musikordner bleiben unberührt, ebenso verlustfreie Dateien (FLAC). Ein Song, dessen Klang schon gut ist, erscheint unter **Schon gut** und wird nicht noch einmal geprüft.

## Wie ein Song verbessert wird

Für jeden Song sucht Downtify auf Soulseek genauso wie der [Bericht zu niedriger Bitrate](low-bitrate-report.md) und nimmt nur eine Kopie, die **besser als die echte Qualität des Songs** ist (etwa 128 kbps bei YouTube-Songs): zuerst MP3 mit 320 kbps, dann 256 kbps und mehr, dann andere verlustbehaftete Formate ab 256 kbps. Verlustfreie Kopien werden nicht verwendet, ein Format aus **Zu meidende Formate** ([Download-Einstellungen](download-settings.md)) nie.

Ist die Übereinstimmung eindeutig, lädt Downtify die Kopie herunter und prüft sie: lesbares Audio, der richtige Song, etwa gleich lang, wirklich besser als dein Song, und **ihr eigener Klang darf sie nicht ebenfalls als geringe Qualität verraten**. Eine Kopie, die besteht, ersetzt den Song genau wie **Ersetzen** im Bericht zu niedriger Bitrate: gleiche Tags, gleiches Cover und gleiche Lyrics, jede Playlist, jedes Like und jede Bewertung wandern mit, und die alte Datei kommt in den Musik-Papierkorb des Admins, der **Starten** gedrückt hat.

Eine Kopie, deren Klang sich weder in die eine noch in die andere Richtung beurteilen lässt, wird ebenfalls genommen: Sie hat alle anderen Prüfungen schon bestanden. Gibt es nur ungenaue Treffer (zum Beispiel einen Dateinamen ohne Interpret, der eine andere Version sein könnte), wird nichts heruntergeladen und der Song bleibt die YouTube-Kopie, unter **Nur schwache Treffer**.

Downtify schont slskd: ein Song nach dem anderen, eine halbe Minute zwischen zwei Songs und keine Verbesserung, solange deine eigenen Downloads laufen oder in der [Download-Warteschlange](download-queue.md) warten. Auch eine pausierte Download-Warteschlange hält es an, selbst wenn sie leer ist: Die Seite sagt dann **Wartet: Deine Download-Warteschlange ist pausiert**, mit einer Schaltfläche zur Warteschlange. Mit eingeschalteten [Plätzen für die Wartung](download-settings.md#slots-for-maintenance) arbeitet es an so vielen Songs gleichzeitig in eigenen Plätzen und wartet nicht mehr auf deine Downloads (eine pausierte Warteschlange hält es weiter an).

Im [Fokusmodus](maintenance.md#focus-mode) warten deine eigenen Downloads, und die Verbesserung bekommt alle Download-Plätze. Sie macht erst den aktuellen Song fertig. Sie bearbeitet nie mehr Songs gleichzeitig, als slskd annimmt: 8 je Art von Platz ([Parallele Downloads](download-settings.md#parallel-downloads) und [Plätze für die Wartung](download-settings.md#slots-for-maintenance)), also höchstens 16.

## Ausführen

- **Starten** beginnt einen Lauf im Hintergrund. Du kannst die Seite verlassen; der Lauf geht weiter und setzt nach einem Neustart von selbst wieder ein.
- **Stoppen** hält sofort an: ein Song, der noch lädt, wird abgebrochen und wartet auf den nächsten Lauf (eine schon geladene Kopie wird noch eingesetzt).
- **Jede Nacht weitermachen** bearbeitet jede Nacht um 3:00 (Serverzeit) bis zu 200 der übrigen Songs. Es ist standardmäßig aus.

Während ein Lauf geht, zeigt die Seite den aktuellen Song (oder **Wartet, bis deine Downloads fertig sind**) und beim ersten Mal, wie viele Songs ohne bekannte Quelle schon geprüft wurden. Die Zähler zeigen, wie viele Songs **Gefunden** wurden und wie viele **Wartend**, **Verbessert** und **Als YouTube-Kopie belassen** sind.

Auch die Seite **Warteschlange** zeigt den Lauf: **YouTube-Downloads werden verbessert**, wie viele Songs noch übrig sind, den aktuellen Song und einen Link zu dieser Seite. Läuft er gerade nicht, ist aber **Jede Nacht weitermachen** an, sagt eine unauffällige Zeile, dass er jede Nacht um 3:00 läuft.

Antwortet slskd nicht mehr oder verliert es das Soulseek-Netzwerk, hält der Lauf an und sagt das; der aktuelle Song wird beim nächsten Mal erneut versucht. Im [Nur-Bibliothek-Modus](library-only.md) läuft nichts.

## Als YouTube-Kopie belassene Songs

**Als YouTube-Kopie belassen** gruppiert nach Grund die Songs, für die Soulseek keine gute oder sichere Kopie hatte. Sie bleiben genau, wie sie waren. Jeder Grund sagt, was helfen kann, und **Songs zeigen** listet sie auf (die ersten 1.000 eines Grundes). Bei den Gründen, die bedeuten, dass keine Kopie gefunden oder akzeptiert wurde, sagt die Zeile jedes Songs, wann er versucht wurde und mit welchen Einstellungen; **Andere Einstellungen als jetzt** markiert Songs, die mit inzwischen geänderten Einstellungen versucht wurden. Diese Songs werden nie von selbst erneut versucht, weder beim nächsten Lauf noch nachts noch wenn sich Einstellungen ändern: Drücke **Erneut versuchen** bei einer Gruppe oder **Alle erneut versuchen** oder starte eine [erneute Prüfung](#rechecking), wenn du noch einmal suchen willst.

| Grund                                        | Was helfen kann                                                                                                                                                                         |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Niemand hat ihn geteilt**                  | Später erneut versuchen; ein längeres Zeitlimit der **Normalen Suche** gibt Suchen mehr Zeit                                                                                                         |
| **Keine Kopie passte zum Song**              | Die Tags des Songs prüfen; keine Einstellung ändert das; andere Versionen (Mix, Edit, Live, Remix…) werden absichtlich übersprungen, damit nie eine falsche Version deinen Song ersetzt |
| **Nur schwache Treffer**                     | Später erneut versuchen: Vielleicht taucht eine besser benannte Kopie auf                                                                                                               |
| **Übereinstimmung nicht nah genug**          | Später erneut versuchen; keine Einstellung ändert das                                                                                                                                   |
| **Keine Kopie gut genug**                    | Weniger **Zu meidende Formate**                                                                                                                                                         |
| **Keine Kopie besser als deine**             | Nichts: **Alle erneut versuchen** überspringt das                                                                                                                                       |
| **Die Suche hat nicht funktioniert**         | Erneut versuchen; ein längeres Zeitlimit der **Normalen Suche**                                                                                                                                      |
| **Kein Titel oder Interpret**                | In der Datei ergänzen; **Alle erneut versuchen** überspringt das                                                                                                                        |
| **Der Download wurde nicht fertig**          | Später erneut versuchen; ein längeres Zeitlimit der **Normalen Suche** oder **Zeitlimit in Warteschlange**                                                                                           |
| **Auch die Kopie war von geringer Qualität** | Erneut versuchen: Eine andere Kopie ist vielleicht echt                                                                                                                                 |

Das Zeitlimit der **Normalen Suche** und das **Zeitlimit in Warteschlange** stehen unter **Einstellungen → Downloads und Dateien → slskd-Qualität**; **Zu meidende Formate** unter **Einstellungen → Downloads und Dateien**. Bei den übrigen Gründen (falscher Song oder falsche Länge in der Kopie, der Musik-Papierkorb lehnt den Song ab, eine Datei ließ sich nicht schreiben) steht auf der Seite, was zu tun ist.

## Erneut prüfen

Hatte Soulseek keine gute genug Kopie, merkt sich Downtify, **wann** es gesucht hat und **nach welchen Einstellungen** es urteilte: die erlaubten Formate (MP3, M4A, OGG und Opus, abzüglich **Zu meidende Formate**), die Längentoleranzen und das feste Minimum dieser Aufgabe von 256 kbps. **Songs zeigen** zeigt das in der Zeile jedes Songs. Songs, die vor dem Speichern der Einstellungen versucht wurden, zeigen nur das Datum.

**Songs ohne slskd-Kopie erneut prüfen** sucht diese Songs bei Soulseek erneut, mit deinen Einstellungen, wie sie jetzt sind. Es umfasst die Gründe, die bedeuten, dass keine Kopie gefunden oder akzeptiert wurde: **Niemand hat ihn geteilt**, **Keine Kopie passte zum Song**, **Nur schwache Treffer**, **Übereinstimmung nicht nah genug**, **Keine Kopie gut genug**, **Keine Kopie besser als deine**, **Auch die Kopie war von geringer Qualität**, **Falscher Song in der Kopie**, **Andere Länge** und **Kein lesbares Audio**. Fehlgeschlagene Suchen und Downloads, fehlende Tags und Schreibfehler bleiben bei **Erneut versuchen**.

- Wähle **Alle**, **Vor einem Datum versucht** (der Beginn dieses Tages, dort wo du bist) oder **Mit anderen Einstellungen als jetzt versucht**. Der Button zeigt, wie viele Songs das sind, zum Beispiel **12 Songs erneut prüfen**. Songs, die vor dem Speichern der Einstellungen versucht wurden, gehören nicht zur dritten Auswahl; die Seite sagt, wie viele es sind.
- Nichts wird erneut geprüft, bis du den Button drückst: nicht nach einer Änderung der Einstellungen, nicht nachts und nicht nach einem Update.
- Eine erneute Prüfung ist eine Aufgabe in der [Wartung](maintenance.md)-Warteschlange: Sie wartet wie die anderen, bis sie dran ist, und es wartet immer nur eine erneute Prüfung (eine neue Auswahl ersetzt die wartende). Sie braucht slskd und den Musik-Papierkorb, wie **Starten**. **Stoppen** funktioniert wie bei einem Lauf.
- Sie versucht nur die Songs, die deine Auswahl beim Drücken des Buttons getroffen hat. Sie nimmt nie wartende Songs und sucht nie nach neuen. Nach einem Neustart macht sie mit den übrigen Songs weiter; nach **Stoppen** bleiben die übrigen, wie sie waren, bis du erneut prüfst.
- Eine bessere Kopie ersetzt den Song wie bei einem normalen Lauf: Die alte Datei kommt in den [Musik-Papierkorb](music-trash.md). Was hier zählt: **Zu meidende Formate** und die Längentoleranzen. Diese Aufgabe braucht immer mindestens 256 kbps, egal was deine slskd-Mindestbitrate sagt.

## Eine Verbesserung rückgängig machen

**Zuletzt verbessert** listet die zuletzt ersetzten Songs. Öffne den **Papierkorb** (**Papierkorb öffnen**) und stelle die alte Datei wieder her; sie kommt neben der neuen Kopie zurück. Lösche die neue Kopie aus der Bibliothek, wenn du sie nicht willst.

## API

| Methode | Pfad                                   | Beschreibung                                                                                   |
| ------- | -------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`         | Zähler, Gründe, ob ein Lauf geht, der nächtliche Schalter                                      |
| `GET`   | `/api/library/youtube-upgrade/files`   | Die Songs in einem Zustand (`?status=failed`, `upgraded`, … und `&reason=`)                    |
| `POST`  | `/api/library/youtube-upgrade/start`   | Einen Lauf starten (`409`, wenn slskd oder der Musik-Papierkorb aus ist)                       |
| `POST`  | `/api/library/youtube-upgrade/stop`    | Sofort anhalten (ein ladender Song wartet)                                                     |
| `POST`  | `/api/library/youtube-upgrade/retry`   | Gescheiterte Songs erneut versuchen (`{"reasons": [...]}` für bestimmte Gründe)                |
| `GET`   | `/api/library/youtube-upgrade/recheck` | Wie viele Songs eine erneute Prüfung versuchen würde (`?which=all`, `before` oder `different`) |
| `POST`  | `/api/library/youtube-upgrade/recheck` | Eine erneute Prüfung starten (`{"which": "all"}`; `409`, wenn kein Song passt)                 |
| `PUT`   | `/api/library/youtube-upgrade/nightly` | **Jede Nacht weitermachen** ein- oder ausschalten (`{"on": true}`)                             |

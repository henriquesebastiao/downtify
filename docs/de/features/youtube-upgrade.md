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

**Als YouTube-Kopie belassen** gruppiert nach Grund die Songs, für die Soulseek keine gute oder sichere Kopie hatte. Sie bleiben genau, wie sie waren. Jeder Grund sagt, was helfen kann, und **Songs zeigen** listet sie auf. Diese Songs werden nie von selbst erneut versucht, weder beim nächsten Lauf noch nachts noch wenn sich Einstellungen ändern: Drücke **Erneut versuchen** bei einer Gruppe oder **Alle erneut versuchen**, wenn du noch einmal suchen willst.

| Grund                                        | Was helfen kann                                                                                                                                                                         |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Niemand hat ihn geteilt**                  | Später erneut versuchen; ein längeres **Gesamtzeitlimit** gibt Suchen mehr Zeit                                                                                                         |
| **Keine Kopie passte zum Song**              | Die Tags des Songs prüfen; keine Einstellung ändert das; andere Versionen (Mix, Edit, Live, Remix…) werden absichtlich übersprungen, damit nie eine falsche Version deinen Song ersetzt |
| **Nur schwache Treffer**                     | Später erneut versuchen: Vielleicht taucht eine besser benannte Kopie auf                                                                                                               |
| **Übereinstimmung nicht nah genug**          | Später erneut versuchen; keine Einstellung ändert das                                                                                                                                   |
| **Keine Kopie gut genug**                    | Weniger **Zu meidende Formate**                                                                                                                                                         |
| **Keine Kopie besser als deine**             | Nichts: **Alle erneut versuchen** überspringt das                                                                                                                                       |
| **Die Suche hat nicht funktioniert**         | Erneut versuchen; ein längeres **Gesamtzeitlimit**                                                                                                                                      |
| **Kein Titel oder Interpret**                | In der Datei ergänzen; **Alle erneut versuchen** überspringt das                                                                                                                        |
| **Der Download wurde nicht fertig**          | Später erneut versuchen; ein längeres **Gesamtzeitlimit** oder **Zeitlimit in Warteschlange**                                                                                           |
| **Auch die Kopie war von geringer Qualität** | Erneut versuchen: Eine andere Kopie ist vielleicht echt                                                                                                                                 |

**Gesamtzeitlimit** und **Zeitlimit in Warteschlange** stehen unter **Einstellungen → Audioquellen → Qualität und Abgleich feinabstimmen**; **Zu meidende Formate** unter **Einstellungen → Downloads und Dateien**. Bei den übrigen Gründen (falscher Song oder falsche Länge in der Kopie, der Musik-Papierkorb lehnt den Song ab, eine Datei ließ sich nicht schreiben) steht auf der Seite, was zu tun ist.

## Eine Verbesserung rückgängig machen

**Zuletzt verbessert** listet die zuletzt ersetzten Songs. Öffne den **Papierkorb** (**Papierkorb öffnen**) und stelle die alte Datei wieder her; sie kommt neben der neuen Kopie zurück. Lösche die neue Kopie aus der Bibliothek, wenn du sie nicht willst.

## API

| Methode | Pfad                                   | Beschreibung                                                                    |
| ------- | -------------------------------------- | ------------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`         | Zähler, Gründe, ob ein Lauf geht, der nächtliche Schalter                       |
| `GET`   | `/api/library/youtube-upgrade/files`   | Die Songs in einem Zustand (`?status=failed`, `upgraded`, …)                    |
| `POST`  | `/api/library/youtube-upgrade/start`   | Einen Lauf starten (`409`, wenn slskd oder der Musik-Papierkorb aus ist)        |
| `POST`  | `/api/library/youtube-upgrade/stop`    | Sofort anhalten (ein ladender Song wartet)                                      |
| `POST`  | `/api/library/youtube-upgrade/retry`   | Gescheiterte Songs erneut versuchen (`{"reasons": [...]}` für bestimmte Gründe) |
| `PUT`   | `/api/library/youtube-upgrade/nightly` | **Jede Nacht weitermachen** ein- oder ausschalten (`{"on": true}`)              |

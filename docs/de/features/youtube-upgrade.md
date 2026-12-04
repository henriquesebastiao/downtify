---
icon: lucide/youtube
---

# YouTube-Downloads verbessern

YouTube und YouTube Music liefern Audio mit etwa **128–160 kbps**. Downtify speichert es in deinem gewählten Format, etwa MP3 320, aber die Angabe kann nicht zurückbringen, was die Quelle nicht hatte: Die Datei sagt 320 kbps, der Klang bleibt bei etwa 128. Echte Kopien mit 320 kbps kommen von Soulseek (slskd).

**YouTube-Downloads verbessern** findet diese Songs und ersetzt jeden **automatisch** durch eine echte Kopie von Soulseek. Jede ersetzte Datei kommt in den [Musik-Papierkorb](music-trash.md), du kannst es also rückgängig machen. Lässt sich ein Song nicht verbessern, sagt die Seite, warum und was helfen kann.

Nur Admins können es nutzen (siehe [Benutzer & Anmeldung](users.md#admins-and-users)). Es braucht [slskd](slskd-navidrome.md) und den [Musik-Papierkorb](music-trash.md).

## Öffnen

Öffne in der **Bibliothek** **Bibliothek verbessern** und drücke **Öffnen** unter **YouTube-Downloads verbessern**.

Das Öffnen der Seite liest und schreibt nichts. Nichts wird ersetzt, bevor du **Starten** drückst (oder **Jede Nacht weitermachen** einschaltest).

## Was gefunden wird

- **Songs, die Downtify von YouTube oder YouTube Music heruntergeladen hat.** Downtify merkt sich, woher jeder Download kam.
- **Ältere verlustbehaftete Songs ohne bekannte Quelle** (heruntergeladen, bevor Downtify das festhielt). Jeder wird **einmal** geprüft: Wo seine hohen Frequenzen enden und wie er erstellt wurde. Eine YouTube-Umwandlung oder eine Grenze um 16 kHz verrät eine Quelle geringer Qualität, egal was die Angabe sagt. Dafür braucht der Server FFmpeg; ohne FFmpeg werden nur Songs mit bekannter YouTube-Quelle verbessert.

Songs von Soulseek, Deemix oder aus einem Musikordner bleiben unberührt, ebenso verlustfreie Dateien (FLAC). Ein Song, dessen Klang schon gut ist, erscheint unter **Schon gut** und wird nicht noch einmal geprüft.

## Wie ein Song verbessert wird

Für jeden Song sucht Downtify auf Soulseek genauso wie der [Bericht zu niedriger Bitrate](low-bitrate-report.md) und nimmt nur eine Kopie, die **besser als die echte Qualität des Songs** ist (etwa 128 kbps bei YouTube-Songs): zuerst MP3 mit 320 kbps, dann 256 kbps und mehr, dann andere verlustbehaftete Formate ab 256 kbps. Verlustfreie Kopien werden nicht verwendet, ein Format aus **Zu meidende Formate** ([Download-Einstellungen](download-settings.md)) nie.

Ist die Übereinstimmung eindeutig, lädt Downtify die Kopie herunter und prüft sie: lesbares Audio, der richtige Song, etwa gleich lang, wirklich besser als dein Song, und **ihr eigener Klang darf sie nicht ebenfalls als geringe Qualität verraten**. Eine Kopie, die besteht, ersetzt den Song genau wie **Ersetzen** im Bericht zu niedriger Bitrate: gleiche Tags, gleiches Cover und gleiche Lyrics, jede Playlist, jedes Like und jede Bewertung wandern mit, und die alte Datei kommt in den Musik-Papierkorb des Admins, der **Starten** gedrückt hat.

Ist sich Downtify nicht sicher (eine Übereinstimmung, die eine andere Version sein könnte, oder eine Kopie, deren Klang sich nicht sicher prüfen lässt), wartet der Song stattdessen unter **Zur Prüfung**.

Die Songs werden einzeln bearbeitet, mit einer kurzen Pause dazwischen, damit Downloads ihre Plätze behalten.

## Ausführen

- **Starten** beginnt einen Lauf im Hintergrund. Du kannst die Seite verlassen; der Lauf geht weiter und setzt nach einem Neustart von selbst wieder ein.
- **Stoppen** hält nach dem aktuellen Song an.
- **Jede Nacht weitermachen** bearbeitet jede Nacht um 3:00 (Serverzeit) bis zu 200 der übrigen Songs. Es ist standardmäßig aus.

Während ein Lauf geht, zeigt die Seite den aktuellen Song und beim ersten Mal, wie viele Songs ohne bekannte Quelle schon geprüft wurden. Die Zähler zeigen, wie viele Songs **Gefunden** wurden und wie viele **Wartend**, **Verbessert**, **Nicht verbessert** und **Zur Prüfung** sind.

Antwortet slskd nicht mehr oder verliert es das Soulseek-Netzwerk, hält der Lauf an und sagt das; der aktuelle Song wird beim nächsten Mal erneut versucht. Im [Nur-Bibliothek-Modus](library-only.md) läuft nichts.

## Wenn ein Song nicht verbessert werden kann

**Nicht verbessert** gruppiert die Songs nach Grund. Jeder Grund sagt, was helfen kann, oft eine slskd-Einstellung, und **Songs zeigen** listet sie auf. Ein gescheiterter Song wird nicht bei jedem Lauf erneut versucht: Drücke **Erneut versuchen** bei einer Gruppe oder **Alle erneut versuchen**. Wenn du die slskd-Einstellungen speicherst, werden diese Songs beim nächsten Lauf ebenfalls erneut versucht; von selbst startet nichts.

| Grund                                        | Was helfen kann                                                                               |
| -------------------------------------------- | --------------------------------------------------------------------------------------------- |
| **Niemand hat ihn geteilt**                  | Später erneut versuchen; ein längeres **Gesamtzeitlimit** gibt Suchen mehr Zeit               |
| **Keine Kopie passte zum Song**              | Die Tags des Songs prüfen; keine Einstellung ändert das                                       |
| **Übereinstimmung nicht nah genug**          | Später erneut versuchen; keine Einstellung ändert das                                         |
| **Keine Kopie gut genug**                    | Weniger **Zu meidende Formate**                                                               |
| **Keine Kopie besser als deine**             | Nichts: **Alle erneut versuchen** überspringt das                                             |
| **Die Suche hat nicht funktioniert**         | Erneut versuchen; ein längeres **Gesamtzeitlimit**                                            |
| **Kein Titel oder Interpret**                | In der Datei ergänzen; **Alle erneut versuchen** überspringt das                              |
| **Der Download wurde nicht fertig**          | Später erneut versuchen; ein längeres **Gesamtzeitlimit** oder **Zeitlimit in Warteschlange** |
| **Auch die Kopie war von geringer Qualität** | Erneut versuchen: Eine andere Kopie ist vielleicht echt                                       |
| **Du hast die Kopie abgelehnt**              | **Erneut versuchen** bei der Gruppe; **Alle erneut versuchen** überspringt das                |

**Gesamtzeitlimit** und **Zeitlimit in Warteschlange** stehen unter **Einstellungen → Audioquellen → Qualität und Abgleich feinabstimmen**; **Zu meidende Formate** unter **Einstellungen → Downloads und Dateien**. Bei den übrigen Gründen (falscher Song oder falsche Länge in der Kopie, der Musik-Papierkorb lehnt den Song ab, eine Datei ließ sich nicht schreiben) steht auf der Seite, was zu tun ist.

## Zur Prüfung

Jeder Song unter **Zur Prüfung** zeigt, warum Downtify unsicher war, und die gefundene Kopie: Qualität, Größe, die teilende Person und wie gut sie passt. **Annehmen** lädt die Kopie bei Bedarf herunter, prüft sie und ersetzt den Song (eine Kopie, deren Klang geringe Qualität zeigt, wird trotzdem abgelehnt). **Ablehnen** lässt deine Datei, wie sie ist, und der Song wandert als **Du hast die Kopie abgelehnt** zu **Nicht verbessert**.

## Eine Verbesserung rückgängig machen

**Zuletzt verbessert** listet die zuletzt ersetzten Songs. Öffne den **Papierkorb** (**Papierkorb öffnen**) und stelle die alte Datei wieder her; sie kommt neben der neuen Kopie zurück. Lösche die neue Kopie aus der Bibliothek, wenn du sie nicht willst.

## API

| Methode | Pfad                                         | Beschreibung                                                                    |
| ------- | -------------------------------------------- | ------------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`               | Zähler, Gründe, ob ein Lauf geht, der nächtliche Schalter                       |
| `GET`   | `/api/library/youtube-upgrade/files`         | Die Songs in einem Zustand (`?status=failed`, `review`, …)                      |
| `POST`  | `/api/library/youtube-upgrade/start`         | Einen Lauf starten (`409`, wenn slskd oder der Musik-Papierkorb aus ist)        |
| `POST`  | `/api/library/youtube-upgrade/stop`          | Nach dem aktuellen Song anhalten                                                |
| `POST`  | `/api/library/youtube-upgrade/retry`         | Gescheiterte Songs erneut versuchen (`{"reasons": [...]}` für bestimmte Gründe) |
| `POST`  | `/api/library/youtube-upgrade/review/accept` | Die Kopie eines Songs annehmen (`{"file": ...}`)                                |
| `POST`  | `/api/library/youtube-upgrade/review/reject` | Die Kopie eines Songs ablehnen (`{"file": ...}`)                                |
| `PUT`   | `/api/library/youtube-upgrade/nightly`       | **Jede Nacht weitermachen** ein- oder ausschalten (`{"on": true}`)              |

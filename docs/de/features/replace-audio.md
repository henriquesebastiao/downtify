---
icon: lucide/replace
---

# Audio ersetzen

Downtify wählt das Audio für jeden Song automatisch aus, und manchmal wählt es das falsche: einen anderen Song mit demselben Namen, einen Live-Mitschnitt, einen Remix oder einen Upload mit langem Intro. Mit **Audio ersetzen** wählst du die richtige Version von Hand aus. Der Titel behält überall seinen Platz — in seinen Playlists, M3U-Dateien, Likes und gekoppelten Apps — und nur das Audio ändert sich.

Nur Admins können Audio ersetzen (siehe [Benutzer und Anmeldung](users.md#admins-and-users)).

## Das Audio eines Titels ersetzen

1. Öffne in der **Bibliothek** das Menü des Titels (Rechtsklick oder die Schaltfläche **⋯**) und wähle **Audio ersetzen …**.
2. Downtify sucht auf **YouTube Music** und **YouTube** nach „Künstler - Titel“ und listet auf, was es findet. Ändere die Suche oder füge einen YouTube- oder YouTube-Music-Link zu einem Video oder Song ein, um genau den gewünschten Upload zu bekommen.
3. Wähle eine Version. Jede zeigt, woher sie stammt und wie lang sie ist, neben der Länge deiner Datei. Eine Version, die höchstens 3 Sekunden von der Länge deiner Datei abweicht, wird hervorgehoben. Die Schaltfläche ↗ öffnet sie auf YouTube, damit du vor der Auswahl reinhören kannst.
4. Drücke **Audio ersetzen**. Das Ersetzen läuft wie ein Download: Es zeigt seinen Fortschritt im Dialog und in der **Warteschlange**, und der Dialog meldet, wann es fertig ist.

Schlägt es fehl (das Video ist nicht verfügbar oder YouTube verlangt eine Anmeldung — siehe [YouTube-Cookies](youtube-cookies.md)), bleibt deine Datei genau so, wie sie war. **Erneut versuchen** in der Warteschlange probiert dasselbe Video noch einmal, und das Einfügen eines anderen Links dort ersetzt stattdessen mit diesem.

## Eine Datei von Soulseek auswählen

Ist [slskd](slskd-navidrome.md) eingerichtet, hat der Dialog einen Umschalter **YouTube / Soulseek**. Wähle **Soulseek**, und Downtify durchsucht das Netzwerk nach dem Titel; das kann ein bis zwei Minuten dauern.

1. Alle gefundenen Audiodateien werden aufgelistet (bis zu 60), nicht nur die, die Downtify von selbst herunterladen würde. Zuerst kommen Dateien, deren Name zum Titel passt (markiert mit **Passt gut**), dann die, die sofort gesendet werden können, dann die bessere Qualität.
2. Jede zeigt Dateiname und Ordner, Format und Bitrate, Länge, Größe, wer sie teilt und wie viele in dessen Warteschlange stehen. Eine Länge, die höchstens 3 Sekunden von der deiner Datei abweicht, ist hervorgehoben; ist deine Datei die falsche Version, achte stattdessen auf die Länge der richtigen.
3. Ändere die Suche, um andere Wörter zu verwenden (weniger Wörter finden mehr), wähle eine Datei und drücke **Audio ersetzen**.

Downtify lädt genau diese Datei über slskd herunter und verwendet sie wie eine eigene Datei (siehe unten): unverändert, wenn sie im Format des Titels vorliegt, sonst umgewandelt. Ihre Tags werden nicht geprüft, denn du hast sie ausgewählt. Nimmt die Person, die sie teilt, den Download nicht an oder kommt sie nicht rechtzeitig an, bleibt deine Datei, wie sie war: Wähle eine andere.

## Eine Datei von deinem Gerät verwenden

Ist die richtige Version nicht auf YouTube (ein CD-Rip, ein Soulseek-Download, eine Datei, die dir jemand geschickt hat), verwende deine eigene Datei:

1. Drücke im Dialog unter **Oder eine Datei von deinem Gerät verwenden** auf **Datei auswählen…** und wähle die Audiodatei.
2. Drücke **Audio ersetzen**. Die Datei wird hochgeladen, darauf geprüft, dass sie lesbares Audio ist, und bekommt die Tags der alten Datei.

Eine Datei im eigenen Format des Titels (eine `.mp3` für eine `.mp3`) wird genau so verwendet, wie sie ist. Ein anderes Format (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.aiff`, `.aac` oder `.webm`) wird mit der in den [Download-Einstellungen](download-settings.md) gewählten Bitrate in das Format des Titels umgewandelt; nimm also dasselbe Format, wenn du es hast. Das funktioniert auch im Nur-Bibliothek-Modus, da nichts aus dem Internet geholt wird.

## Downloads lassen eine ersetzte Datei in Ruhe

Ist **Bei vorhandener Datei erneut herunterladen** an, würde ein späterer Download desselben Songs (aus einer anderen überwachten Playlist, einer Künstlerbeobachtung oder einem Playlist-Download) deinen Ersatz mit dem überschreiben, was die automatische Suche findet. Deshalb merkt sich Downtify jede Datei, deren Audio du ersetzt hast, egal auf welchem Weg, und ein solcher Download zählt sie stattdessen als bereits heruntergeladen. Auch [Bibliothek verbessern](library-upgrade.md) tauscht ihr Audio nicht aus; Cover, Songtexte und Tags können weiterhin verbessert werden.

Der Dialog zeigt an, wenn das Audio eines Titels von Hand ersetzt wurde. **Downloads dürfen sie ersetzen** hebt das für diese Datei auf.

## Was gleich bleibt

- **Die Datei.** Das neue Audio wird im selben Pfad und im selben Format geschrieben: Eine `.mp3` bleibt MP3 (mit der in den [Download-Einstellungen](download-settings.md) gewählten Bitrate), eine `.flac` bleibt FLAC und so weiter. So zeigen alle Playlists, M3U-Dateien, gelikten Songs, Navidrome-Einträge und gekoppelten Apps, die auf die Datei verweisen, weiterhin auf sie.
- **Die Tags.** Titel, Künstler, Album, Titelnummer, Jahr, Cover, eingebettete Songtexte und alle anderen Tags werden unverändert von der alten Datei auf das neue Audio kopiert. Die `.lrc`-Begleitdatei bleibt unberührt. Synchrone Songtexte waren auf das alte Audio getaktet: Beginnt die neue Version an anderer Stelle, können sie verschoben sein.
- **Das Datum.** Die Datei behält ihr Änderungsdatum und springt deshalb nicht an die Spitze von „Kürzlich hinzugefügt“.

Ersetzt werden können nur `.mp3`-, `.flac`-, `.m4a`-, `.ogg`- und `.opus`-Dateien — die Formate, die Downtify schreibt.

## So funktioniert es

Das gewählte Video wird unter einem temporären Namen, den die Bibliothek ignoriert (`<Name>.downtify-upgrade.<ext>`), neben die Datei heruntergeladen, in das Format der Datei umgewandelt, auf lesbares Audio geprüft, mit den Tags der alten Datei versehen und erst dann über die alte Datei verschoben. Die API steht in der [API-Referenz](../api-reference.md#get-apilibraryreplacecandidates).

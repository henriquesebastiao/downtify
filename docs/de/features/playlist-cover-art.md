---
icon: lucide/image
---

# Playlist-Cover

Downtify kann das eigene Cover einer Playlist neben ihrer [M3U-Datei](m3u-export.md) speichern, damit Medienserver und Dateimanager das echte Artwork der Playlist statt eines generischen Symbols anzeigen.

Standardmäßig an. Ausschalten unter **Einstellungen → Downloads und Dateien → Playlist-Cover speichern**.

## Wohin die Datei kommt

Das Cover wird mit **demselben Namen und im selben Ordner wie die M3U der Playlist** geschrieben, nur mit der Endung `.jpg`:

```
<downloads>/<Playlist-Name>/<Playlist-Name>.m3u
<downloads>/<Playlist-Name>/<Playlist-Name>.jpg
```

Sind *Nach Künstler sortieren* oder *Nach Album sortieren* aktiv, verteilen sich die Titel auf Künstlerordner, und die M3U liegt in einem zentralen Verzeichnis `Playlists/` (siehe [Dateiorganisation](file-organization.md)) — das Cover folgt ihr:

```
<downloads>/Playlists/<Playlist-Name>.m3u
<downloads>/Playlists/<Playlist-Name>.jpg
```

::: info Es braucht die M3U
Ist **M3U-Playlists erstellen** aus, wird auch kein Cover gespeichert: Downtify legt das Bild anhand des M3U-Pfads ab, ohne M3U gibt es keinen Ort dafür. Die Einstellung ist ausgeblendet, solange das Schreiben von M3U aus ist.
:::

## Quellen und Auflösung

| Quelle | Auflösung |
|--------|-----------|
| **Spotify** | Die größte Größe, die Spotify hat: 1280×1280 für Spotifys eigene Playlists und Mixe („Disney Hits“, „Chill Mix“, „This Is …“), auch wenn ihre Seite nur 640 oder 320 nennt. Andere Playlists bekommen das größte Bild, das ihre Seite anbietet |
| **YouTube Music** | Immer in 1200×1200 angefordert, unabhängig von der [Cover-Auflösung](download-settings.md#cover-art-resolution), die nur die Cover einzelner Titel betrifft |
| **Deezer** | 1200×1200, obwohl Deezer höchstens 1000 nennt |

Beide Dienste liefern für diese URLs JPEG, auch wenn das Original-Artwork ein PNG war; die Datei wird daher immer als `.jpg` gespeichert. Gibt es die größere Größe für ein Bild nicht, wird die größte genannte verwendet.

## Wann es heruntergeladen wird

**Vor den Titeln**, in beiden Fällen — der Ordner sieht schon während des Füllens wie die Playlist aus, und ein Medienserver, der mitten im Download scannt, findet das Artwork statt eines kahlen Ordners:

- **Ein manueller Playlist-Download** — einmal, sobald der Playlist-Name aufgelöst ist, vor dem ersten Titel.
- **[Playlist-Überwachung](playlist-monitor.md)** — einmal pro Durchlauf, der etwas herunterzuladen hat, vor dem ersten Titel dieses Durchlaufs. Ein Durchlauf, der nichts Neues findet, holt es nicht erneut.

Ein gespeichertes Bild wird nie durch eine kleinere Kopie desselben Bildes ersetzt, etwa wenn die größere Größe bei einer Prüfung nicht antwortete. Ein neues Bild beim Dienst ersetzt das alte, egal wie groß es ist.

Schlägt das Auflösen oder Herunterladen des Covers fehl (Netzwerkfehler, Playlist ohne Artwork), wird das protokolliert und übersprungen — der Download selbst wird dadurch nie aufgehalten oder zum Scheitern gebracht.

## Ältere Bilder verbessern

Bilder, die eine ältere Downtify-Version gespeichert hat, können kleiner sein als das, was der Dienst heute hat: 300 oder 320 Pixel, wo es 1280 gibt. Das Bild einer überwachten Playlist holt bei ihrer nächsten Prüfung von selbst auf. Um alle auf einmal zu machen, nutze **Cover prüfen** oder **Cover verbessern**. Dieselben Knöpfe gibt es an drei Stellen: unter **Einstellungen → Downloads und Dateien** bei **Playlist-Cover speichern**; im Abschnitt **Kleine Playlist- und Album-Cover** des [Doktors](doctor.md); und in der Liste **Aufgabe starten** der Seite [Wartung](maintenance.md), die immer verbessert.

- **Cover prüfen** listet jedes Bild, das größer sein kann, mit seiner Größe jetzt und danach, und ändert nichts. **N Cover verbessern** unter der Liste erledigt es dann.
- **Cover verbessern** sucht und ersetzt in einem Durchgang.

Geprüft wird jede überwachte Playlist mit gespeichertem Bild und jeder Albumordner im Download-Ordner, der eine `cover.jpg` hat. Die `cover.jpg` eines Albums wird durch das größte Cover in seinen Songs ersetzt, wenn dieses größer ist; nachdem das [Bibliotheks-Upgrade](library-upgrade.md) den Songs 1200-Pixel-Cover gegeben hat, folgt also das Ordnerbild. Downloads und das Bibliotheks-Upgrade machen das ab jetzt auch von selbst. Ordner eines [vorhandenen Musikordners](external-library.md) bleiben unberührt. Die Prüfung wartet wie die anderen großen Aufgaben auf ihren Zug, und **Stoppen** beendet sie zwischen zwei Bildern.

## In der Downtify-Oberfläche

Eine Playlist mit eigenem Artwork (heruntergeladen mit einer Spotify- oder YouTube-Playlist) zeigt es überall, wo die Bibliothek Playlists auflistet — im Raster, auf der Playlist-Seite, in der Seitenleiste und im Player. Playlists ohne eigenes Artwork sowie in der Bibliothek angelegte Playlists zeigen ein Mosaik aus bis zu vier verschiedenen Titel-Covern: zwei nebeneinander, drei als hohe Kachel links plus zwei gestapelte rechts, vier als 2×2-Raster. Dieselbe Collage wird als `<Playlist-Name>.jpg` neben der M3U einer manuellen Playlist geschrieben, damit auch Navidrome sie sieht, und neu erstellt, sobald du Songs hinzufügst oder entfernst.

## Navidrome

Nichts zu konfigurieren: Navidrome ermittelt das Playlist-Artwork aus einem **Sidecar-Bild** — einer nach der Playlist benannten Datei im selben Ordner —, und genau das schreibt Downtify. Solange der Musikordner von Navidrome deinen Download-Ordner abdeckt, erscheint das Artwork beim nächsten Scan. Ein API-Aufruf von Downtify ist nicht beteiligt. Siehe [slskd und Navidrome](slskd-navidrome.md#navidrome).

## Aufräumen

Das Löschen einer Playlist auf der Bibliotheksseite entfernt ihr Cover zusammen mit M3U und Titeln — siehe [Eine Playlist löschen](slskd-navidrome.md#deleting-a-playlist).

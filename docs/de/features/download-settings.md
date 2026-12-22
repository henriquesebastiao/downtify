---
icon: lucide/sliders-horizontal
---

# Download-Einstellungen

Öffne **Einstellungen** in der Seitenleiste (am Handy: **Mehr → Einstellungen**). Die Seite ist in Bereiche gegliedert — Allgemein, Audioquellen, Downloads und Dateien, Tags und Songtexte, Navidrome, Bibliothek und Über. Änderungen werden zurückgehalten, bis du in der unten erscheinenden Leiste auf **Änderungen speichern** drückst; wer die Seite mit ungespeicherten Änderungen verlässt, wird vorher gefragt. Einstellungen werden auf die Festplatte geschrieben und überstehen Container-Neustarts.

Um eine bestimmte Einstellung zu finden, tippe ein paar Wörter ihres Namens — oder dessen, was sie tut — oben auf der Seite in **Einstellungen durchsuchen**, zum Beispiel *Cover*, *Discord* oder *Diagnose*. Die Treffer zeigen Einstellungen, Schaltflächen wie **Diagnose exportieren** und ganze Bereiche, jeweils mit dem Bereich, in dem sie stehen. Wähle einen aus (oder drücke **Enter** für den ersten), und die Seite öffnet diesen Bereich, scrollt dorthin und hebt ihn kurz hervor. Durchsucht werden nur die Bereiche, die du öffnen darfst.

## Format

| Format | Endung | Hinweise |
|--------|-----------|-------|
| MP3 | `.mp3` | Standard. Universelle Kompatibilität. |
| FLAC | `.flac` | Verlustfrei. Die Bitrate-Einstellung wird ignoriert. |
| M4A | `.m4a` | AAC in einem MPEG-4-Container. Gut für Apple-Geräte. |
| OGG | `.ogg` | Ogg Vorbis. Offenes Format, gutes Verhältnis von Qualität zu Größe. |
| OPUS | `.opus` | Beste Kompression bei niedrigen Bitraten. |
| Original | varies | Behält den besten verfügbaren Audiostream ohne erneute Kodierung bei. Die Dateiendung richtet sich nach der Quelle (z. B. `.opus` oder `.m4a`). |

## Bitrate

Verfügbar für verlustbehaftete Formate (MP3, M4A, OGG, OPUS). FLAC ignoriert diese Einstellung.

| Option | Kbps |
|--------|------|
| Niedrig | 128 |
| Mittel | 192 |
| Hoch | 256 |
| Beste | **320** (Standard) |

Das heruntergeladene Audio wird für jedes verlustbehaftete Format mit der gewählten Bitrate kodiert. Hat das von YouTube gelieferte Audio bereits den Ziel-Codec bei ungefähr dieser Bitrate (z. B. der AAC-Stream mit ~128 kbps für **M4A @ 128**), wird es unverändert übernommen statt neu kodiert, denn eine Neukodierung würde nur Qualität kosten.

::: info Eine höhere Bitrate bringt keine zusätzliche Qualität
Das Audio von YouTube reicht höchstens bis etwa **128–160 kbps** (AAC oder Opus), und Downtify lädt immer den besten verfügbaren Stream. Mit 256 oder 320 kbps kodiert, entstehen größere Dateien, die diese Quelle originalgetreu bewahren, aber keine Details zurückbringen können, die die Quelle nie hatte. Wähle eine niedrigere Bitrate, wenn dir die Dateigröße wichtiger ist.
:::

## YouTube-Qualität und das Original behalten

Was YouTube wirklich liefert und was es bedeutet, das Original zu behalten:

- **Was YouTube herunterlädt.** Mit einem kostenlosen Konto (mit oder ohne Cookies) Opus mit etwa 130–160 kbit/s oder AAC mit 128 kbit/s. YouTube liefert nie MP3. Premium bringt zusätzlich AAC 256.
- **Nachdem Downtify es in „MP3 320“ umgewandelt hat.** Die Datei sagt 320, klingt aber weiter wie das Opus, aus dem sie stammt (etwa Mid oder Low auf den slskd-Stufen) oder einen Hauch schlechter, weil die Umwandlung eines verlustbehafteten Formats in ein anderes noch etwas mehr verliert. Die Datei ist etwa 2,5-mal so groß wie das Original (ein Song von 4 Minuten: etwa 3,9 MB als Opus gegenüber etwa 9,6 MB als MP3 320).
- **Fazit.** Eine höhere MP3-Bitrate für YouTube-Downloads macht die Dateien größer, nicht besser.
- **Stattdessen das Original (Opus) behalten.** Prüfe, ob jede App, jeder Player und jeder Lautsprecher, die du nutzt, Opus abspielen kann. Sonos-Lautsprecher können Opus-Dateien überhaupt nicht abspielen. Navidrome und Player-Apps können beim Streamen unterwegs umwandeln, aber das ist eine weitere verlustbehaftete Umwandlung und kann zu Wiedergabeaussetzern führen.

**Originalton von YouTube behalten** (Einstellungen → Downloads und Dateien → Audio, standardmäßig aus) schaltet das ein: YouTube-Songs behalten ihr eigenes Opus (oder M4A, wenn Opus unter [Zu meidende Formate](#formats-to-avoid) steht) ohne Umwandlung. Das **Format** oben gilt dann nur für andere Quellen, und die **Bitrate** gilt nicht für YouTube-Songs.

Wenn du „Original behalten“ einschaltest (oder das **Format** änderst) und dann mit eingeschaltetem **Bei vorhandener Datei erneut herunterladen** und ausgeschaltetem **Nur durch gleich gutes oder besseres Audio ersetzen** erneut herunterlädst, kann `Song.mp3` neben `Song.opus` liegen bleiben. Siehe [Ein anderes Format lässt die alte Datei zurück](#overwrite-existing-files).

## Zu meidende Formate

Downloads bringen nie eine Datei in diesen Formaten in deine Bibliothek, egal aus welcher Quelle. slskd lässt solche Dateien bei der Auswahl weg, was auch immer seine [Qualitätsleiter](slskd-navidrome.md#the-quality-ladder) sagt, und eine Quelle, die trotzdem eine liefert (Deemix oder eine Datei, die slskd schon hatte), gilt als hätte sie nichts gefunden, sodass die nächste Quelle versucht wird. YouTube- und SoundCloud-Downloads werden ins **Format** oben umgewandelt und ergeben nie eine. Das Download-Format selbst kann nicht gemieden werden. Dateien, die schon in der Bibliothek sind, wandelt der Doctor unter **Formate umwandeln** um. Die Ausnahme ist **Originalton von YouTube behalten**: Ist es an, werden YouTube-Songs nicht umgewandelt, behält aber nie ein gemiedenes Format.

## Heruntergeladenes Audio prüfen

**Einstellungen → Downloads und Dateien → Heruntergeladenes Audio prüfen** (standardmäßig an) dekodiert jeden von YouTube oder SoundCloud heruntergeladenen Titel einmal, direkt nach dem Download und bevor er ins **Format** oben umgewandelt wird – die Prüfung wirkt also mit jedem Format. Sie vergleicht die Länge, die sich tatsächlich dekodieren lässt, mit der Länge im Dateikopf und mit der Länge, die YouTube (oder SoundCloud) für das Video angibt. Hin und wieder liefert YouTube einen beschädigten Stream – meist sein Premium-Opus-Format (774, das yt-dlp wählt, wenn deine Cookies zu einem YouTube-Premium-Konto gehören): Der Dateikopf sagt 59 Minuten, aber nur zweieinhalb lassen sich dekodieren, oder das Dekodieren läuft in Tausende Fehler. Unverändert umgewandelt, würde daraus eine sauber wirkende Datei, die zu kurz ist oder stottert. Stattdessen wird er gelöscht und das nächstbeste Format desselben Videos heruntergeladen, bis zu drei weitere; die Warteschlange zeigt währenddessen *Checking audio*. Kommt jedes Format beschädigt an, schlägt der Download mit einer entsprechenden Meldung fehl, und nichts wird behalten.

Als beschädigt gilt ein Download, der mehr als 3 Sekunden oder 10 % (je nachdem, was mehr ist) kürzer dekodiert, als sein Dateikopf oder die Länge des Videos angibt, oder dessen Dekodieren 50 oder mehr Fehler meldet; ein sauberer Download meldet keinen. Die Prüfung kostet pro Titel einen Moment. Kann ffmpeg sie nicht ausführen, bleibt die Datei erhalten, und der Grund wird protokolliert. **Audio ersetzen** durchläuft dieselbe Prüfung; Dateien von slskd und Deemix werden nicht dekodiert. Schalte die Einstellung aus, um jeden Download so zu behalten, wie er ankommt.

## Vorlage für den Dateinamen

Die Standardvorlage für den Dateinamen lautet:

```
{artists} - {title}
```

Sie erzeugt Dateinamen wie `The Night Owls - Do I Still Recall.mp3`.

Verfügbare Tokens:

| Token | Beschreibung |
|-------|-------------|
| `{title}` | Titel des Songs |
| `{artists}` | Alle genannten Künstler, durch Kommas getrennt (z. B. `Christina Aguilera, Lil' Kim, Mýa, P!nk`) |
| `{artist}` | Nur der erste genannte Künstler (z. B. `Christina Aguilera`). Ein Name mit Komma wie `Earth, Wind & Fire` bleibt ganz. |
| `{album}` | Albumname |
| `{tracknumber}` | Position des Titels auf seinem Album, auf 2 Stellen mit Nullen aufgefüllt (z. B. `01`, `12`). Leer, wenn die Quelle keine Titelnummer hat (z. B. bei einem Freitext-/YouTube-Suchergebnis). |
| `{year}` | Erscheinungsjahr (z. B. `2025`). Leer, wenn die Quelle kein Veröffentlichungsdatum hat (z. B. bei einem Freitext-/YouTube-Suchergebnis). |

Die Vorlage kann auch `/` enthalten, um Unterordner anzulegen. Zum Beispiel, um eine Bibliothek als `Künstler/Album (2025)/01 - Titel.mp3` aufzubauen — praktisch beim Herunterladen einer ganzen Diskografie, da jedes Album samt Erscheinungsjahr in einem eigenen Ordner landet:

```
{artist}/{album} ({year})/{tracknumber} - {title}
```

Nimm in einem Ordner `{artist}` statt `{artists}`: mit `{artists}` bekommt ein Song mit Gästen einen eigenen Ordner (`Christina Aguilera, Lil' Kim, Mýa, P!nk/`), statt beim ersten Künstler zu landen.

::: info
Das ist unabhängig von den Schaltern **Nach Künstler sortieren** / **Nach Album sortieren** — diese leiten Playlist-/Album-Downloads in gemeinsame Ordner pro Künstler oder pro Album in deiner ganzen Bibliothek (siehe [Dateiorganisation](file-organization.md)). `{tracknumber}` und `{year}` erlauben es einer Vorlage wie der obigen lediglich, dasselbe Layout von Hand, Titel für Titel, aufzubauen, ohne diese Schalter einzuschalten.
:::

::: tip Compilations
Die Vorlage gilt für einen Titel einer Various-Artists-Compilation wie für jeden anderen: `{artist}` ist der eigene erste Künstler des Titels, nie „Various Artists“. Siehe [Mehrere Künstler und Compilations](file-organization.md#several-artists-and-compilations).
:::

## Parallele Downloads

Steuert, wie viele Songs gleichzeitig heruntergeladen werden. Wähle eine Voreinstellung (1, 2, 3, 5, 8) oder gib im Zahlenfeld daneben einen beliebigen Wert von **1 bis 30** ein.

| Wert | Verhalten |
|-------|-----------|
| **1** | Sequenziell — ein Song nach dem anderen (am sichersten, geringster Ressourcenverbrauch) |
| **3** | Standard. Guter Kompromiss aus Geschwindigkeit und Stabilität. |
| **8** | Schneller bei großen Playlists |
| **bis 30** | Am besten für sehr schnelle Verbindungen; braucht mehr CPU und Bandbreite und erhöht die Chance, von YouTube gedrosselt zu werden. |

Das Limit gilt für jeden Batch-Download — Playlist-/Album-Downloads, den Batch-Queue-Endpunkt und CSV-[Bibliotheksimporte](library-import.md) — sowie für die Abfragen der Synchronisierung der **[Vorhandenen Musikordner](external-library.md)** (Songtexte, Cover, Genre). Es gilt auch für die Prüfungen der [Playlist-Überwachung](playlist-monitor.md): Die Downloads einer Überwachung warten wie alle anderen auf einen freien Platz und stehen solange als wartend in der Warteschlange. Viele Überwachungen auf einmal hinzuzufügen, **Jetzt prüfen** oder **Alle fehlenden herunterladen** starten so nie mehr Downloads als hier eingestellt. Eine Änderung dieses Werts in den Einstellungen wirkt sofort ohne Neustart; der Server begrenzt jeden Wert außerhalb von `1–30`.

## Plätze für die Wartung

Download-Plätze nur für Wartungsaufgaben: Songs aus dem [Bericht zu niedriger Bitrate](low-bitrate-report.md) ersetzen und [YouTube-Downloads verbessern](youtube-upgrade.md). **Audio ersetzen** in der Bibliothek ist eine Korrektur von Hand und nutzt deshalb weiter die normalen Plätze. Wähle **Aus (geteilt)**, die Voreinstellung, oder **1 bis 8**.

- **Aus**: Diese Aufgaben teilen sich die Plätze von **Parallele Downloads** mit allen anderen Downloads, wie bisher.
- **1 bis 8**: Sie bekommen so viele eigene Plätze, zusätzlich zu **Parallele Downloads**. Normale Downloads nutzen sie nie, und Wartungsaufgaben nutzen nie die normalen. Eine lange Verbesserung wartet also nicht auf deine Downloads, und deine Downloads warten nie auf sie. Mit 8 parallelen Downloads und 2 Plätzen für die Wartung laden bis zu 10 Songs gleichzeitig.

**YouTube-Downloads verbessern** arbeitet dann an so vielen Songs gleichzeitig, wie es Plätze gibt, und wartet nicht mehr, bis deine eigenen Downloads fertig sind (eine pausierte Download-Warteschlange hält es weiter an). Die slskd-Suchen und -Übertragungen dieser Aufgaben nutzen dieselben Plätze. Die empfohlene Container-Grenze auf der Seite [Wartung](maintenance.md) zählt diese Plätze als Downloads. Eine Änderung gilt ohne Neustart.

Solange der [Fokusmodus](maintenance.md#focus-mode) an ist, nutzen diese Aufgaben und **Audio ersetzen** alle Plätze zusammen.

## Pause zwischen Downloads

Lässt Downtify nach dem Abschluss eines Songs eine konfigurierbare Anzahl Sekunden warten, bevor der nächste beginnt, statt die Anfragen direkt hintereinander abzufeuern.

| Wert | Verhalten |
|-------|-----------|
| **0** | Standard — aus, keine Verzögerung. |
| **5 / 15 / 30 / 60** | Voreinstellungen, oder gib einen beliebigen Wert von **0 bis 300 Sekunden** ein. |

Gilt für Playlist-, Album- und Batch-Downloads, CSV-[Bibliotheksimporte](library-import.md) und die automatischen Durchläufe der Playlist-Überwachung. Entfällt bei einem einzelnen manuellen Titel-Download (es gibt keinen „nächsten“ Song, auf den zu warten wäre) und nach dem *letzten* Titel jedes Batches, damit ein Durchlauf nicht mit einer sinnlosen Wartezeit ausklingt.

In Kombination mit einem niedrigeren Wert bei **Parallele Downloads** ist das das wichtigste Mittel, YouTubes Ratenbegrenzung beim unbeaufsichtigten Herunterladen einer großen Playlist oder importierten Bibliothek zu vermeiden.

## Pause zwischen Synchronisierungsabfragen

Dieselbe Idee, aber für die **[Vorhandenen Musikordner](external-library.md)** statt für Downloads. Die Synchronisierung sucht Songtexte, fehlende Cover und das Genre in Batches von **[Parallele Downloads](#parallel-downloads)** Titeln auf einmal und wartet danach so viele Sekunden bis zum nächsten Batch. Standard **0** (die Abfragen laufen weiter gleichzeitig, weiterhin durch Parallele Downloads begrenzt). Nutze bei einer großen Sammlung ein paar Sekunden, damit LRCLIB, die Coverquellen und iTunes nicht alle auf einmal belastet werden.

## Ruhezeiten

Unter **Einstellungen → Downloads und Dateien** legst du eine tägliche Zeit fest, in der automatische Arbeit wartet, zum Beispiel während du über dieselbe Verbindung Filme streamst. Standardmäßig ist das **aus**. **Von** und **Bis** gelten in der Ortszeit des Servers, und das Ende darf nach Mitternacht liegen. Wähle, was wartet:

- **Geplante Prüfungen der Beobachtungen anhalten**: Es startet keine neue geplante Prüfung, und eine laufende beginnt keinen neuen Titel. Die Beobachtungen bleiben fällig und machen nach den Ruhezeiten weiter.
- **Geplante Wartungsaufgaben anhalten**: Vom Zeitplan gestartete Aufgaben warten in der Schlange der [Wartung](maintenance.md). Eine bereits laufende Aufgabe geht weiter.

Was du selbst startest, wird nie angehalten: eingefügte Links, **Jetzt prüfen**, auf der Wartungsseite gestartete Aufgaben und die Download-Warteschlange. Der [Fokusmodus](maintenance.md#focus-mode), den du von Hand einschaltest, geht vor. Playlists, die über den [Spotify-Begleiter](spotify-companion.md) gelesen werden, werden geprüft, sobald er sie bringt, auch in den Ruhezeiten.

## Cover herunterladen

Steuert, ob Downtify überhaupt Albumcover einbettet. Standardmäßig an. Schalte es aus, um das Abrufen von Covern ganz zu überspringen — alle anderen Tags (Titel, Künstler, Album, Jahr, Songtext) werden weiterhin normal eingebettet, aber die Dateien werden kleiner und laden etwas schneller, da das Coverbild nie angefordert oder geschrieben wird.

Ausschalten überspringt auch das Schreiben der eigenständigen `cover.jpg`, die die Option *Nach Album sortieren* (siehe [Dateiorganisation](file-organization.md)) erzeugt, und der [Player](player.md) bzw. die Bibliothek zeigen für so heruntergeladene Titel kein Cover (stattdessen das Ersatz-Notensymbol).

Diese `cover.jpg` teilen sich alle Titel im Albumordner. Löscht du einen Titel auf der Bibliotheksseite, wird sie ebenfalls entfernt, aber erst, wenn er der **letzte** Titel in diesem Ordner ist — solange noch ein anderer Titel desselben Albums dort liegt, bleibt das Cover.

## Cover-Auflösung

Nur relevant, wenn **Cover herunterladen** (oben) an ist. **Covergröße** ist die Größe, die das eingebettete Cover jedes Downloads anstrebt, in Pixeln (Breite und Höhe). Wähle eine Voreinstellung (600, 1000, 1200, 1400, 2000) oder gib einen Wert von **300 bis 3000** ein. Standard ist 1200.

Ist das Cover der eigenen Quelle eines Titels kleiner — das größte von Spotify hat 640 px, das von Deezer 1000 px —, fragt Downtify Spotify, iTunes, YouTube Music und Deezer gleichzeitig nach dem Cover desselben Titels, jeweils in der Covergröße, und bettet das größte ein. Ein Cover zählt nur, wenn Künstler und Titel zum Titel passen, damit nie das Cover eines anderen Songs verwendet wird.

Cover werden nie vergrößert. iTunes und YouTube Music verkleinern ihr Originalbild auf die angefragte Größe und schicken das Original selbst, wenn es kleiner ist — die meisten Veröffentlichungen haben dort 1400 px oder mehr. Deezer bietet nur vier feste Größen (56, 250, 500 und 1000 px); die kleinste, die die Covergröße erreicht, wird verwendet. Erreicht keine Quelle die Covergröße, wird das größte gefundene Cover eingebettet, und das Log vermerkt es.

**Mindestgröße des Covers** (standardmäßig aus) hebt dieses Ziel an: Ein Cover muss den größeren der beiden Werte erreichen, und Knöpfe für die **Covergröße** unter dem Minimum sind ausgegraut.

Um Cover, die schon in deiner Bibliothek liegen, auf diese Größe zu bringen, starte **Bibliothek verbessern** mit der Kategorie für Cover; standardmäßig verbessert sie Cover unter 1200 px.

Eine Änderung dieses Werts in den Einstellungen wirkt sofort — sie erfordert kein erneutes Herunterladen von etwas, das schon auf der Festplatte liegt.

## Vorhandene Dateien überschreiben

Standardmäßig an, entsprechend Downtifys bisherigem Verhalten: Jeder Download durchläuft die Pipeline (Audio abrufen, Tags, Cover, Songtext) und überschreibt, was bereits unter dem berechneten Ausgabepfad liegt.

### Was „erneut“ wirklich bedeutet

Ist es an, ist ein erneuter Download ein **komplett frischer Lauf**, keine Reparatur der vorhandenen Datei. Downtify sieht nicht nach, was du schon hast: Es durchsucht deine [Audioquellen](#audio-provider) in der konfigurierten Reihenfolge — ist also slskd zuerst, wird slskd zuerst versucht, nicht nur als Rückfall —, holt das Audio von der Quelle, die antwortet, und schreibt die heutigen Tags, Cover und Songtexte darauf.

Das hat eine Folge, die man vor dem erneuten Herunterladen einer großen Bibliothek kennen sollte:

::: warning Ein anderes Format lässt die alte Datei zurück
Die neue Datei wird an dem Pfad geschrieben, den die [Vorlage für den Dateinamen](#output-filename-template) erzeugt, mit der Endung des **neuen** Audios. Downtify überschreibt die alte Datei nur, wenn beide dieselbe Endung haben.

Lädst du also `Künstler - Song.mp3` erneut herunter und slskd antwortet mit einer FLAC, bekommst du **beide**: `Künstler - Song.mp3` (die alte, unberührt) und `Künstler - Song.flac`. Ist [slskd-Dateien an Ort und Stelle lassen](slskd-navidrome.md#leave-files-in-place) an — der Standard —, wird die slskd-Datei nicht einmal in deinen Download-Ordner kopiert, die alte bleibt also genau dort, wo sie war, und die neue liegt unter `slskd/`.

Nichts geht verloren, aber du bekommst Dubletten. Um eine Datei wirklich zu ersetzen, siehe [Audio ersetzen](replace-audio.md), das Pfad, Format und Tags beibehält.
:::

### Das Cover kommt von Spotify oder YouTube Music, nicht aus der Datei

Jedes Artwork, das das heruntergeladene Audio mitbringt — auch ein hochauflösendes Cover, das in einer slskd-Datei eingebettet ist —, wird beim Taggen **verworfen und ersetzt**. Downtify bettet immer das Cover ein, das es für den Titel von Spotify oder YouTube Music abruft, in der von dir konfigurierten [Cover-Auflösung](#cover-art-resolution) (standardmäßig 600 px). Dasselbe gilt für Titel, Künstler, Album und die übrigen Tags: Die eigenen Tags der Quelle werden nicht beibehalten.

Wenn du größere Cover auf bereits vorhandenen Dateien willst, ist erneutes Herunterladen der lange Weg. [Bibliothek verbessern](library-upgrade.md) macht genau das — es vergleicht das eingebettete Cover jeder Datei mit Spotify, iTunes und YouTube Music, schreibt das größte, ergänzt fehlende Songtexte und Tags und fasst das Audio nie an.

Schalte es aus, um nie einen Song herunterzuladen, der schon auf der Festplatte liegt. Das ist vor allem wichtig beim Herunterladen einer Playlist, beim Importieren einer [CSV-Bibliothek](library-import.md) oder wenn die [Playlist-Überwachung](playlist-monitor.md) Playlists synchronisiert, die Titel untereinander oder mit Songs gemeinsam haben, die schon in deiner Bibliothek liegen — bei eingeschalteter Option wird jede dieser Dubletten erneut heruntergeladen.

Ist sie aus, sucht Downtify den Song **irgendwo im Download-Ordner**, nicht nur dort, wo der neue Download landen würde:

- im Bibliotheksstamm (Einzeltitel-Downloads),
- im Ordner einer beliebigen Playlist (Playlist-Downloads, CSV-Importe, Playlist-Überwachung),
- in einem Künstler-/Albumordner oder im flachen Layout von vor dem Ein- oder Ausschalten von *Nach Künstler/Album sortieren*.

Ein Song gilt als bereits heruntergeladen, wenn eine Audiodatei (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`) den Namen trägt, den die [Vorlage für den Dateinamen](#output-filename-template) dafür erzeugt, verglichen ohne Beachtung der Groß-/Kleinschreibung. Eine übrig gebliebene `.lrc`-Songtextdatei allein zählt nicht. Enthält die Vorlage Ordner (z. B. `{artists}/{title}`), müssen auch diese Ordner übereinstimmen, damit der Song eines anderen Künstlers mit gleichem Titel nicht für diesen gehalten wird. Da Dateien keine Spotify-/YouTube-Titel-ID tragen, erfolgt der Abgleich über den Namen: Eine umbenannte Datei oder eine mit einer anderen Dateinamenvorlage gespeicherte wird nicht erkannt.

Wenn ein Song übersprungen wird:

- Es wird nichts abgerufen: kein Audio, kein Cover, kein Songtext, kein erneutes Taggen. Bei Spotify-Titeln läuft die Prüfung sogar vor der YouTube-Music-Suche, bereits heruntergeladene Songs kosten also keine Suchanfragen.
- Die Warteschlange zeigt den Song als fertig an, und die [M3U-Dateien](m3u-export.md) der Playlists zeigen auf die vorhandene Datei, wo auch immer sie liegt (z. B. `../Künstler - Titel.mp3`), sodass die Playlist weiterhin vollständig abspielt.
- Wird derselbe Song gleichzeitig zweimal eingereiht (zweimal in einer Playlist oder in zwei parallel heruntergeladenen Playlists), wird nur eine Kopie heruntergeladen. Die andere wartet darauf und wird dann übersprungen.

## Lange Titel

**Einstellungen → Downloads und Dateien → Maximale Titellänge** begrenzt die Titellänge für Downloads *und* Streams gleichermaßen (Standard **10 Minuten**, `0` nimmt alles). Längere Songs werden abgelehnt, bevor etwas abgerufen wird, mit dem Warteschlangenfehler *„Titel über … werden nicht heruntergeladen“* — stundenlange Mixe und Uploads sind nie das, was ein Bibliothekstitel sein sollte. Dieselbe Grenze schützt das Streaming: Ein längerer Titel wird mit einem `400` abgelehnt (Aufrufer, die seine Länge kennen, übergeben `duration`, und die gecachte Datei wird in jedem Fall geprüft), sodass sich lange Uploads auch nicht im Stream-Cache ansammeln. Bereits heruntergeladene Dateien und Podcast-Episoden (die oft länger sind) sind nicht betroffen.

## Audioanbieter

Der Standard-Audioanbieter ist **YouTube Music**. Downtify nutzt [`ytmusicapi`](https://ytmusicapi.readthedocs.io/), um die beste Übereinstimmung durch Vergleich der Titellänge zu finden. Hat YouTube Music keinen akzeptablen Treffer oder nur einen mit stark abweichender Länge (wahrscheinlich eine andere Aufnahme), fällt Downtify automatisch auf die Suche im normalen YouTube zurück — siehe [So funktioniert es](../how-it-works.md#fallback-to-standard-youtube).

**Einstellungen → Audioquellen** kann auch nur das normale **YouTube** oder **slskd** (Soulseek) als geordnete Rückfallliste nutzen — siehe [slskd und Navidrome](slskd-navidrome.md#audio-sources-and-fallback-order).

### Eine bestimmte Audioquelle erzwingen

Wählt Downtify das falsche YouTube-Music-Video (z. B. ein Cover statt des Originals), kannst du es pro Titel überschreiben:

**Option A — eine YouTube-Music-URL direkt einfügen**

Füge `https://music.youtube.com/watch?v=…` (oder eine normale `youtube.com/watch?v=…`-URL) in die Suchleiste ein und starte den Download. Downtify holt das Audio genau von diesem Video.

::: info
Beim Download über eine YouTube-URL stammen die Metadaten (Titel, Künstler, Cover) von YouTube statt von Spotify. Für saubere Tags nutze Option B.
:::

**Option B — Audio für einen fehlgeschlagenen Titel erzwingen**

1. Klicke in der **Download-Warteschlange** unter einem fehlgeschlagenen Titel auf **Audioquelle erzwingen**.
2. Füge eine YouTube- oder YouTube-Music-URL in das erscheinende Feld ein.
3. Drücke **Enter** oder klicke auf **Anwenden**.

Downtify lädt den Titel mit genau diesem Video erneut herunter und behält dabei alle Spotify-Metadaten (Titel, Künstler, Album, Cover, Songtext).

## Eingebettete Metadaten

Downtify bettet die folgenden Tags in jede heruntergeladene Datei ein, unabhängig vom Format:

| Tag | Quelle |
|-----|--------|
| Titel | Spotify-Embed |
| Künstler | Spotify-Embed |
| Album | Spotify-Embed — bei einem Einzeltitel-Download das Album, das die öffentliche Spotify-Seite des Titels nennt (das Embed des Titels selbst hat keines) |
| Jahr | Spotify-Embed (Abruf auf Titelebene) |
| Cover | Spotify-Embed (Cover auf Titelebene) bei von Spotify aufgelösten Titeln; sonst YouTube-Music-Thumbnail oder Deezer-Cover. Optional — siehe [Cover herunterladen](#download-cover-art) und [Cover-Auflösung](#cover-art-resolution) |
| Songtext | lrclib (falls aktiviert) |
| ISRC | Deezer, nur wenn er sicher ist. Optional — **ISRC-Codes schreiben** (siehe unten) |

Der **ISRC** ist der Code, den ein Label einer Aufnahme gibt, etwa `USCM51600061`. Ist **Einstellungen → Tags und Songtexte → ISRC-Codes schreiben** an (Standard), wird jeder neue Download bei Deezer nachgeschlagen: Ein Deezer-Download übernimmt den Code seines eigenen Titels; jeder andere wird nach Künstler, Titel und Länge gesucht, und der Code wird nur geschrieben, wenn alle Treffer übereinstimmen. Ein Song, den Deezer nicht eindeutig findet, bekommt keinen Code statt eines falschen. Die Künstlerbeobachtung und die Duplikatprüfung vergleichen Songs zuerst über diesen Code, sodass dieselbe Aufnahme auch erkannt wird, wenn zwei Kataloge sie unterschiedlich benennen. Dateien, die schon in deiner Bibliothek sind, werden nicht verändert, und Navidrome erkennt Songs nicht am ISRC, das Schreiben ändert dort also nichts.

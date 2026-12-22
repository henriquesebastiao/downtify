---
icon: lucide/share-2
---

# slskd und Navidrome

Zwei optionale Integrationen für selbst gehostete Bibliotheken:

- **[slskd](https://github.com/slskd/slskd)** — lade Titel aus dem Soulseek-Netzwerk über deinen eigenen slskd-Server herunter, als zusätzliche Audioquelle neben YouTube Music und YouTube.
- **[Navidrome](https://www.navidrome.org/)** — spiegle die Playlists, die du herunterlädst, nach Navidrome, damit sie in jedem Subsonic-Client erscheinen.

Beide sind standardmäßig aus und werden in den **Einstellungen** konfiguriert.

## Audioquellen und Rückfallreihenfolge

**Einstellungen → Audioquellen** ist eine geordnete Liste. Tippe auf eine Quelle, um sie hinzuzufügen oder zu entfernen; sind mehrere ausgewählt, ordne sie mit den Pfeilen um. Jeder Titel probiert die Quellen in dieser Reihenfolge und hört bei der ersten auf, die Audio liefert:

| Quelle | Was sie tut |
|--------|-------------|
| **YouTube Music** | Der Standard. Durchsucht YouTube Music und fällt auf normales YouTube zurück, wenn es keinen akzeptablen Treffer gibt — siehe [So funktioniert es](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Durchsucht nur normales YouTube. |
| **SoundCloud** | Standardmäßig aus. Durchsucht SoundCloud und lädt bei einem eingefügten SoundCloud-Link genau diesen Titel — [SoundCloud](soundcloud.md). |
| **slskd** | Durchsucht Soulseek über slskd und lädt die am besten passende Datei herunter. |

Wird slskd aktiviert, steht es an erster Stelle der Liste. Ist slskd am Ende die einzige Quelle, werden YouTube Music und YouTube trotzdem danach probiert, sodass ein Titel, den slskd nicht findet, trotzdem heruntergeladen wird. Die Download-Warteschlange zeigt, welche Quelle jeden Titel geliefert hat.

## slskd

### Einrichtung

1. Starte slskd und erstelle einen API-Schlüssel für Downtify (siehe die Dokumentation von slskd).
2. Binde den Download-Ordner von slskd in den Downtify-Container ein — denselben Host-Ordner, in den slskd schreibt. Siehe [Docker Compose → Mit slskd](../getting-started/docker-compose.md#with-slskd-soulseek).
3. Aktiviere unter **Einstellungen → slskd (Soulseek)** slskd und fülle aus:
    - **slskd-URL** — z. B. `http://slskd:5030`, wenn beide Container ein Docker-Netzwerk teilen.
    - **API-Schlüssel**.
    - **Download-Ordner** — der Pfad *im Downtify-Container*, in den dieser Ordner eingebunden ist (Standard `/slskd`), nicht der Host-Pfad.

Das Speichern wird mit einer Fehlermeldung abgelehnt, wenn slskd ohne URL oder API-Schlüssel aktiviert ist.

### Die Verbindung testen

Drücke unter den Feldern auf **Verbindung testen**, um sie vor dem Speichern zu prüfen — es nutzt, was im Formular steht, gespeichert oder nicht, und ändert nichts. Es meldet:

| Ergebnis | Was es bedeutet |
|--------|---------------|
| **Mit slskd 0.21.4 verbunden.** | Die Adresse stimmt und der API-Schlüssel wurde akzeptiert |
| **slskd ist bei Soulseek angemeldet.** / **nicht angemeldet** | Ob slskd selbst im Soulseek-Netzwerk angemeldet ist. Wenn nicht, finden Suchen nichts, bis es so ist — eine Warnung, da die Einstellungen selbst stimmen |
| **Downtify kann `/slskd` lesen.** / **kann nicht lesen** | Ob der obige Download-Ordner in *diesem* Container existiert und lesbar ist. Die übliche Ursache einer Warnung ist ein nicht eingebundener Ordner — siehe [Einrichtung](#setup) |
| **slskd hat den API-Schlüssel abgelehnt.** | Der Server hat geantwortet, aber nicht auf diesen Schlüssel |
| **… nicht erreichbar / hat nicht rechtzeitig geantwortet.** | Falsche Adresse oder falscher Port, der Server ist aus oder vom Downtify-Container nicht erreichbar |
| **Sieht nicht nach slskd aus.** | Etwas hat geantwortet, aber nicht slskd — oft ein falscher Port oder ein in der Adresse fehlender Basispfad |
| **Dem HTTPS-Zertifikat wird nicht vertraut.** | Nutze `http://` im eigenen Netzwerk oder ein Zertifikat einer vertrauenswürdigen Stelle; Downtify überspringt keine Zertifikatsprüfungen |

Das Bearbeiten eines Felds löscht das letzte Ergebnis, da es nicht mehr beschreibt, was im Formular steht. Die Schaltfläche bleibt deaktiviert, bis Adresse und Schlüssel ausgefüllt sind.

### Wie ein Titel zugeordnet wird

Downtify durchsucht slskd mit Titel und Künstler des Titels und ordnet die Ergebnisse danach, wie gut Dateiname und Länge zum Titel passen. Welche der passenden Dateien es wählen darf und in welcher Reihenfolge, legt die [Qualitätsleiter](#the-quality-ladder) fest. Es probiert in jedem Schritt bis zu **Kandidatenversuche** Dateien (standardmäßig 5) nacheinander. Wenn eine Übertragung endet, prüft Downtify Tags und Länge der Datei gegen den Titel, bevor es sie behält. Eine Datei, deren Name oder Ordner eine andere Version des Titels nennt – einen Mix, Edit, Dub, VIP, Mashup, eine Demo-, Session- oder Akustikversion wie `(Josh Harris Mix)` oder `(Radio Edit)` –, wird übersprungen, außer der Titel, das Album oder der Künstler des Titels selbst enthält dieses Wort; `(Original Mix)`, `(Album Version)`, Remaster und Editionsordner wie `Hot Fuss (Deluxe Version)` bleiben erhalten.

Findet sich nichts Akzeptables, endet die Übertragung nicht innerhalb des Zeitlimits ihres Schritts, oder sie hängt länger als das **Zeitlimit in Warteschlange** ohne Fortschritt in der Warteschlange des entfernten Peers, geht Downtify zur nächsten Audioquelle über.

Teilen mehrere Personen gleich gute Dateien eines Titels, wird zuerst die mit dem schnellsten Upload gefragt.

### Ganze Alben auf einmal

Ist slskd Ihre erste Audioquelle und hat ein [beobachteter Künstler](playlist-monitor.md) eine Veröffentlichung mit drei oder mehr fehlenden Titeln, sucht Downtify auf Soulseek einmal nach dem ganzen Album. Es wählt den Ordner, der am meisten davon enthält (mindestens die Hälfte der fehlenden Titel, in den Stufen der normalen Suche), und holt die Titel von dort. Das braucht viel weniger Suchen, und das Album kommt von einer Person statt von einem Dutzend.

Jede Datei wird weiterhin wie sonst geprüft. Ein Titel, den der Ordner nicht hat oder der nicht ankommt, kommt aus einer anderen gefundenen Datei oder wird einzeln gesucht.

### Die Qualitätsleiter

**Einstellungen → Downloads und Dateien → slskd-Qualität** legt fest, welche Soulseek-Dateien slskd wählen darf. Dateien werden danach in Stufen sortiert, wie sie klingen. Jede Zahl bedeutet „klingt wie MP3 mit dieser Bitrate“; andere Formate werden mit einer eingebauten Tabelle umgerechnet, sodass du alles in MP3-Werten einstellst. Die Gruppe wird immer angezeigt und gilt, sobald slskd eingeschaltet ist.

| Stufe | Klingt wie MP3 | Beispiele |
|-------|----------------|-----------|
| **Verlustfrei** | — | FLAC, WAV, AIFF, APE, WavPack und ALAC (eine `.m4a` über 500 kbps) |
| **Hoch** | ab 300 kbps | MP3 320, AAC 320 |
| **Mittel** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (im Mittel etwa 245) |
| **Niedrig** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Schwach** | 96–179 kbps | MP3 96–160 |
| **Schrott** | unter 96 kbps | Alles darunter |
| **Unbekannt** | keine Bitrate gemeldet | Dateien, deren Anbieter keine Bitrate teilt |

Eine Datei mit variabler Bitrate (VBR) erfüllt die Mindestbitrate einer Stufe schon bei 85 % davon; deshalb zählt MP3 V0 als Mittel. MP3, M4A/AAC und OGG Vorbis zählen 1:1; Opus zählt das 1,6-Fache (Opus 160 klingt wie MP3 256). Mit **Pro Format bearbeiten** siehst und änderst du die Mindestbitrate jeder Stufe in den kbps des jeweiligen Formats; eine leere Zelle folgt der Stufenliste.

Die Liste läuft von der besten zur schlechtesten Stufe:

- Hake eine Stufe an, um sie zu akzeptieren. Eine nicht angehakte Stufe wird nie verwendet. **Verlustfrei**, **Schrott** und **Unbekannt** sind standardmäßig aus.
- Zwei Linien teilen die Liste, und du kannst jede mit den Pfeilen verschieben. Über **Gründlicher suchen, bevor es unter diese Linie geht** liegt die **Normale Suche**: Die höchste angehakte Stufe ist das Ziel, die niedrigste über der Linie das Minimum.
- Zwischen den beiden Linien liegt der **Letzte Ausweg**. Er kommt erst dran, wenn die normale Suche nichts gefunden hat und, bei eingeschaltetem **Gründlicher suchen**, nach gründlicherer Suche: Es wird mit mehr Suchformulierungen erneut gesucht, und jede dieser Suchen läuft länger und nimmt mehr Antworten an.
- Bei **YouTube (nächste Quelle)** geht der Song an die nächste Quelle der [Quellenreihenfolge](#audio-sources-and-fallback-order). Die Stufen unter dieser Linie sind die **Reserve**: Sie laufen nur, wenn auch die späteren Quellen den Song nicht finden. Ein YouTube-Download, der nach einem Treffer scheitert, kommt nicht zu slskd zurück.
- Ist slskd die einzige Quelle, folgen die Reserve-Stufen einfach auf den letzten Ausweg.

Die Liste **Formate** enthält MP3, M4A, OGG, Opus und die verlustfreien Formate. Hake die gewünschten an und lege ihre Reihenfolge mit den Pfeilen fest (mindestens eines bleibt angehakt): Innerhalb jeder Stufe werden die Formate in dieser Reihenfolge versucht. Standardmäßig kommt die Stufe zuerst, also werden alle Formate der besten Stufe vor der nächsten Stufe versucht. **Ausgangspunkt** füllt die ganze Leiter: **Verlustbehaftet (empfohlen)** oder **Verlustfrei zuerst** (Verlustfrei angehakt, FLAC zuerst); sobald du etwas änderst, steht dort **Eigene**. **Höchste Bitrate zuerst versuchen** nimmt innerhalb von Stufe und Format die höhere Bitrate statt des ähnlichsten Dateinamens.

Die Standardleiter lautet: Hoch und Mittel, dann die Linie **Gründlicher suchen**, dann Niedrig, dann die **YouTube**-Linie, dann Schwach, mit den Formaten MP3, M4A, OGG und Opus in dieser Reihenfolge. Ein Song wird in Hoch und Mittel gesucht. Klappt das nicht, sucht slskd gründlicher und akzeptiert Niedrig. Danach geht der Song an YouTube, und Schwach kommt nur zum Zug, wenn auch YouTube ihn nicht findet.

Jeder Schritt hat sein eigenes Zeitlimit, damit eine langsame normale Suche nicht die Zeit der späteren Schritte aufbraucht:

| Schritt | Zeitlimit |
|---------|-----------|
| **Normale Suche** | Standardmäßig 10 Minuten, ab dem Moment, in dem der Song einen Download-Platz bekommt |
| **Gründlicher suchen + letzter Ausweg** | Standardmäßig 5 Minuten |
| **Reserve-Stufen** | Standardmäßig 3 Minuten; nutzt die schon gefundenen Ergebnisse, ohne neue Suche |

**Zeitlimit in Warteschlange** und **Kandidatenversuche** stehen in derselben Gruppe. Ein Anbieter, der den Song in einem früheren Schritt schon in seiner Warteschlange gehalten hat, wird in späteren Schritten übersprungen.

::: info Wo YouTube bei den Stufen liegt
Die Stufenliste markiert **YouTubes Bestes ≈ hier**, zwischen Mittel und Niedrig.

- **Was YouTube lädt:** Opus mit etwa 130–160 kbps, klingt ungefähr zwischen Mittel und Niedrig.
- **Nach der Umwandlung in „MP3 320“:** klingt weiterhin nach Mittel oder Niedrig, oder etwas schlechter, und braucht mehr Platz.
- **Also:** Eine Soulseek-Datei ab Niedrig abwärts klingt nicht besser als die von YouTube. Der Grund, sie trotzdem zu nehmen: Sie ist viel wahrscheinlicher der richtige Song. Setze die YouTube-Linie dorthin, wo sich dieser Tausch für dich nicht mehr lohnt.
:::

::: warning „Zu meidende Formate“ gilt zusätzlich
[Zu meidende Formate](download-settings.md#formats-to-avoid) unter **Einstellungen → Downloads und Dateien** gilt für jeden Download, auch den von slskd, zusätzlich zur Formatliste. Ein Format, das in der Leiter angehakt, aber dort gelistet ist, wird nie gewählt, und seine Zeile zeigt **In „Zu meidende Formate“ gelistet – slskd überspringt es**. Sind alle angehakten Formate gemieden, kann slskd nie eine Datei wählen. Schau zuerst dort nach, wenn ein Song, der auf Soulseek sein sollte, nicht gefunden wird. Sonos-Lautsprecher können Opus-Dateien gar nicht abspielen; nutzt du welche, meide Opus dort. Eine `.ogg`-Datei, die sich als Opus entpuppt, wird bei gemiedenem Opus ebenfalls verworfen.
:::

Hat slskd den Song gefunden, aber nur in Stufen, die du nicht angehakt hast, nennt das Feld [Warum slskd nicht genutzt wurde](download-queue.md#why-slskd-wasnt-used) die beste gesehene Stufe (zum Beispiel `found only Poor`), damit du weißt, welchen Haken du ändern musst.

**Beim Update.** Deine alten Einstellungen (Formatpriorität, Mindestbitraten, strikte Formatpriorität, **Nur gelistete Formate erlauben** und die Regel für Dateien ohne Bitrate) werden beim Update umgewandelt, sodass slskd dieselben Dateien akzeptiert wie vorher. Eine gesetzte Höchstbitrate entscheidet, ob **Verlustfrei** aus bleibt. Geändert hat sich die Reihenfolge des Versuchens: Die beste Qualitätsstufe kommt zuerst. Hattest du **Strikte Formatpriorität** an, werden weiterhin alle Stufen des ersten Formats vor dem nächsten Format versucht (die Liste zeigt einen Hinweis), bis du einen **Ausgangspunkt** wählst. Eine Neuinstallation startet mit der Standardleiter.

### Wenn slskd nicht im Soulseek-Netzwerk ist

Die Weboberfläche von slskd kann erreichbar sein, während slskd selbst vom Soulseek-Netzwerk getrennt ist: Der Soulseek-Server ist ausgefallen, oder slskd wurde getrennt und kann sich nicht wieder anmelden. slskd lehnt dann jede Suche ab, und jeder Titel würde stattdessen von der nächsten Quelle (YouTube Music, YouTube…) geholt — bei einer langen Warteschlange oder einer Reihe neuer [Künstler-Beobachtungen](playlist-monitor.md) Tausende von Titeln.

Vor der Suche fragt Downtify slskd, ob es bei Soulseek angemeldet ist. Ist es das nicht, geht der Titel direkt zur nächsten Quelle, und das Feld [Warum slskd nicht genutzt wurde](download-queue.md#why-slskd-wasnt-used) zählt ihn als **slskd war nicht mit dem Soulseek-Netzwerk verbunden**.

**Downloads pausieren, wenn slskd ausfällt** (Einstellungen → Audioquellen → slskd, standardmäßig `25`) beendet eine solche Reihe. Nach so vielen Titeln in Folge, nach denen slskd nicht suchen konnte (nicht im Netzwerk, nicht erreichbar oder Suchen ablehnend), [pausiert Downtify die Download-Warteschlange](download-queue.md#pausing-and-resuming) und informiert die [Benachrichtigungskanäle](notifications.md). Titel, die slskd gesucht, aber nicht gefunden hat, zählen nicht, und jeder Titel, nach dem slskd sucht, setzt die Zählung zurück.

Solange die Warteschlange so pausiert ist, fragt Downtify slskd jede Minute und setzt die Warteschlange fort, sobald slskd wieder angemeldet ist, mit einer zweiten Nachricht. Drückst du selbst **Downloads fortsetzen** (oder **Downloads pausieren**), übernimmst du: Downtify wartet nicht mehr auf slskd. Nach einem Neustart bleibt die Warteschlange pausiert, bis du sie fortsetzt. `0` schaltet das aus.

### Suchen begrenzen

Der Soulseek-Server kann ein Konto, das zu viel sucht, für etwa 30 Minuten aussperren. Ein Titel kann acht oder mehr Suchen brauchen, sodass viele neue [beobachtete Künstler](playlist-monitor.md) auf einmal weit über das hinausgehen können, was der Server hinnimmt.

**Suchen pro 220 Sekunden** (Einstellungen → Audioquellen → slskd, Standard `34`) legt fest, wie viele Suchen Downtify in dieser Zeit startet, für alle Downloads, Beobachtungen und Wartungsaufgaben zusammen. Ein Titel über dem Limit zeigt **waiting to search**, bis er an der Reihe ist; er geht nicht an die nächste Quelle, und die Wartezeit zählt nicht zu seinem Zeitlimit. Große Mengen dauern so länger. `0` schaltet das Limit aus. Suchen in slskd selbst oder durch ein anderes Programm, das es nutzt, werden nicht mitgezählt: Verringern Sie die Zahl, wenn es solche gibt.

### Dateien an Ort und Stelle lassen

Ist **slskd-Dateien an Ort und Stelle lassen** an (Standard), bleibt die heruntergeladene Datei im slskd-Ordner: Downtify schreibt Metadaten, Cover und Songtext direkt dort hinein und registriert sie in der Bibliothek unter einem `slskd/…`-Pfad. Bibliothek, Player und M3U-Dateien nutzen diesen Pfad, und er wird über `/media/slskd/…` ausgeliefert.

Schalte es aus, um die Datei stattdessen neben deine anderen Downloads zu kopieren, gemäß deiner Dateinamenvorlage und den Einstellungen zur [Dateiorganisation](file-organization.md).
Die Übertragung selbst bleibt im slskd-Ordner; [Speicher und Nutzung](storage-usage.md#the-library-not-its-working-copies) zählt diese Kopien getrennt von der Bibliothek als *Arbeitskopien von slskd*, damit du siehst, wie viel Platz sie belegen.

::: info
slskd-Dateien behalten ihr Originalformat — sie werden nicht in das in den Einstellungen gewählte Format transkodiert.
:::

## Navidrome

### Einrichtung

1. Stelle sicher, dass der Musikordner von Navidrome den Download-Ordner von Downtify einschließt (und den slskd-Ordner, wenn du slskd-Dateien an Ort und Stelle lässt). Navidrome kann Titel einer Playlist erst hinzufügen, wenn es sie gescannt hat.
2. Aktiviere unter **Einstellungen → Navidrome** Navidrome und gib URL, Benutzername und Passwort ein.
3. Optional: Füge einen **Admin**-Benutzernamen und ein Passwort hinzu. Downtify bittet Navidrome dann, die Bibliothek zu scannen, bevor neue Titel zugeordnet werden, statt auf den eigenen geplanten Scan von Navidrome zu warten.

### Die Verbindung testen

Drücke unter den Feldern auf **Verbindung testen**, um sie vor dem Speichern zu prüfen — es nutzt, was im Formular steht, gespeichert oder nicht, und ändert nichts. Es meldet:

| Ergebnis | Was es bedeutet |
|--------|---------------|
| **Mit navidrome 0.53.3 verbunden.** | Die Adresse stimmt und Benutzername und Passwort wurden akzeptiert |
| **Dieses Konto kann Bibliotheksscans starten.** | Das für Scans genutzte Konto ist ein Admin. Das ist der eingegebene Admin-Benutzername oder der normale, wenn du ihn leer gelassen hast |
| **Dieses Konto kann keine Bibliotheksscans starten.** | Navidrome lässt nur Admins einen Scan starten und sagt das nicht, wenn Downtify es versucht — neue Songs erscheinen einfach verspätet. Gib einen Admin-Benutzernamen und ein Passwort ein |
| **Das Admin-Konto ist kein Admin.** | Die eingegebene Admin-Anmeldung funktioniert, gehört aber zu einem normalen Benutzer |
| **Navidrome hat den Admin-Benutzernamen oder das Passwort abgelehnt.** | Die Anmeldung des Scan-Kontos ist falsch; die Hauptanmeldung wird separat gemeldet |
| **Navidrome verbirgt, wo seine Dateien liegen.** | Navidrome antwortet mit einem erfundenen Pfad (Albuminterpret / Album / Nummer - Titel), solange *Report Real Path* für den Player von Downtify aus ist. Songs lassen sich dann nur über den Titel zuordnen, und manche fehlen unbemerkt in Playlists. Öffne in Navidrome **Players**, bearbeite den Player mit dem Client-Namen von Downtify (standardmäßig `Downtify`) und schalte **Report Real Path** ein. Die Prüfung sieht sich die ersten Songs der Bibliothek an; bei einer leeren Bibliothek entfällt sie |
| **Navidrome hat den Benutzernamen oder das Passwort abgelehnt.** | Der Server hat geantwortet, aber nicht auf diese Anmeldung |
| **… nicht erreichbar / hat nicht rechtzeitig geantwortet.** | Falsche Adresse oder falscher Port, der Server ist aus oder vom Downtify-Container nicht erreichbar |
| **Sieht nicht nach Navidrome aus.** | Etwas hat geantwortet, aber nicht die Subsonic-API — oft ein falscher Port oder eine in der Adresse fehlende Basis-URL |
| **Dem HTTPS-Zertifikat wird nicht vertraut.** | Nutze `http://` im eigenen Netzwerk oder ein Zertifikat einer vertrauenswürdigen Stelle; Downtify überspringt keine Zertifikatsprüfungen |

Die Scan-Rechte werden nur abgefragt — der Test startet nie einen Scan. Das Bearbeiten eines Felds löscht das letzte Ergebnis, und die Schaltfläche bleibt deaktiviert, bis Adresse, Benutzername und Passwort ausgefüllt sind.

::: info Nichts wird an die Seite zurückgesendet
Die Antwort trägt nur, was gefunden wurde — eine Version, einen Pfad, einen Status — nie dein Passwort oder die Anfrage, die Downtify gestellt hat.
:::

### Playlist-Synchronisierung

Das Spiegeln wird von Admins konfiguriert (Einstellungen → Navidrome); normale Konten können keine Spiegel erstellen, ihre Downloads werden aber wie die aller anderen gespiegelt, sobald die Integration an ist.

Ist **Playlists in Navidrome erstellen** an, erstellt (oder aktualisiert) Downtify eine Navidrome-Playlist mit demselben Namen, nachdem:

- ein Spotify-Playlist-Download fertig ist,
- ein Durchlauf der [Playlist-Überwachung](playlist-monitor.md) Titel hinzufügt,
- Titel aus der Bibliothek gelöscht oder [Bibliothekspfade korrigiert](library-catalog.md#fix-library-paths) werden.

Titel werden Navidrome-Songs zuerst über den Pfad, dann über die Tags zugeordnet. **Navidrome-Playlists öffentlich machen** steuert die Sichtbarkeit der Playlist in Navidrome.

::: warning Dateien, deren Tags nicht zur Playlist passen, werden gelöscht
Wird eine Playlist aktualisiert (nach Löschungen, **Bibliothekspfade korrigieren** oder **Fehlende herunterladen** bei einer bereits vollständigen Playlist), wird eine für einen Spotify-Titel registrierte Bibliotheksdatei **von der Festplatte gelöscht**, wenn ihr eingebetteter Titel/Künstler erkennbar nicht zu diesem Titel passt — Downtify behandelt sie als falschen Download. Denk daran, wenn du Tags von Hand bearbeitest.
:::

### Wenn ein Song in einer Navidrome-Playlist fehlt

Admins öffnen **Songdetails** über das Menü eines Songs in der Bibliothek. Dort steht, was Downtify über die Datei gespeichert hat: wo sie auf dem Server liegt, ihre Tags, der Spotify-Titel, welche Quelle sie heruntergeladen hat, in wie vielen Überwachungen sie ist und die gespeicherte Navidrome-Song-ID. **Jetzt in Navidrome prüfen** macht dieselben Suchen wie die Playlist-Synchronisierung und listet die Songs, die Navidrome angeboten hat, mit den Prüfungen, die jeder bestanden hat (Pfad, Titel, Künstler, Länge), und wie zugeordnet wurde oder warum nicht. Hat Navidrome nichts gefunden, hat es den Ordner vielleicht noch nicht gescannt; fällt jeder Song bei der Pfadprüfung durch, siehe *Navidrome verbirgt, wo seine Dateien liegen* oben.

### Playlist-Cover

Nichts einzurichten: Ist [Playlist-Cover speichern](playlist-cover-art.md) an, nimmt Navidrome das `.jpg`, das Downtify neben die M3U der Playlist schreibt, als **Sidecar-Bild** auf — seine eigene Art, Playlist-Artwork aufzulösen —, solange sein Musikordner diese Datei abdeckt. Downtify macht dafür keinen API-Aufruf.

## Playlist-Downloads

Die **Bibliothek**-Seite listet die über Downtify heruntergeladenen Spotify-Playlists unter **Playlist-Downloads** auf. Klappe sie auf, um für jede Playlist zu sehen, wie viele Titel in deiner Bibliothek sind im Vergleich zur aktuellen Spotify-Titelliste. Von dort kannst du:

- **Fehlende herunterladen** — nur die Titel einreihen, die noch nicht in deiner Bibliothek sind.
- Die bereits heruntergeladenen Titel **abspielen**.
- Eine Playlist aufklappen, um einzelne fehlende Titel zu sehen und herunterzuladen.
- Die Playlist **löschen** — siehe unten.

### Eine Playlist löschen

Das Löschen einer Playlist (aus diesem Panel oder mit **Playlist löschen** neben dem Playlist-Filter der Bibliothek) entfernt jeden für sie registrierten Titel von der Festplatte — **auch Titel, die andere Playlists ebenfalls enthalten** —, dazu ihre M3U-Datei und das daneben gespeicherte [Cover](playlist-cover-art.md), und hört auf, sie zu verfolgen. Andere Playlists, die diese Titel teilten, bekommen ihre M3U und ihre Navidrome-Playlist im Hintergrund neu geschrieben.

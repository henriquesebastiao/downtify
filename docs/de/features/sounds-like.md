---
icon: lucide/audio-waveform
---

# Klingt ähnlich

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) ist ein kostenloser Server, den du selbst betreibst. Er hört jeden Titel deines Navidrome-, Jellyfin- oder anderen Medienservers an und ermittelt, welche ähnlich klingen, ganz gleich, was in ihren Genre-Tags steht. Verbinde ihn mit Downtify, und jedes Titelmenü bekommt **Klingt ähnlich**: einen Mix der Titel aus deiner Bibliothek, die ihm am nächsten kommen, zum Abspielen oder Speichern als Playlist.

Ausgewählt wird nur aus Musik, die du schon hast. Titel, die dir noch fehlen, findest du unter [Ähnliche Titel](similar.md).

## AudioMuse-AI verbinden

AudioMuse-AI muss bereits laufen und die erste Analyse deiner Bibliothek abgeschlossen haben.

1. Öffne als Admin in Downtify **Einstellungen → Apps → AudioMuse-AI** und schalte **AudioMuse-AI verwenden** ein.
2. Trage unter **AudioMuse-AI-URL** die Adresse ein, unter der Downtifys Server ihn erreicht, etwa `http://audiomuse:8000`.
3. Trage unter **API-Token** das Token aus der Einrichtung von AudioMuse-AI ein. Lass das Feld leer, wenn die Anmeldung dort ausgeschaltet ist.
4. Drücke **Verbindung testen** und speichere dann.

## Einen Mix erstellen

Öffne das Menü eines Titels und wähle **Klingt ähnlich**. Der Mix beginnt mit diesem Titel, danach folgen die anderen, die ähnlichsten zuerst. Wähle **25**, **50** oder **100** Titel, spiele ihn ab oder drücke **Als Playlist speichern**. Ein gespeicherter Mix ist eine gewöhnliche Playlist: Bearbeite sie, wie du möchtest, von selbst ändert sie sich nicht.

## Gut zu wissen

- Alle angemeldeten Personen können Mixe erstellen, jeweils aus den Titeln, die ihr Konto sehen kann.
- AudioMuse-AI kennt einen neuen Titel erst nach seiner nächsten Analyse. Bis dahin meldet Downtify, dass der Titel noch nicht analysiert wurde.
- Downtify findet die Titel, die AudioMuse-AI nennt, über Künstler und Titel. Was nicht in Downtifys Bibliothek ist, wird ausgelassen, daher kann ein Mix kürzer sein als gewünscht.
- Downtify sendet Titel und Künstler eines Songs nur an dein eigenes AudioMuse-AI und nirgendwo sonst hin. Dort wird nichts gestartet oder geändert.

## API

Siehe [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) in der API-Referenz.

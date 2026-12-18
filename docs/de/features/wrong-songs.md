---
icon: lucide/search-check
---

# Falsche Songs

Manchmal ist ein YouTube-Download das falsche Audio: eine **saubere Fassung** mit überpiepten Flüchen, ein Musikvideo mit langem Intro, ein Remix, eine Live-Aufnahme oder ein Cover. **Falsche Songs** findet solche Songs unter den von YouTube geladenen und listet sie zum Anhören auf. Nichts wird ersetzt, bevor du es sagst.

Nur Admins können es nutzen (siehe [Benutzer & Anmeldung](users.md#admins-and-users)).

## Prüfen

Öffne **Wartung → Falsche Songs** und drücke **YouTube-Downloads prüfen**. Beim ersten Mal sagt eine kurze Nachricht, was die Prüfung tut, bevor etwas startet. Die Prüfung wartet in der [Wartung](maintenance.md)-Warteschlange, bis sie dran ist. Neue YouTube-Downloads werden geprüft, sobald sie fertig sind.

Ein Song kommt auf die Liste, wenn:

- **Saubere Fassung**: Der Song ist explizit, der YouTube-Music-Upload aber nicht.
- **Videotitel nennt eine andere Fassung**: Der YouTube-Titel sagt _live_, _remix_, _cover_, _karaoke_, _sped up_ und so weiter, der eigene Titel des Songs aber nicht.
- **Andere Länge**: Die Datei ist mehr als 10 Sekunden und mehr als 5 % länger oder kürzer als der Song.
- **Klingt nach einer anderen Aufnahme**: [Genauer hinhören](#listen-deeper) hat eine andere Aufnahme gefunden.
- **Vielleicht sauber** (grau angezeigt): Ein einfacher YouTube-Upload kann nicht sagen, ob er explizit ist, darum wird ein expliziter Song von einfachem YouTube nur als _vielleicht_ markiert.

Bei Songs, die geladen wurden, bevor es diese Prüfung gab, kommen die Explizit-Angabe und die Länge des Songs von Deezer.

## Entscheiden

Jeder Song zeigt sein Cover, einen Player und seine Gründe. Drücke **Ist richtig**, um ihn zu behalten: Er wird nicht wieder aufgelistet, außer die Datei ändert sich. Drücke **Ist falsch**, um ihn nach **Zu ersetzen** zu verschieben. **Rückgängig** legt einen Song zurück nach **Zu prüfen**. Ein als falsch markierter Song verhindert außerdem, dass Downtify denselben YouTube-Upload erneut für ihn wählt.

## Genauer hinhören

**Genauer hinhören** erstellt für jeden Song auf der Liste einen Fingerabdruck und fragt AcoustID, welche Aufnahme es ist. Es braucht einen AcoustID-Anwendungsschlüssel ([Songs am Klang erkennen](acoustid.md)). Eine andere Aufnahme fügt **Klingt nach einer anderen Aufnahme** hinzu. Dieselbe Aufnahme ist nur ein Hinweis: Eine saubere Fassung hat denselben Fingerabdruck wie der Song, darum bleibt sie auf der Liste.

## Ersetzen

Drücke unter **Zu ersetzen** auf **Jetzt ersetzen**, oder lass die Songs für später dort. Jeder Song wird zuerst auf Soulseek versucht, so wie [YouTube-Downloads verbessern](youtube-upgrade.md) es tut, wenn [slskd](slskd-navidrome.md) und der [Musik-Papierkorb](music-trash.md) an sind. Ohne gute Soulseek-Kopie sucht Downtify einen anderen YouTube-Upload, nie den, den du als falsch markiert hast, und tauscht das Audio so wie [Audio ersetzen](replace-audio.md). Die neue Kopie wird erneut geprüft: Wirkt sie immer noch falsch, kommt sie zurück nach **Zu prüfen**.

Ein Song, der nicht ersetzt werden konnte, bleibt mit dem Grund unter **Zu ersetzen**, und **Erneut versuchen** versucht nur diesen einen. Solange YouTube-Downloads pausiert sind, weil die Cookies abgemeldet sind ([YouTube-Cookies](youtube-cookies.md)), wartet der YouTube-Schritt.

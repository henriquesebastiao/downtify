---
icon: lucide/activity
---

# Wartung

Manche Aufgaben gehen jeden Titel deiner Bibliothek durch: die Suche nach fehlenden Songtexten, nach defekten Dateien, die Messung der Lautheit. Bei einer großen Bibliothek brauchen sie viel Arbeitsspeicher, und auf einem kleinen Server können mehrere gleichzeitig den ganzen Speicher füllen. Die Seite **Wartung** zeigt diese Aufgaben an einem Ort und lässt sie **nacheinander** laufen, damit Downtify in dem Speicher bleibt, den du ihm gibst.

Nur Admins sehen die Seite (siehe [Benutzer & Anmeldung](users.md#admins-and-users)). Sie steht in der Seitenleiste direkt nach **Warteschlange**. Der Eintrag zeigt eine Zahl, solange Aufgaben laufen oder warten.

## Was die Seite zeigt

- **Speicher**: wie viel Arbeitsspeicher Downtify gerade nutzt, das **Budget**, unter dem es bleiben will, und das Limit des Containers, falls es eins gibt. Wird der Speicher knapp, erscheint ein Hinweis.
- **Empfohlenes Container-Limit**: wie viel Speicher du dem Container geben solltest. **Warum?** zeigt, wofür jeder Teil dieser Zahl da ist.
- **Läuft gerade**: jede große Aufgabe, die läuft, mit Fortschritt und, sobald genug Daten da sind, der ungefähren Restdauer. **Details** öffnet die eigene Ansicht der Aufgabe, wo du sie pausieren oder stoppen kannst.
- **In der Warteschlange**: Aufgaben, die bereit sind, aber auf ihren Zug warten, in der Reihenfolge. **Entfernen** nimmt eine aus der Schlange.
- **Durch einen Neustart gestoppt**: Aufgaben, die liefen oder warteten, als Downtify neu gestartet wurde. Wo die Seite die Aufgabe selbst starten kann, startet **Erneut starten** sie von vorn. Sonst bringt dich **Öffnen** zur Ansicht der Aufgabe.
- **Aufgabe starten**: die Aufgaben ohne Auswahl (die Doctor-Gesundheitsprüfung, die Suche nach defekten Songs, die Suche nach Formaten zum Umwandeln und der Lautheits-Scan). Aufgaben mit Auswahl, etwa das [Bibliotheks-Upgrade](library-upgrade.md) und der [Bericht über niedrige Bitraten](low-bitrate-report.md), öffnen stattdessen ihre eigene Ansicht.
- **Bewertungen von Deezer**: Gibt deinen Songs in Navidrome Sterne nach ihrer Beliebtheit bei Deezer, mit seinen Optionen und dem Knopf **Jetzt ausführen**. Früher war es unter **Einstellungen → Navidrome**; siehe [Bewertungen von Deezer](navidrome-ratings.md).
- **Zuletzt**: die letzten Aufgaben, die fertig wurden, gestoppt wurden oder fehlschlugen.

Die Seite aktualisiert sich alle paar Sekunden von selbst und stimmt daher auch nach dem Neuladen oder auf einem anderen Gerät. Die Ansichten dieser Aufgaben bleiben, wo sie sind; sie zeigen jetzt an, wenn eine Aufgabe auf ihren Zug wartet.

## Welche Aufgaben warten

Diese Aufgaben laufen durch die Schlange, egal von wo du sie startest:

- das [Bibliotheks-Upgrade](library-upgrade.md), Scan und Lauf (Songtexte, Cover, Tags und so weiter);
- beim [Doctor](doctor.md) die Gesundheitsprüfung, die Suche nach defekten Songs, die Suche nach Formaten zum Umwandeln und die Umwandlung in MP3;
- die Suche nach [niedrigen Bitraten](low-bitrate-report.md);
- der Lautheits-Scan ([Lautstärke-Normalisierung](playback-normalization.md));
- die Prüfung der Playlist- und Album-Cover.

Startest du eine, während eine andere beschäftigt ist, sagt dir die Ansicht, an welcher Stelle du stehst, und die Aufgabe startet von selbst, wenn sie dran ist. Nichts geht verloren: Die Schlange wird gespeichert, und nach einem Neustart erscheinen die wartenden Aufgaben unter **Durch einen Neustart gestoppt**. Der Doctor führt jeweils nur eine Prüfung aus: Läuft eine Doctor-Prüfung, wird das Starten einer weiteren mit der Meldung „Doctor ist beschäftigt“ abgelehnt, statt sie in die Schlange zu stellen. Starte sie einfach erneut, wenn die laufende fertig ist.

Diese warten **nicht** und werden nie aufgehalten:

- **Downloads und Watch-Prüfungen.** Eine Aufgabe, die auf Speicher wartet, bremst oder stoppt nie einen Download.
- **Sicherungen, Sternebewertungen und die Wanted-Prüfung.** Sie brauchen mehr Netzwerk als Speicher, und eine Sicherung soll nie hinter einem langen Scan warten. Sternebewertungen und die Wanted-Prüfung erscheinen unter **Läuft gerade**, solange sie laufen.
- **Doctor-Aufgaben, die die Download-Warteschlange anhalten** (der slskd-Scan und die Bereinigung). Sie sind kurz, und sie aufzuhalten würde deine Downloads pausiert lassen.

## Das Speicherbudget

Das **Budget** ist der Speicher, unter dem Downtify bleiben will. Wähle unter **Speicher** auf der Seite:

- **Automatisch** (Standard): 85 % des Speicherlimits des Containers. Ohne Container-Limit die Hälfte des Speichers der Maschine; die Seite sagt dann, dass kein Limit gefunden wurde, und empfiehlt, eines zu setzen.
- **Von Hand**: eine Zahl in GB, von 0,1 bis 1024. Nutze das, wenn die automatische Zahl für dein Setup nicht passt. Die Zahl 0 bedeutet automatisch.

Der als „genutzt“ angezeigte Wert ist der Speicher, den der Container wirklich braucht; er zählt für den Fall, dass der Speicher ausgeht. Nicht dabei ist der Cache, den dein System allein durch das Lesen von Musikdateien füllt und der bei Bedarf wieder freigegeben wird. Eine Anzeige, die den Cache mitzählt, etwa die eines NAS, kann eine größere Zahl zeigen.

Downtify prüft den Speicher alle paar Sekunden und ordnet ihn drei Stufen zu:

| Stufe      | Genutzter Speicher     | Was passiert                                                                                                    |
| ---------- | ---------------------- | --------------------------------------------------------------------------------------------------------------- |
| Normal     | Unter 70 % des Budgets | Zwei große Aufgaben dürfen gleichzeitig laufen, solange die Nutzung unter 40 % des Budgets liegt; darüber eine. |
| Vorsichtig | 70 % bis 85 %          | Eine große Aufgabe zur Zeit.                                                                                    |
| Halten     | Über 85 %              | Keine große Aufgabe startet. Sie warten in der Schlange.                                                        |

Die Stufen haben einen Abstand, damit Aufgaben nahe einer Grenze nicht alle paar Sekunden starten und stoppen. „Vorsichtig“ endet erst unter 65 %. „Halten“ endet erst unter 60 % und frühestens 30 Sekunden nach dem Beginn.

Beginnt ein Halten zum ersten Mal, während Aufgaben warten, geht eine **Speicher**-Nachricht an deine [Benachrichtigungs](notifications.md)-Kanäle. Sie wiederholt sich nicht, solange das Halten dauert.

Jede Aufgabe auf dieser Seite meldet diesen Kanälen außerdem, wann sie startet, wie weit sie ist und wann sie fertig ist oder fehlschlägt: die Doctor-Aufgaben, das Bibliotheks-Upgrade, die Lautheitsmessung, die Suche bei niedriger Bitrate und die Sternebewertungen (die Zeitpunkte wählst du je Aufgabe). Die Warteschlange hat eine eigene **Wartung**-Nachricht: eine Aufgabe wartet, bis sie dran ist, eine wartende Aufgabe konnte nicht starten, oder ein Neustart hat Aufgaben beendet (eine Minute nach dem Start gesendet, ohne die, die von selbst weiterlaufen).

::: info Noch nicht mitten in einer Aufgabe
Vorerst entscheidet das Budget, wann Aufgaben **starten**. Eine Aufgabe, die schon läuft, wird nicht mittendrin pausiert; jede Aufgabe lernt das, wenn sie auf kleine Häppchen umgestellt wird. Gib dem Container bis dahin etwas Luft (siehe unten).
:::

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
- Die Schlange und die Speicherwerte bremsen weder Downloads noch Suche oder Player.
- Wird der Speicher auf deinem System nie gelesen (zum Beispiel läuft Downtify unter Windows ohne Container), sagt die Seite, dass sie den Speicherverbrauch nicht lesen kann, und die Aufgaben laufen nur nacheinander, jeweils eine.

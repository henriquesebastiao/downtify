---
icon: lucide/download
---

# Update-Benachrichtigungen

Downtify prüft seine eigene [GitHub-Releases-Seite](https://github.com/henriquesebastiao/downtify/releases) einmal pro Stunde. Gibt es eine neuere Version, erscheint auf jeder Seite unten in der Seitenleiste ein Hinweis — auf dem Smartphone ein Punkt am Tab **Mehr** und eine Zeile oben in dessen Fenster — sowie unter **Einstellungen → Über**:

> ✦ Update 3.0.1 verfügbar

Ein Klick öffnet dieses Release auf GitHub.

## Neuigkeiten nach einem Update

Beim ersten Öffnen der Web-App nach einem Downtify-Update zeigt ein Dialog **Neu in Downtify 3.12.0** die Highlights der Version, mit einer Schaltfläche **Vollständiges Änderungsprotokoll**, die die Version auf GitHub öffnet, und einer dezenten Zeile, um dem Repository einen Stern zu geben. **Verstanden** (oder Schließen) blendet ihn bis zum nächsten Update aus. **Einstellungen → Über → Neuigkeiten** öffnet ihn erneut.

- Das wird pro Browser gespeichert: Jeder Browser (und jede darin angemeldete Person) sieht ihn einmal pro Update. Ein Browser, der Downtify noch nie geöffnet hat — eine Neuinstallation — bekommt ihn nicht.
- Die Highlights sind in der App enthalten, der Dialog funktioniert also ohne Internet; nur die beiden Links führen zu GitHub. Eine Version ohne geschriebene Highlights zeigt nur den Link zu ihrem Änderungsprotokoll.
- Er wartet auf die Anmeldung und öffnet sich nicht über der Aufforderung, das Standardpasswort zu ändern.

## So funktioniert es

- Eine Hintergrundaufgabe im Backend (`downtify/core/update_check.py`) holt das neueste Release über die GitHub-API einmal direkt beim Start und danach jede Stunde. Sie läuft nach dem Prinzip „abschicken und vergessen“: In der Oberfläche wartet nichts darauf.
- Die Weboberfläche liest das zwischengespeicherte Ergebnis einmal pro Stunde über `GET /api/check_update` (siehe [API-Referenz](../api-reference.md)) und zeigt den Hinweis, sobald eine neuere Version gefunden wird.
- Versionen werden numerisch verglichen (`2.10.0` < `2.9.0` ist falsch, anders als bei einem einfachen Zeichenkettenvergleich); ein optionales `v` vor dem Release-Tag wird ignoriert.

## Wenn GitHub nicht erreichbar ist

Eine fehlgeschlagene Prüfung (Host offline, GitHub-Ratenlimit) wird protokolliert und beim nächsten stündlichen Durchlauf einfach wiederholt — das vorherige Ergebnis, falls vorhanden, bleibt bis dahin gültig. Die Prüfung blockiert nie etwas anderes in Downtify; es gibt dafür keine Fehlermeldung für den Nutzer.

## Es wird nichts automatisch heruntergeladen

Das *meldet* nur, dass es eine neue Version gibt — Downtify aktualisiert sich nicht selbst (nur yt-dlp kann das, siehe unten). Zum tatsächlichen Aktualisieren ziehst du das neue Image und erstellst den Container neu:

```bash
docker compose pull
docker compose up -d
```

## yt-dlp-Updates

YouTube ändert seine Seiten alle paar Wochen, und ein älteres [yt-dlp](https://github.com/yt-dlp/yt-dlp) lässt dann jeden YouTube-Download scheitern, bis es aktualisiert wird. Jede Downtify-Version bringt das yt-dlp ihrer Zeit mit, daher wartet eine Korrektur normalerweise auf die nächste Version. **Einstellungen → Audioquellen → YouTube → yt-dlp** kann es dazwischen aktualisieren. Standardmäßig ist das an; wer es ausschaltet, für den bleibt es aus.

Ist **yt-dlp selbst aktualisieren** an, macht Downtify einmal am Tag (und innerhalb von zwei Stunden, wenn YouTube-Downloads immer wieder scheitern) Folgendes:

1. es fragt [PyPI](https://pypi.org/project/yt-dlp/) nach der neuesten yt-dlp-Version;
2. es lädt deren Wheel herunter und prüft es gegen die SHA-256-Prüfsumme, die PyPI veröffentlicht;
3. es entpackt nur das Paket `yt_dlp` nach `<data>/yt-dlp/<version>/` (nichts wird ins Image installiert, und kein Setup-Code läuft);
4. es testet es in einem eigenen Prozess: Es muss die Audioformate eines YouTube-Videos lesen, so wie ein Download beginnt (mit deinen Cookies, falls du welche hochgeladen hast);
5. es behält es nur, wenn der Test besteht, und lädt es beim nächsten Start von Downtify.

Ist **Neu starten, wenn es ruhig ist** an (Standard), startet Downtify danach von selbst neu, sobald nichts heruntergeladen wird und kein langer Auftrag (Doctor, Bibliotheks-Upgrade, Bewertungen, Backup…) läuft. Es startet im selben Container neu, so wie eine Portänderung unter **Einstellungen → Server**. **Jetzt neu starten** macht es sofort.

Wenn etwas schiefgeht:

- Eine Version, die den Test nicht besteht, während die verwendete ihn besteht, wird nie verwendet.
- Scheitern beide, ist YouTube vielleicht nicht erreichbar oder will frische Cookies: Es ändert sich nichts, und die nächste Prüfung versucht es erneut.
- Eine gespeicherte Kopie, die sich beim Start von Downtify nicht laden lässt, wird beiseitegelegt, und stattdessen wird die vorherige Version (oder die integrierte) verwendet.
- **Zurück zu …** kehrt zur vorherigen Version zurück, und die neuere Version wird nicht erneut installiert. **Integrierte Version verwenden** kehrt zum yt-dlp zurück, das mit dem Image kam, und schaltet die Aktualisierung aus. Beides gilt ab dem nächsten Neustart.

Nur die aktuelle und die vorherige Version bleiben auf der Festplatte. Ein Downtify-Update bringt ein neues integriertes yt-dlp; eine gespeicherte Kopie, die älter ist, wird nicht verwendet.

### Wenn YouTube-Downloads immer wieder scheitern

Ob die Aktualisierung an ist oder nicht: Downtify beobachtet die YouTube-Downloads. Scheitern zehn in Folge, bei mindestens drei verschiedenen Titeln, aus Gründen, die nicht an einem einzelnen Titel liegen (entfernt, privat, regional gesperrt, altersbeschränkt) oder am Netzwerk, zeigt die Karte **yt-dlp** das an, und die [Benachrichtigung](notifications.md) **yt-dlp** meldet es, mit dem verwendeten yt-dlp und dem letzten Fehler. Ist die Aktualisierung aus, sagt sie auch, wenn ein neueres yt-dlp erschienen ist. Der erste YouTube-Download, der wieder klappt, sendet „geht wieder“.

Sind die meisten dieser Fehler die Bot-Prüfung von YouTube („Sign in to confirm you're not a bot“), kommt die Nachricht stattdessen als Benachrichtigung **YouTube-Cookies** und bittet um frische [Cookies](youtube-cookies.md).

### Selbstreparatur

Wenn YouTube-Downloads immer wieder scheitern, sagt Downtify es nicht nur. Innerhalb weniger Minuten probiert es eine Lösung nach der anderen und hört bei der ersten auf, die den Test besteht:

1. den Cache von yt-dlp leeren (alte Player- oder Solver-Daten);
2. die eigenen Player-Clients von yt-dlp statt der Liste von Downtify nutzen, oder umgekehrt. Das braucht keinen Neustart, und **Player-Clients von Downtify nutzen** macht es rückgängig;
3. die neueste yt-dlp-Version, wenn sie neuer ist als die verwendete;
4. den neuesten **Nightly-Build**: yt-dlp liefert YouTube-Fixes dort Tage vor einer Version aus. Sobald eine neuere Version den Test besteht, kehrt die tägliche Prüfung zu ihr zurück;
5. ein neueres **Deno**, das Programm, mit dem yt-dlp die JavaScript-Prüfungen von YouTube löst, wenn yt-dlp danach fragt oder sein Test zeigt, dass die Prüfungen nicht gelöst werden. Es kommt aus dem PyPI-Paket `deno`, wird gegen seine Prüfsumme geprüft und in `<data>/deno/` abgelegt.

Schritte 1 und 2 laufen auch bei ausgeschaltetem Aktualisieren; Schritte 3 bis 5 brauchen **yt-dlp selbst aktualisieren**. **Jetzt reparieren** auf der yt-dlp-Karte führt dieselben Schritte sofort aus, und die Karte zeigt die letzte Reparatur. Die Benachrichtigung **yt-dlp** sagt, was geholfen hat oder was versucht wurde.

Jedes neue yt-dlp bringt außerdem genau den Challenge-Solver (`yt-dlp-ejs`) mit, den es verlangt, und jeder Test nutzt die Einstellungen echter Downloads (Player-Clients, Cookies, Deno). Eine Version, die den Test besteht, lädt also auch herunter.

Ist die Lösung ein neues yt-dlp, während YouTube scheitert, wartet Downtify nicht, bis die Warteschlange leer ist: Laufende Downloads bekommen fünf Minuten, dann startet Downtify neu und die Warteschlange macht dort weiter, wo sie aufgehört hat. Lange Aufgaben (Doctor, Bibliotheks-Upgrade, Backup…) halten den Neustart weiterhin auf.

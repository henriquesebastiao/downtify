---
icon: lucide/file-text
---

# Diagnose exportieren

**Einstellungen → Über → Diagnose exportieren** lädt eine Textdatei herunter, mit der jemand anderes herausfinden kann, was schiefgelaufen ist: der Maintainer und andere Nutzer in einem GitHub-Issue oder ein KI-Chat (ChatGPT, Claude, Gemini, …), den du um Hilfe bittest. Nur Admins sehen den Knopf.

## Was in der Datei steht

- **System**: die Versionen von Downtify, yt-dlp, Python und ffmpeg, das Betriebssystem, ob es in Docker läuft, Speicherverbrauch und -limit, freier Speicherplatz, wie lange Downtify schon läuft und wie viele Songs die Bibliothek hat.
- **Funktionen**: welche Integrationen eingeschaltet sind (slskd, Navidrome, Deemix, AcoustID, Benachrichtigungen, …).
- **Einstellungen**: alles auf der Einstellungsseite und die Benachrichtigungseinstellungen.
- **Umgebung**: die Umgebungsvariablen, die Downtify liest (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Letzte Logzeilen**: ungefähr das letzte 1 MB des Logs, die neuesten Zeilen unten.

Die Datei heißt `downtify-diagnostics-<date>-<time>.txt`. Datenbank, Hörverlauf, Konten, `cookies.txt`, Sicherungen und Musik sind nie darin.

## Was entfernt wird

Passwörter, API-Schlüssel, Tokens, Discord- und andere Webhook-Links, Bot-Tokens, Cookies, Signaturen signierter Links und E-Mail-Adressen werden zu `<removed>`, in den Einstellungen genauso wie in den Logzeilen. Ein Geheimnis, das nie gesetzt wurde, bleibt leer, damit man trotzdem sieht, ob es ausgefüllt war. Downtify prüft auf drei Arten: nach dem Namen jeder Einstellung, danach, wie Geheimnisse aussehen (`api_key=…`, `user:password@` in einem Link, eine E-Mail-Adresse), und nach den tatsächlich gespeicherten geheimen Werten, wo immer sie auftauchen.

Serveradressen, Benutzernamen, Ordnerpfade sowie Song-, Künstler- und Playlistnamen bleiben absichtlich drin: Oft erklären gerade sie das Problem. Die Datei ist reiner Text, du kannst also vor dem Posten alles herauslöschen. Lies sie bitte, bevor du sie irgendwo öffentlich postest.

## Die Logdatei

Downtify schreibt sein Log zusätzlich nach `logs/downtify.log` im Datenordner (`/data/logs` in Docker), höchstens zwei Dateien zu 5 MB, die älteste wird zuerst gelöscht. So sind die Zeilen von vor einem Neustart oder Absturz noch da. Es folgt `DOWNTIFY_LOG_LEVEL`. Kann in den Ordner nicht geschrieben werden, loggt Downtify nur ins Terminal, und die Datei sagt, dass es noch kein Log gibt.

## So benutzt du sie

- **GitHub-Issue**: zieh die Datei in das Textfeld des Issues und schreib, was du getan hast und was passiert ist.
- **KI-Chat**: hänge die Datei an (oder füge ihren Text ein), beschreibe das Problem und frag nach der Ursache.

Siehe auch [Fehlerbehebung](../troubleshooting.md).

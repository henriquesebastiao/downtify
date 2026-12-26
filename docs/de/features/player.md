---
icon: lucide/headphones
---

# Eingebauter Player

Downtify bringt einen Web-Player mit, damit du deine heruntergeladene Musik ohne separate App hören kannst. Drücke Play bei einem beliebigen Titel, Album, Künstler oder einer Playlist in der Bibliothek — oder bei einem fertigen Download in der Warteschlange — und der Player startet.

## Player-Leiste

Solange ein Titel geladen ist, schwebt unten auf jeder Seite eine Player-Leiste: Cover, Titel und Künstler, Zufall, Zurück, Play/Pause, Weiter, Wiederholen, verstrichene/Gesamtzeit und Verknüpfungen zu den Panels für Songtext und Als Nächstes (das für den Songtext lässt sich [ausblenden](#hiding-the-lyrics)). Auf breiten Bildschirmen hat sie außerdem einen Lautstärkeregler und an ihrer Oberkante eine Suchleiste; am Handy kannst du durch Tippen oder Ziehen auf der dünnen Linie am unteren Rand vor- und zurückspulen.

Neben dem Titel ist ein Herz, um den [Song zu liken](liked-songs.md); das Handy lässt es in der Leiste weg, um Platz für den Titel zu lassen, und hat es stattdessen in **Wiedergabe** und in den Titellisten.

Klicke auf Titel oder Cover oder auf die Schaltfläche zum Vergrößern, um **Wiedergabe** zu öffnen.

## Wiedergabe

Eine Vollbildansicht, getönt mit Farben aus dem Cover des aktuellen Albums:

- **Großes Cover**, Titel und Künstler (klicke auf den Künstler oder das Label *Wiedergabe von*, um zu diesem Künstler, Album oder dieser Playlist zu springen), mit einem Herz neben dem Titel, um den [Song zu liken](liked-songs.md). Cover und Songtext schrumpfen mit dem Fenster — auch wenn du nur dessen Höhe änderst —, damit sie unter der Kopfzeile bleiben.
- **Suchleiste** — klicke oder ziehe, oder nutze die Pfeiltasten, wenn sie den Fokus hat. Während ein Titel spielt, treiben sanfte Wellen in Farben aus dem Albumcover über den gespielten Teil; sie legen sich bei Pause flach und stehen still, wenn dein System reduzierte Bewegung wünscht
- **Wiedergabesteuerung** — Zufall, Zurück, Play/Pause, Weiter, Wiederholen (aus → alle wiederholen → einen wiederholen)
- **Lautstärke** mit Stummschaltung, zwischen Sitzungen gespeichert. Am Handy ausgeblendet, wo die Hardware-Tasten die Lautstärke steuern
- **Sleeptimer** — beendet die Wiedergabe nach 15, 30, 45, 60 oder 90 Minuten oder am Ende des aktuellen Titels. Die verbleibende Zeit steht neben der Timer-Schaltfläche
- **Dateiinfo** — Format und Größe der gerade gespielten Datei

Vier Panels sitzen auf breiten Bildschirmen neben dem Cover oder ersetzen es am Handy:

- **Songtexte** — zeitsynchronisierte Songtexte heben die aktuelle Zeile hervor und scrollen mit dem Song; klicke auf eine Zeile, um dorthin zu springen. Einfache Songtexte werden unverändert gezeigt. Songtexte stammen aus der `.lrc`-Datei neben dem Titel oder aus den in seinen Tags eingebetteten — siehe [Songtexte](lyrics.md). Du kannst dieses Panel ausblenden — siehe [Songtexte ausblenden](#hiding-the-lyrics).
- **Als Nächstes** — die Wiedergabewarteschlange. Ziehe Titel, um sie neu zu ordnen, entferne einzelne Titel oder leere alles nach dem aktuellen.
- **Details** — Titel, Künstler, Album, Titelnummer, Jahr, Länge, Format, Größe, Hinzufügedatum und Dateipfad.
- **Equalizer** — forme den Klang mit zehn Frequenzbändern; siehe [Equalizer](#equalizer).

Wiedergabe ist Teil der Seitenadresse (`?np=1`, plus `&panel=lyrics|queue|details|equalizer`), sodass die Zurück-Schaltfläche des Browsers sie schließt und ein Neuladen sie offen hält.

## Songtexte ausblenden

Lieber das Artwork und die Warteschlange ohne die Worte? Schalte **Einstellungen → Allgemein → Player → Songtexte im Player anzeigen** aus. Es gilt sofort und nimmt alles weg, was im Player zu Songtexten führt:

- das Panel **Songtexte** und seinen Tab (am Handy seine Schaltfläche in der Fußzeile von Wiedergabe);
- die Songtext-Schaltfläche in der Player-Leiste;
- das Kürzel `L`, das auch aus der Kürzelliste (`?`) verschwindet.

Wiedergabe öffnet dann stattdessen auf **Als Nächstes**. Ein Link auf `&panel=lyrics` aus der Zeit vor dem Ausschalten landet ebenfalls dort, statt auf einem leeren Tab. Der Player fragt die Songtexte eines Titels gar nicht erst ab, solange sie ausgeblendet sind.

::: info Ausblenden ist nicht Löschen
Das ändert nur, was der Player zeigt. Deine Dateien behalten die Songtexte, die Downtify darin eingebettet hat, und die `.lrc`-Dateien daneben bleiben an Ort und Stelle, sodass Medienserver und andere Player sie weiterhin sehen. Downloads holen ebenfalls weiter Songtexte — das ist die separate Einstellung **Songtexte herunterladen** unter **Tags und Songtexte** (siehe [Songtexte](lyrics.md)).
:::

Wie das Thema und der Equalizer wird die Wahl im Browser gespeichert (`localStorage`), gilt also pro Gerät und pro Browser, nicht pro Downtify-Server — du kannst die Songtexte am Handy ausblenden und am Desktop behalten.

**Überblenden**

Unter **Einstellungen → Allgemein → Player → Überblenden** kannst du Bibliothekstitel beim automatischen Wechsel bis zu 12 Sekunden überlappen lassen. Die Einstellung gilt für diesen Browser, nutzt Web Audio und steht anfangs auf **Aus**.

Bei Podcasts, Streams, gleichzeitiger Tonausgabe auf mehreren Geräten, Titelwiederholung und einem Sleep-Timer bis zum Titelende bleibt der normale Wechsel erhalten. Das gilt auch für sehr kurze Titel und wenn der nächste Titel zu spät lädt.

## Equalizer

Ein grafischer Zehnband-Equalizer im Panel **Equalizer** von Wiedergabe (oder drücke `E`). Er ist als **Experimentell** gekennzeichnet: Er kann sich noch ändern und in manchen Browsern Probleme machen (siehe [Browser-Unterstützung](#browser-support)).

- **Bänder** bei 31, 62, 125, 250, 500 Hz und 1, 2, 4, 8, 16 kHz, jedes ±12 dB in 0,5-dB-Schritten. Die Bänder bei 31 Hz und 16 kHz sind Shelves, heben oder senken also auch alles darunter / darüber. Ziehe ein Band, oder gib ihm den Fokus und nutze die Pfeiltasten (`Page Up`/`Page Down` für 1 dB, `Home`/`End` für die Grenzen); ein Doppelklick setzt es auf 0 zurück.
- **Voreinstellungen** — Neutral, Bassverstärkung, Höhenverstärkung, Gesang, Rock, Elektronisch und Akustisch. Wird danach ein Band bewegt, wird die Voreinstellung zu **Benutzerdefiniert**.
- **Vorverstärkung** — ±12 dB obendrauf.
- **Ein-/Ausschalter** und **Zurücksetzen** (zurück auf Neutral, Vorverstärkung 0, aus). Ein Band zu bewegen oder eine Voreinstellung zu wählen schaltet den Equalizer ebenfalls ein.
- Die Kurve hinter den Reglern ist die kombinierte Antwort aller Bänder.

Angehobene Bänder würden laute Musik über Vollaussteuerung hinausdrücken und verzerren, daher senkt Downtify die Lautstärke automatisch um die höchste Anhebung der Kurve — das Panel nennt den Betrag. Das hält die Spitze bei 0 dB, sodass eine angehobene Voreinstellung den Klang umformt, statt ihn nur lauter zu machen. Eine Vorverstärkung über 0 dB nimmt diese Sicherheitsreserve weg, und das Panel warnt, dass laute Passagen verzerren können.

Die Einstellungen werden im Browser gespeichert (`localStorage`) und gelten für alles, was du spielst, in jedem Tab, bis du sie änderst. Sie gelten pro Browser, nicht pro Downtify-Server.

### Browser-Unterstützung

Der Equalizer nutzt die Web Audio API, in allen aktuellen Browsern verfügbar. Auch Überblenden und Lautstärkeanpassung nutzen Web Audio. Ist er an, läuft das Audio für den Rest des Besuchs durch ihn — Ausschalten flacht nur alle Bänder ab.

::: warning Safari auf iPhone und iPad
iOS kann Web Audio pausieren, wenn der Bildschirm sperrt oder du die App wechselst, was die Wiedergabe bei eingeschaltetem Equalizer stoppt. Hörst du mit ausgeschaltetem Bildschirm, schalte den Equalizer aus und lade die Seite neu.
:::

## Die Warteschlange aufbauen

Das Abspielen eines Albums, Künstlers, einer Playlist oder der Titelliste reiht diese Titel der Reihe nach ein, beginnend mit dem gewählten. **Zufall** bei einer Sammlung startet sie in zufälliger Reihenfolge. Titel, die du nicht heruntergeladen hast, spielen direkt in der Warteschlange vollständig, ausgeliefert aus dem Stream-Cache des Servers: Während einer spielt, wird der nächste schon einen Titel im Voraus vorbereitet, sodass die Wiedergabe durch nicht heruntergeladene Zeilen ohne Halt läuft — auch dort, wo der Browser selbst YouTube nicht erreicht. Ein gestreamter Titel wird nie gespeichert, geliked oder über Neuladen hinaus gemerkt.

Das Menü jedes Titels (die Schaltfläche **⋯**, oder Rechtsklick am Desktop) hat:

- **Als nächstes abspielen** — direkt nach dem aktuellen Titel einfügen
- **Zur Warteschlange hinzufügen** — ans Ende anhängen
- **Zum Album** / **Zum Künstler**
- **Auf diesem Gerät speichern** — die Datei über den Browser herunterladen
- **Aus Bibliothek löschen**

Dieselben Aktionen gelten für eine Mehrfachauswahl in der Bibliothek.

Warteschlange, aktueller Titel, seine Position, Zufall und Wiederholen werden gemerkt, sodass das erneute Öffnen von Downtify dort fortsetzt, wo du aufgehört hast (Warteschlangen mit mehr als 2000 Titeln werden nicht gemerkt). Gelöschte Dateien fallen automatisch aus der Warteschlange.

## Auf einem anderen Gerät fortsetzen

Spielt dasselbe Konto woanders Musik – in einem anderen Browser, einem anderen Tab oder einer App, die das unterstützt –, erscheint rechts in der oberen Leiste die Schaltfläche **Geräte** (zwei Bildschirme). Sie öffnet ein Panel, das jedes andere Gerät mit seinem Namen, dem gespielten Titel und dem Status (Wiedergabe oder pausiert) auflistet. Es erscheint nur, solange mindestens ein anderes Gerät da ist.

Für jedes Gerät kannst du:

- mit **Vorheriger Titel**, **Wiedergabe** / **Pause** und **Nächster Titel** es von hier aus steuern;
- **Hier fortsetzen**: Seine Warteschlange wird hier geladen, beim Titel und an der Stelle, die es erreicht hatte, und das andere Gerät pausiert und zeigt an, wohin die Musik gewechselt ist;
- **Dort anhören**: Die Warteschlange und Position dieses Tabs an das Gerät schicken, das sie abspielt, während dieser Tab pausiert. Das erscheint nur, solange in diesem Tab ein Titel aus deiner Bibliothek geladen ist, und ein nicht erreichbares Gerät zeigt einen Fehler.

Die Liste folgt den Geräten live. Ein pausiertes Gerät bleibt in der Liste und lässt sich noch bis zu 30 Minuten nach der Pause steuern.

Aufgeführt werden nur deine eigenen Geräte, nie die eines anderen Kontos. Ein Gerät verschwindet etwa 90 Sekunden, nachdem es aufgehört hat zu spielen oder geschlossen wurde, aus der Liste. Übernommen werden die Titel deiner Bibliothek: gestreamte, nicht heruntergeladene Titel, Hörproben und Podcasts gehen nicht mit. Apps machen mit, sobald sie es unterstützen (siehe den [Vertrag für mobile Clients](../mobile-client-contract.md#continue-on-another-device)).

### Synchron abspielen

Mehrere deiner Geräte können denselben Titel im selben Moment spielen, in einem Raum oder in mehreren. Im Panel **Geräte** lässt dich **Synchron abspielen** die teilnehmenden Geräte ankreuzen (**Dieses Gerät** eingeschlossen; mindestens zwei) und dann **Synchronisation starten**. Das Gerät, das gerade spielt, führt (zuerst dieser Tab); die anderen folgen ihm, laden seinen Titel und bleiben wenige Millisekunden hinter ihm. Pausieren, Spulen oder Titelwechsel am Anführer bewegt alle. Das Panel zeigt den Titel der Gruppe mit einer einzigen Reihe **Vorheriger Titel**, **Wiedergabe** / **Pause**, **Nächster Titel** für die ganze Gruppe, dann eine Zeile je Gerät: Tippe auf ein Gerät, um nur dort zu spielen (**Hier abspielen** / **Dort abspielen**); der Lautsprecher-Knopf der Zeile fügt es den Ausgaben hinzu oder nimmt es heraus (das letzte tönende Gerät lässt sich nicht abschalten); **Alle abspielen** lässt alle klingen. Die Tasten **Vorheriger Titel**, **Wiedergabe** / **Pause** und **Nächster Titel** an einem folgenden Gerät werden an den Anführer geschickt.

- **Synchronisation verlassen** nimmt dieses Gerät heraus und lässt die anderen weiterspielen; **Synchronisation beenden** beendet die Gruppe für alle.
- **Synchronisationsverzögerung** (−500 bis +500 ms, auf diesem Gerät gespeichert) verschiebt nur dieses Gerät. Erhöhe sie bei einem Bluetooth-Lautsprecher, der zu spät klingt, senke sie bei einem, der zu früh klingt, bis die Lautsprecher nach Gehör zusammenpassen. Browser melden die Latenz der Audioausgabe nur grob, deshalb dient dieser Regler dem Feinabgleich eines drahtlosen Ausgangs.
- **Die Lautstärke** gehört zu jedem Gerät einzeln: Jede Zeile im Geräte-Bereich (dieses Gerät, die anderen und die, die für sich spielen) hat einen Lautstärkeregler, der die Lautstärke dieses Geräts einstellt, hier oder aus der Ferne; das Gerät übernimmt sie und meldet sie zurück. Das ist nicht die Lautsprecher-Taste: Der Lautsprecher nimmt das Gerät in den Ton der Gruppe auf oder heraus, der Regler ändert nur, wie laut es spielt (ein Gerät auf 0 zählt weiter als spielend). Der Leader zwingt den anderen seine Lautstärke nicht auf, und ein Follower gibt seine nicht weiter; ein stilles Gerät behält seinen Pegel für den Moment, in dem es den Ton bekommt; ein Gerät, das seine Lautstärke nicht meldet (eine ältere App), zeigt keinen Regler.
- Solange ein Gerät in einer Gruppe ist, wird seine eigene Wiedergabegeschwindigkeit beiseitegelegt und beim Verlassen wiederhergestellt; ein folgendes Gerät springt nie von selbst zum nächsten Titel, es wartet auf den Anführer.
- Verschwindet der Anführer (sein Tab schließt sich, er stoppt, er verliert das Netz), übernimmt das nächste Gerät der Gruppe und die Musik läuft ohne Unterbrechung weiter; eine dezente Meldung nennt das Gerät. Ein Anführer, der nur verstummt, wird nach etwa 4 Sekunden ersetzt, und die folgenden Geräte spielen währenddessen allein weiter.

Genauigkeit: Nach wenigen Sekunden liegen die Geräte etwa 30 ms auseinander (das Ziel; es hängt von der Audioausgabe jedes Geräts und der Netzwerk-Laufzeit ab, die alle 30 Sekunden gemessen wird). Ein Gerät, das weit daneben liegt, springt an die richtige Stelle, ein fast richtiges wird bis zu 5 % schneller oder langsamer, ohne die Tonhöhe zu ändern. Grenzen: Nur Titel deiner Bibliothek spielen synchron (ein folgendes Gerät ohne den Titel meldet das), nur deine eigenen Geräte können teilnehmen, ein Gerät muss eine Wiedergabe gemeldet haben (ein Titel geladen), um als **Dieses Gerät** zu erscheinen, und drahtlose Ausgänge fügen eine Latenz hinzu, die kein Browser genau messen kann.

## Tastatur und Medientasten

| Taste | Aktion |
|-----|--------|
| `Space` | Play / Pause |
| `←` / `→` | 5 Sekunden vor/zurück |
| `Shift` + `←` / `→` | Vorheriger / nächster Titel |
| `↑` / `↓` | Lautstärke |
| `M` | Stumm |
| `S` | Zufall |
| `R` | Wiederholen |
| `L` | Songtexte öffnen (außer [ausgeblendet](#hiding-the-lyrics)) |
| `Q` | Als Nächstes öffnen |
| `E` | Equalizer öffnen |
| `Ctrl` / `⌘` + `K` oder `/` | Suche |
| `Ctrl` / `⌘` + `F` | In der Playlist suchen (auf der Seite einer Playlist) |
| `G` dann `L` / `D` | Zur Bibliothek / Warteschlange |
| `Esc` | Wiedergabe schließen |
| `?` | Alle Kürzel anzeigen |

Kürzel werden ignoriert, während du in ein Feld tippst oder ein Dialog offen ist.

Der Player meldet dem Betriebssystem über die Media Session den Titel, das Cover, die Dauer und die Abspielposition. Auf unterstützten Sperrbildschirmen kannst du die Zeitleiste zum Spulen ziehen und mit den Pfeiltasten den Titel wechseln. Auf iPhone und iPad fordert der Player für Musik die Tasten zum Titelwechsel an. Bei Podcasts bleiben die Zehn-Sekunden-Sprünge erhalten. Welche Bedienelemente erscheinen, entscheiden Browser und Betriebssystem. Auch die Medientasten am Headset und an der Tastatur funktionieren.

## So funktioniert es

Titel kommen aus der Bibliotheksliste (`GET /tracks`), die Titel, Künstler, Album, Titelnummer, Jahr und Länge aus den Tags jeder Datei liest. Dateien werden aus dem statischen Mount `/downloads` ausgeliefert; slskd-Downloads, die [an Ort und Stelle gelassen](slskd-navidrome.md#leave-files-in-place) wurden, werden über `/media/slskd/…` abgespielt. Das Cover kommt von `/cover` und die Songtexte von `/lyrics` — siehe die [API-Referenz](../api-reference.md#file-management).

Die Wiedergabe nutzt das native HTML5-Audio des Browsers. Keine Plugins, keine zusätzlichen Prozesse.

## Unterstützte Formate

Der Player kann jedes Format abspielen, das die HTML5-Audio-Engine deines Browsers unterstützt. Das umfasst typischerweise MP3, M4A/AAC, OGG und OPUS in allen modernen Browsern. Die FLAC-Unterstützung variiert — Chrome und Edge unterstützen es nativ; Firefox und Safari womöglich nicht.

---
icon: lucide/youtube
---

# YouTube-letöltések feljavítása

A YouTube és a YouTube Music nagyjából **128–160 kbps**-os hangot ad. A Downtify a választott formátumban menti, például MP3 320-ként, de a címke nem tudja visszaadni, ami a forrásban nem volt meg: a fájlon 320 kbps áll, a hang marad 128 körül. Valódi 320 kbps-os másolatok a Soulseekről (slskd) jönnek.

A **YouTube-letöltések feljavítása** megkeresi ezeket a dalokat, és mindegyiket **automatikusan** lecseréli egy valódi Soulseek-másolatra. Minden lecserélt fájl a [zenekukába](music-trash.md) kerül, így visszavonható. Ha egy dal nem javítható fel, az oldal megmondja, miért, és mi segíthet.

Csak adminok használhatják (lásd [Felhasználók és bejelentkezés](users.md#admins-and-users)). Kell hozzá az [slskd](slskd-navidrome.md) és a [zenekuka](music-trash.md).

## Megnyitás

A **Könyvtárban** nyisd meg a **Könyvtár feljavítása** oldalt, és nyomd meg a **Megnyitás** gombot a **YouTube-letöltések feljavítása** alatt.

Az oldal megnyitása semmit sem olvas és nem ír. Semmi sem cserélődik, amíg meg nem nyomod az **Indítás** gombot (vagy be nem kapcsolod a **Folytatás minden éjjel** kapcsolót).

## Mit talál meg

- **A dalokat, amelyeket a Downtify a YouTube-ról vagy a YouTube Musicról töltött le.** A Downtify megjegyzi, honnan jött minden letöltés.
- **Régebbi, ismert forrás nélküli veszteséges dalokat** (amelyek még azelőtt jöttek, hogy a Downtify ezt feljegyezte volna). Mindegyiket **egyszer** ellenőrzi: hol érnek véget a magas frekvenciái, és hogyan készült. Egy YouTube-átalakítás vagy egy 16 kHz körüli levágás elárulja a gyenge minőségű forrást, bármit is mond a címke. Ehhez FFmpeg kell a szerveren; nélküle csak az ismert YouTube-forrású dalok javulnak fel.

A Soulseekről, Deemixből vagy zenei mappából jött dalokhoz nem nyúl, ahogy a veszteségmentes (FLAC) fájlokhoz sem. Az a dal, amelynek a hangja már jó, a **Már jó** alatt jelenik meg, és többé nem ellenőrzi.

## Hogyan javul fel egy dal

Minden dalhoz a Downtify ugyanúgy keres a Soulseeken, mint az [Alacsony bitráta jelentés](low-bitrate-report.md), és csak olyan másolatot fogad el, amely **jobb a dal valódi minőségénél** (YouTube-os dalnál kb. 128 kbps): először 320 kbps-os MP3-at, aztán 256 kbps vagy afölöttit, aztán más veszteséges formátumot 256 kbps-tól. Veszteségmentes másolatot nem használ, a **Kerülendő formátumok** ([Letöltési beállítások](download-settings.md)) között szereplő formátumot pedig soha.

Ha az egyezés egyértelmű, a Downtify letölti a másolatot, és ellenőrzi: olvasható hang, a jó dal, nagyjából ugyanaz a hossz, tényleg jobb a dalodnál, és **a saját hangja sem árulhatja el, hogy ez is gyenge minőségű**. A megfelelt másolat pontosan úgy cseréli le a dalt, mint a **Csere** az Alacsony bitráta jelentésben: ugyanazok a címkék, borító és dalszöveg, minden lejátszási lista, kedvelés és értékelés átkerül rá, a régi fájl pedig annak az adminnak a zenekukájába kerül, aki megnyomta az **Indítás** gombot.

Ha a Downtify nem biztos a dolgában (az egyezés lehet egy másik változat, vagy a másolat hangja nem ellenőrizhető biztosan), a dal az **Ellenőrzésre vár** alatt várakozik.

A dalok egyenként kerülnek sorra, közöttük rövid szünettel, hogy a letöltések megtartsák a helyüket.

## Futtatás

- Az **Indítás** a háttérben elindít egy futást. Elhagyhatod az oldalt; a futás folytatódik, és újraindítás után magától újra elindul.
- A **Leállítás** az aktuális dal után áll le.
- A **Folytatás minden éjjel** minden éjjel 3:00-kor (szerveridő szerint) a hátralévő dalok közül legfeljebb 200-at dolgoz fel. Alapból ki van kapcsolva.

Futás közben az oldal mutatja az aktuális dalt, és az első alkalommal azt is, hány ismert forrás nélküli dalt ellenőrzött már. A számlálók mutatják, hány dal lett **Megtalálva**, és hány **Várakozik**, lett **Feljavítva**, **Nem sikerült**, illetve **Ellenőrzésre vár**.

Ha az slskd nem válaszol, vagy kiesik a Soulseek-hálózatból, a futás leáll, és ezt jelzi; az aktuális dal legközelebb újra sorra kerül. [Csak könyvtár módban](library-only.md) semmi sem fut.

## Ha egy dal nem javítható fel

A **Nem sikerült feljavítani** okok szerint csoportosítja a dalokat. Minden ok megmondja, mi segíthet, gyakran egy slskd-beállítás, a **Dalok mutatása** pedig felsorolja őket. Egy sikertelen dal nem kerül sorra minden futáskor: nyomd meg az **Újra** gombot egy csoportnál, vagy a **Mind újra** gombot. Az slskd-beállítások mentése után ezek a dalok a következő futáskor szintén újra sorra kerülnek; magától semmi sem indul.

| Ok                                    | Mi segíthet                                                                 |
| ------------------------------------- | --------------------------------------------------------------------------- |
| **Senki sem osztotta meg**            | Később újra; a hosszabb **Teljes időkorlát** több időt ad a keresésnek      |
| **Egy másolat sem egyezett**          | A dal címkéinek ellenőrzése; ezen egy beállítás sem változtat               |
| **Az egyezés nem elég közeli**        | Később újra; ezen egy beállítás sem változtat                               |
| **Nincs elég jó másolat**             | Kevesebb **Kerülendő formátum**                                             |
| **Nincs a tiédnél jobb másolat**      | Semmi: a **Mind újra** kihagyja                                             |
| **A keresés nem működött**            | Újra; hosszabb **Teljes időkorlát**                                         |
| **Nincs cím vagy előadó**             | Add hozzá a fájlhoz; a **Mind újra** kihagyja                               |
| **A letöltés nem fejeződött be**      | Később újra; hosszabb **Teljes időkorlát** vagy **Sorban állási időkorlát** |
| **A másolat is gyenge minőségű volt** | Újra: egy másik másolat lehet valódi                                        |
| **Elutasítottad a másolatot**         | **Újra** a csoportnál; a **Mind újra** kihagyja                             |

A **Teljes időkorlát** és a **Sorban állási időkorlát** a **Beállítások → Hangforrások → Minőség és egyeztetés finomhangolása** alatt van, a **Kerülendő formátumok** a **Beállítások → Letöltések és fájlok** alatt. A többi oknál (rossz dal vagy hossz a másolatban, a zenekuka nem fogadja be a dalt, egy fájlt nem sikerült kiírni) az oldal megmondja, mit tegyél.

## Ellenőrzésre vár

Az **Ellenőrzésre vár** alatt minden dalnál látszik, miért nem volt biztos a Downtify, és a talált másolat: minőség, méret, a megosztó felhasználó és az egyezés mértéke. Az **Elfogadás** szükség esetén letölti a másolatot, ellenőrzi, és lecseréli a dalt (a hangja alapján gyenge minőségű másolatot így is elutasítja). Az **Elutasítás** meghagyja a fájlodat, a dal pedig az **Elutasítottad a másolatot** okkal a **Nem sikerült feljavítani** alá kerül.

## Feljavítás visszavonása

A **Nemrég feljavítva** az utoljára lecserélt dalokat sorolja fel. Nyisd meg a **Kukát** (**Kuka megnyitása**), és állítsd vissza a régi fájlt; az új másolat mellé kerül vissza. Ha nem kell, töröld az új másolatot a Könyvtárból.

## API

| Metódus | Útvonal                                      | Leírás                                                                |
| ------- | -------------------------------------------- | --------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`               | Számlálók, okok, fut-e futás, az éjszakai kapcsoló                    |
| `GET`   | `/api/library/youtube-upgrade/files`         | Az egy állapotban lévő dalok (`?status=failed`, `review`, …)          |
| `POST`  | `/api/library/youtube-upgrade/start`         | Futás indítása (`409`, ha az slskd vagy a zenekuka ki van kapcsolva)  |
| `POST`  | `/api/library/youtube-upgrade/stop`          | Leállás az aktuális dal után                                          |
| `POST`  | `/api/library/youtube-upgrade/retry`         | Sikertelen dalok újrapróbálása (`{"reasons": [...]}` bizonyos okokra) |
| `POST`  | `/api/library/youtube-upgrade/review/accept` | Egy dal másolatának elfogadása (`{"file": ...}`)                      |
| `POST`  | `/api/library/youtube-upgrade/review/reject` | Egy dal másolatának elutasítása (`{"file": ...}`)                     |
| `PUT`   | `/api/library/youtube-upgrade/nightly`       | A **Folytatás minden éjjel** be- vagy kikapcsolása (`{"on": true}`)   |

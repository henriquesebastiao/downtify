---
icon: lucide/youtube
---

# YouTube-letöltések feljavítása

A YouTube és a YouTube Music nagyjából **128–160 kbps**-os hangot ad. A Downtify a választott formátumban menti, például MP3 320-ként, de a címke nem tudja visszaadni, ami a forrásban nem volt meg: a fájlon 320 kbps áll, a hang marad 128 körül. Valódi 320 kbps-os másolatok a Soulseekről (slskd) jönnek.

A **YouTube-letöltések feljavítása** megkeresi ezeket a dalokat, és mindegyiket **automatikusan** lecseréli egy valódi Soulseek-másolatra: nincs mit átnézni. Minden lecserélt fájl a [zenei kukába](music-trash.md) kerül, így visszacsinálhatod. Ha a Soulseeken nincs elég jó vagy biztos másolat, a dal egyszerűen YouTube-másolat marad, és az oldal megmondja, miért.

Csak adminok használhatják (lásd [Felhasználók és bejelentkezés](users.md#admins-and-users)). Kell hozzá az [slskd](slskd-navidrome.md) és a [zenekuka](music-trash.md).

## Megnyitás

Itt nyisd meg: **Karbantartás → YouTube-letöltések feljavítása**.

A szakasz megnyitása semmit sem olvas és nem ír. Semmi sem cserélődik, amíg meg nem nyomod az **Indítás** gombot (vagy be nem kapcsolod a **Folytatás minden éjjel** kapcsolót).

## Mit talál meg

- **A dalokat, amelyeket a Downtify a YouTube-ról vagy a YouTube Musicról töltött le.** A Downtify megjegyzi, honnan jött minden letöltés.
- **Régebbi, ismert forrás nélküli veszteséges dalokat** (amelyek még azelőtt jöttek, hogy a Downtify ezt feljegyezte volna). Mindegyiket **egyszer** ellenőrzi: hol érnek véget a magas frekvenciái, és hogyan készült. Egy YouTube-átalakítás vagy egy 16 kHz körüli levágás elárulja a gyenge minőségű forrást, bármit is mond a címke. Ehhez FFmpeg kell a szerveren; nélküle csak az ismert YouTube-forrású dalok javulnak fel.

A Soulseekről, Deemixből vagy zenei mappából jött dalokhoz nem nyúl, ahogy a veszteségmentes (FLAC) fájlokhoz sem. Az a dal, amelynek a hangja már jó, a **Már jó** alatt jelenik meg, és többé nem ellenőrzi.

## Hogyan javul fel egy dal

Minden dalhoz a Downtify ugyanúgy keres a Soulseeken, mint az [Alacsony bitráta jelentés](low-bitrate-report.md), és csak olyan másolatot fogad el, amely **jobb a dal valódi minőségénél** (YouTube-os dalnál kb. 128 kbps): először 320 kbps-os MP3-at, aztán 256 kbps vagy afölöttit, aztán más veszteséges formátumot 256 kbps-tól. Veszteségmentes másolatot nem használ, a **Kerülendő formátumok** ([Letöltési beállítások](download-settings.md)) között szereplő formátumot pedig soha.

Ha az egyezés egyértelmű, a Downtify letölti a másolatot, és ellenőrzi: olvasható hang, a jó dal, nagyjából ugyanaz a hossz, tényleg jobb a dalodnál, és **a saját hangja sem árulhatja el, hogy ez is gyenge minőségű**. A megfelelt másolat pontosan úgy cseréli le a dalt, mint a **Csere** az Alacsony bitráta jelentésben: ugyanazok a címkék, borító és dalszöveg, minden lejátszási lista, kedvelés és értékelés átkerül rá, a régi fájl pedig annak az adminnak a zenekukájába kerül, aki megnyomta az **Indítás** gombot.

Az a másolat is felhasználásra kerül, amelynek hangját sem egyik, sem másik irányba nem lehet megítélni: minden más ellenőrzésen már átment. Ha csak pontatlan egyezések vannak (például előadó nélküli fájlnév, ami más változat is lehet), semmi sem töltődik le, és a dal YouTube-másolat marad, a **Csak gyenge egyezések** alatt.

A Downtify kíméli az slskd-t: egyszerre egy dal, fél perc két dal között, és nincs feljavítás, amíg a saját letöltéseid futnak vagy várnak a [letöltési sorban](download-queue.md). A szüneteltetett letöltési sor is visszatartja, akkor is, ha üres: az oldal ilyenkor ezt írja: **Várakozik: a letöltési sorod szüneteltetve van**, egy gombbal a sorhoz. Ha a [Helyek a karbantartásnak](download-settings.md#slots-for-maintenance) be van kapcsolva, ennyi dalon dolgozik egyszerre saját helyeken, és nem vár tovább a letöltéseidre (a szüneteltetett sor továbbra is megállítja).

[Fókusz módban](maintenance.md#focus-mode) a saját letöltéseid várnak, és a feljavítás minden letöltési helyet megkap. Előbb befejezi az éppen soron lévő dalt. Soha nem dolgozik egyszerre több dalon, mint amennyit az slskd elfogad: helytípusonként 8 ([Párhuzamos letöltések](download-settings.md#parallel-downloads) és [Helyek a karbantartásnak](download-settings.md#slots-for-maintenance)), tehát legfeljebb 16.

## Futtatás

- Az **Indítás** a háttérben elindít egy futást. Elhagyhatod az oldalt; a futás folytatódik, és újraindítás után magától újra elindul.
- A **Leállítás** azonnal leáll: a még töltődő dal letöltése megszakad, és a dal a következő futásra vár (a már letöltött példány azért a helyére kerül).
- A **Folytatás minden éjjel** minden éjjel 3:00-kor (szerveridő szerint) a hátralévő dalok közül legfeljebb 200-at dolgoz fel. Alapból ki van kapcsolva.

Futás közben az oldal mutatja az éppen feldolgozott dalt (vagy azt, hogy **Vár, amíg a letöltéseid befejeződnek**), és első alkalommal azt, hány ismert forrás nélküli dalt ellenőrzött már. A számlálók mutatják, hány dal lett **Megtalálva**, és hány **Várakozik**, lett **Feljavítva** vagy **YouTube-másolat maradt**.

A **Sor** oldal is mutatja a futást: **YouTube-letöltések feljavítása folyamatban**, hány dal van még hátra, az éppen feldolgozott dal és egy hivatkozás erre az oldalra. Ha épp nem fut, de a **Folytatás minden éjjel** be van kapcsolva, egy visszafogott sor jelzi, hogy minden éjjel 3:00-kor fut.

Ha az slskd nem válaszol, vagy kiesik a Soulseek-hálózatból, a futás leáll, és ezt jelzi; az aktuális dal legközelebb újra sorra kerül. [Csak könyvtár módban](library-only.md) semmi sem fut.

## YouTube-másolatként maradt dalok

A **YouTube-másolat maradt** ok szerint csoportosítja azokat a dalokat, amelyekhez a Soulseeken nem volt jó vagy biztos másolat. Pontosan olyanok maradnak, amilyenek voltak. Minden ok megmondja, mi segíthet, a **Dalok mutatása** pedig felsorolja őket (okonként az első 1000-et). Azoknál az okoknál, amelyek azt jelentik, hogy nem találtak vagy nem fogadtak el másolatot, minden dal sora megmondja, mikor próbálták és milyen beállításokkal, az **A mostanitól eltérő beállítások** jelzés pedig azokat a dalokat jelöli, amelyeket azóta megváltozott beállításokkal próbáltak. Ezeket a dalokat soha nem próbálja újra magától, sem a következő futáskor, sem éjjel, sem a beállítások változásakor: nyomd meg az **Újra** gombot egy csoportnál, a **Mind újra** gombot, vagy indíts egy [újraellenőrzést](#rechecking), ha újra keresnél.

| Ok                                    | Mi segíthet                                                                                                                                                                         |
| ------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Senki sem osztotta meg**            | Később újra; a hosszabb **Normál keresés** időkorlát több időt ad a keresésnek                                                                                                              |
| **Egy másolat sem egyezett**          | A dal címkéinek ellenőrzése; ezen egy beállítás sem változtat; a más változatokat (mix, edit, live, remix…) szándékosan kihagyja, hogy rossz változat soha ne cserélje le a dalodat |
| **Csak gyenge egyezések**             | Később újra: talán jobban elnevezett másolat kerül elő                                                                                                                              |
| **Az egyezés nem elég közeli**        | Később újra; ezen egy beállítás sem változtat                                                                                                                                       |
| **Nincs elég jó másolat**             | Kevesebb **Kerülendő formátum**                                                                                                                                                     |
| **Nincs a tiédnél jobb másolat**      | Semmi: a **Mind újra** kihagyja                                                                                                                                                     |
| **A keresés nem működött**            | Újra; hosszabb **Normál keresés** időkorlát                                                                                                                                                 |
| **Nincs cím vagy előadó**             | Add hozzá a fájlhoz; a **Mind újra** kihagyja                                                                                                                                       |
| **A letöltés nem fejeződött be**      | Később újra; hosszabb **Normál keresés** időkorlát vagy **Sorban állási időkorlát**                                                                                                         |
| **A másolat is gyenge minőségű volt** | Újra: egy másik másolat lehet valódi                                                                                                                                                |

A **Normál keresés** időkorlátja és a **Sorban állási időkorlát** a **Beállítások → Letöltések és fájlok → slskd minőség** alatt van, a **Kerülendő formátumok** a **Beállítások → Letöltések és fájlok** alatt. A többi oknál (rossz dal vagy hossz a másolatban, a zenekuka nem fogadja be a dalt, egy fájlt nem sikerült kiírni) az oldal megmondja, mit tegyél.

## Újraellenőrzés

Ha a Soulseeken nem volt elég jó másolat, a Downtify megjegyzi, **mikor** nézte, és **milyen beállításokkal** ítélt: az engedélyezett formátumokat (MP3, M4A, OGG és Opus, a **Kerülendő formátumok** nélkül), a hossz-tűréseket és a feladat fix, 256 kbps-os minimumát. A **Dalok mutatása** ezt minden dal során mutatja. Azok a dalok, amelyeket azelőtt próbált ki, hogy a Downtify elmentette volna a beállításokat, csak a dátumot mutatják.

A **slskd-másolat nélküli dalok újraellenőrzése** újra keresi ezeket a dalokat a Soulseeken, a jelenlegi beállításaiddal. Azokat az okokat fedi le, amelyek azt jelentik, hogy nem találtak vagy nem fogadtak el másolatot: **Senki sem osztotta meg**, **Egy másolat sem egyezett**, **Csak gyenge egyezések**, **Az egyezés nem elég közeli**, **Nincs elég jó másolat**, **Nincs a tiédnél jobb másolat**, **A másolat is gyenge minőségű volt**, **Rossz dal a másolatban**, **Eltérő hossz** és **Olvashatatlan hang**. A sikertelen keresések és letöltések, a hiányzó címkék és az írási hibák az **Újra** gombnál maradnak.

- Válaszd a **Mind**, a **Egy dátum előtt kipróbáltak** (az adott nap eleje, ahol vagy) vagy a **A mostanitól eltérő beállításokkal kipróbáltak** lehetőséget. A gomb megmondja, hány dalról van szó, például **12 dal újraellenőrzése**. Azok a dalok, amelyeket azelőtt próbált ki, hogy a Downtify elmentette volna a beállításokat, nincsenek a harmadik választásban; az oldal megmondja, hányan vannak.
- Semmit nem ellenőriz újra, amíg meg nem nyomod a gombot: sem a beállítások módosítása után, sem éjjel, sem frissítés után.
- Az újraellenőrzés a [Karbantartás](maintenance.md) sorának feladata: megvárja a sorát, mint a többi, és egyszerre csak egy vár (az új választás felülírja a várakozót). Szüksége van az slskd-re és a zenekukára, akárcsak a **Indítás** gombnak. A **Leállítás** úgy működik, mint egy futásnál.
- Csak azokat a dalokat próbálja, amelyeket a választásod a gomb megnyomásakor kijelölt. Soha nem veszi el a várakozó dalokat, és soha nem keres újakat. Újraindítás után a megmaradt dalokkal folytatja; a **Leállítás** után a többi úgy marad, ahogy volt, amíg újra nem ellenőrzöd.
- A jobb másolat úgy váltja le a dalt, mint egy szokásos futásnál: a régi fájl a [zenekuka](music-trash.md)ba kerül. Itt ennyi számít: a **Kerülendő formátumok** és a hossz-tűrések. Ez a feladat mindig legalább 256 kbps-t kíván, bármit mond az slskd minimális bitrátája.

## Feljavítás visszavonása

A **Nemrég feljavítva** az utoljára lecserélt dalokat sorolja fel. Nyisd meg a **Kukát** (**Kuka megnyitása**), és állítsd vissza a régi fájlt; az új másolat mellé kerül vissza. Ha nem kell, töröld az új másolatot a Könyvtárból.

## API

| Metódus | Útvonal                                | Leírás                                                                          |
| ------- | -------------------------------------- | ------------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`         | Számlálók, okok, fut-e futás, az éjszakai kapcsoló                              |
| `GET`   | `/api/library/youtube-upgrade/files`   | Az egy állapotban lévő dalok (`?status=failed`, `upgraded`, … és `&reason=`)    |
| `POST`  | `/api/library/youtube-upgrade/start`   | Futás indítása (`409`, ha az slskd vagy a zenekuka ki van kapcsolva)            |
| `POST`  | `/api/library/youtube-upgrade/stop`    | Azonnali leállás (a töltődő dal vár)                                            |
| `POST`  | `/api/library/youtube-upgrade/retry`   | Sikertelen dalok újrapróbálása (`{"reasons": [...]}` bizonyos okokra)           |
| `GET`   | `/api/library/youtube-upgrade/recheck` | Hány dalt próbálna egy újraellenőrzés (`?which=all`, `before` vagy `different`) |
| `POST`  | `/api/library/youtube-upgrade/recheck` | Újraellenőrzés indítása (`{"which": "all"}`; `409`, ha egy dal sem felel meg)   |
| `PUT`   | `/api/library/youtube-upgrade/nightly` | A **Folytatás minden éjjel** be- vagy kikapcsolása (`{"on": true}`)             |

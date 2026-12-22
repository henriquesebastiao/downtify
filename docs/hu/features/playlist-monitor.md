---
icon: lucide/eye
---

# Lejátszási lista figyelő

A Lejátszási lista figyelő a kedvenc Spotify-, nyilvános Deezer- és YouTube Music-lejátszási listáidat — és az általad követett előadókat — figyeli, és automatikusan letölti az új számokat és az új kiadványokat, ahogy megjelennek, anélkül hogy bármit tenned kellene.

Kétféle figyelés van, mindegyik a Figyelő oldal saját fülén (**Lejátszási listák** és **Előadók**, a `/monitor/playlists` és `/monitor/artists` címen):

| Figyelés | Illeszd be | Letölti |
|-------|-------|-----------|
| **Lejátszási lista** | Egy Spotify-, nyilvános Deezer- vagy YouTube Music-lejátszásilista-URL | A lista minden számát, majd később minden hozzáadottat |
| **Előadó** | Egy Spotify-**előadó** URL-je, vagy egy YouTube Music-előadó URL-je | Az előadó teljes diszkográfiáját, majd minden új kiadványt |

Minden figyelés a neve alatt megmutatja a követett hivatkozást, és egy **Spotify**, **Deezer** vagy **YouTube Music** jelvényt arról a szolgáltatásról, amelyből hozzáadták.

Lásd: [Előadófigyelés](#artist-watch), hogyan működnek az előadófigyelések.

A figyelések azoké, akik létrehozták őket: minden fiók a saját lejátszási listáit és előadóit követi (ugyanaz az URL kétszer figyelve kétszer fut le), és egy átfésülés a letöltéseit a figyelés tulajdonosának tulajdonítja. Egy admin minden figyelést lát.

## Hogyan működik

A Downtify egy háttérfeladatot futtat 60 másodpercenként. Minden átfésüléskor ellenőrzi, hogy minden engedélyezett figyelés esedékes-e vizsgálatra (a beállított intervalluma alapján). Amikor egy *lejátszási lista* esedékes, a Downtify:

1. Lekéri a teljes számlistát a Spotifyról, a Deezerről vagy a YouTube Musicról
2. Összeveti a már letöltött számok halmazával
3. Letölti az új számokat ugyanazzal a folyamattal, mint egy kézi letöltést
4. Frissíti a lejátszási lista M3U-fájlját (ha az M3U-generálás be van kapcsolva)

Az első ellenőrzés, amely a figyelés hozzáadásakor azonnal elindul, letölt mindent, ami már a listán van; a későbbiek csak a közben hozzáadottat töltik le. A „már letöltött” egy kis SQLite-adatbázisban (`downtify_monitor.db` a `/data` alatt; PostgreSQL-lel a PostgreSQL-adatbázisban) van nyilvántartva, nem a letöltési mappa vizsgálatával — így egy letöltött fájl áthelyezése a lemez máshová (a saját könyvtárszerkezetedbe, másik meghajtóra, bárhová) **nem** készteti a Downtifyt arra, hogy hiányzónak higgye, és a következő ellenőrzéskor újra letöltse.

Egy külön átfésülés óránként fut, és ellenőrzi, hogy minden letöltött szám fájlja még megvan-e. A valóban törölt fájlokat (szemben az áthelyezettekkel) ekkor elfelejti, így a szám újra letölthetővé válik — a figyelés következő ellenőrzésekor az óránkénti átfésülés után, nem azonnal.

Egy figyelést soha nem ellenőriz kétszer egyszerre. A figyelés hozzáadása azonnal elindítja az első ellenőrzését; ha az még tölt, amikor a következő ütemezett átfésülés eljön, az átfésülés kihagyja a figyelést ahelyett, hogy ugyanazon számok második, átfedő letöltését indítaná.

## Lejátszási lista hozzáadása

1. Nyisd meg a **Figyelő** oldalt az oldalsávról (telefonon: **Továbbiak → Figyelő**), és maradj a **Lejátszási listák** fülön
2. Illessz be egy lejátszásilista-URL-t:
    - Spotify: `https://open.spotify.com/playlist/…`
    - Nyilvános Deezer-lista: `https://www.deezer.com/playlist/…` (a nyelvi előtagos hivatkozások is működnek)
    - YouTube Music: `https://music.youtube.com/playlist?list=…` (a `www.youtube.com/playlist?list=…` hivatkozás is működik)
3. Válassz ellenőrzési intervallumot (15 perctől havonta egyszerig)
4. Kattints a **Lista figyelése** gombra

Minden fülnek saját mezője van. Egy előadóhivatkozás beillesztése a Lejátszási listák fülre (vagy lejátszásilista-hivatkozásé az Előadókhoz) nem ad hozzá semmit: az oldal megmondja, milyen hivatkozás, és felajánlja, hogy áthelyezi a megfelelő fülre.

A figyelést egy lejátszási lista oldaláról is elindíthatod: illeszd be a hivatkozását a keresősávba, és használd az **Új számok figyelése** (vagy egy YouTube Music-előadónál az **Új kiadások figyelése**) lehetőséget. A Könyvtárban lévő letöltött lejátszási listák ugyanezt a műveletet kínálják a **⋯** menüjükben. Az így hozzáadott figyelések 6 órás intervallumot használnak — módosítsd a Figyelő oldalon.

## Deezer-lejátszási listák

A nyilvános Deezer-lejátszási listák ugyanúgy figyelhetők, mint a többi: illeszd be a linket a **Lejátszási listák** fülön, használd az **Új számok figyelése** gombot a lista oldalán, vagy válaszd az **Új számok figyelése** pontot egy lejátszásilista-kártya **⋯** menüjében a [Toplisták](charts.md) oldalon. Nem kell Deezer-fiók, és a lista minden száma lekérődik, bármilyen hosszú is. A számok a [hangforrásaidból](download-settings.md) töltődnek le, mint bármely más Deezer-link esetén, és a lista megkapja az M3U-fájlját, a borítóját és a könyvtárbeli bejegyzését, ahogy egy Spotify-lista is — a Könyvtár akkor is számon tartja, mely számok tartoznak hozzá, ha az M3U-fájlok ki vannak kapcsolva. Csak nyilvános listák figyelhetők, és egy Deezer-**előadó** linkje letölthető, de nem figyelhető.

## Neked készült Spotify-mixek

A Daily Mixeket, a Heti felfedezéseket, a Friss Radart, a hangulat-, műfaj-, évtized- és előadómixeket, a rádiókat és az On Repeatet a Spotify egyetlen hallgatónak állítja össze. A linkjük csak akkor nyitja meg az ő változatát, ha be van jelentkezve a Spotifyba. A Downtify fiók nélkül olvassa a Spotifyt (soha nem kéri a Spotify-bejelentkezésedet), így ezeknél a linkeknél azt a változatot kapja, amelyet a Spotify a be nem jelentkezett felhasználóknak mutat – gyakran teljesen más dalokkal. Egy ilyen mix figyelése ezeket a dalokat tölti le, nem a tieidet.

A Downtify az azonosítójuk alapján ismeri fel ezeket a listákat, és:

- figyelés előtt rákérdez (a **Figyelés mégis** a bejelentkezés nélküli változattal folytatja);
- megjegyzést mutat a link oldalán, a dalok fölött;
- az ilyen figyelést **Személyes mix** jelvénnyel jelöli a **Spotify** mellett a Monitor oldalon és a figyelés oldalán.

Ha a saját változatodat szeretnéd, másold a dalokat egy saját lejátszási listába a Spotifyon (jelöld ki mindet, **Hozzáadás lejátszási listához**), és azt figyeld: a saját készítésű lista mindenkinek ugyanaz. A szerkesztői listák, például a Today's Top Hits vagy a „This Is …”, szintén mindenkinek ugyanazok, ezeket nem jelöli.

Vagy hagyd, hogy a [Spotify-kísérő](spotify-companion.md) a saját változatodat olvassa: egy választható böngészőbővítmény, amely ott fut, ahol be vagy jelentkezve a Spotifyba, így a Spotify-bejelentkezésed sosem jut el a Downtifyhoz.

### Privát Spotify-lejátszási listák

A Spotify a privát lejátszási listát csak a bejelentkezett, arra jogosult embereknek mutatja; kijelentkezve a linkje olyan, mint egy törölt listáé. A Downtify ezt jelzi, ha ilyet illesztesz be vagy figyelsz. Tedd nyilvánossá a listát a Spotifyban (**…** → **Nyilvánossá tétel**), vagy kapcsold be a [Spotify-kísérőt](spotify-companion.md#private-playlists), amely egy olyan böngészőből olvassa, ahol be vagy jelentkezve.

Ha egy mixet már figyeltél, az **Aktivitás és számok** oldala (lásd [lent](#activity-and-storage-per-watch)) felsorolja, milyen dalokat hozott, így megtalálhatod és törölheted azokat, amelyek nem oda valók.

## YouTube Music-lejátszási listák

Használj YouTube Music-lejátszási listát olyan dalokhoz, amelyek nincsenek a Spotifyon: remixek, élő szettek, feldolgozások, promóciós csatornák feltöltései. Minden szám **a lejátszási listában lévő pontos videóról** töltődik le. A Downtify nem keresi meg újra, így azt kapod, amit a listához adtál.

- **Minden szám lekérődik**, bármilyen hosszú is a lista. A törölt vagy privát videók kimaradnak.
- **A YouTube Music által szürkített dalok is letöltődnek.** Az átalakítók és importálók (Soundiiz, TuneMyMusic és hasonlók) által készített listák gyakran egyszerű YouTube-feltöltésekként sorolják fel a dalokat, amelyeket a YouTube Music elérhetetlennek mutat, és nem ad dalazonosítót. A Downtify a bejegyzés bélyegképéből találja meg a videót, és úgy tölti le, mint bármelyiket, így egy ilyen lista nem lesz üres. Egy valóban törölt vagy privátra állított videó nem tölthető le: ha a YouTube Music így jelöli, kimarad, ha pedig csak bélyegképet ad, a szám sikertelenként jelenik meg a sorban.
- **Az előadó és a cím a videó címéből jön.** Sok lejátszásilista-bejegyzés a feltöltő csatornának tulajdonított feltöltés (pl. `MrSuicideSheep`), a valódi jóváírás pedig a címben van, mint a `Bronze Whale - Patterns`. Minden olyan esetén, ami nem katalóguskiadvány, a Downtify az `Előadó - Cím` részt szétválasztja a fájlnévbe és a címkékbe. Elhagyja az olyan utótagokat is, mint az `(Official Video)` vagy a `[Lyrics]`. A kötőjel utáni, verziót megnevező rész (`Yellow - Live at Glastonbury`) a címben marad. A katalógusszámok (hivatalos hang, vagy bármi, ami albumhoz van sorolva) megtartják a YouTube Music saját előadóját és címét.
- **Nem minden `list=` hivatkozás lejátszási lista.** Egy album `OLAK5uy_…` hivatkozása továbbra is albumként töltődik le. Egy `watch?v=…&list=…` hivatkozás az az egy dal, amely éppen szólt. Egy rádiókeverék (`list=RD…`) nem rendelkezik rögzített számlistával, és nem figyelhető.

## Előadófigyelés

Ahelyett, hogy előadónként lejátszási listát építenél, illessz be egy előadóhivatkozást, és a Downtify követi a teljes katalógusát. Adj hozzá egyet a Figyelő oldal **Előadók** füléről — illeszd be az URL-t, válassz intervallumot, kattints az **Előadó figyelése** gombra. Az előadófigyelések számok száma helyett kiadványszámot mutatnak.

Elfogadott URL-ek:

- Egy Spotify-előadó URL (`https://open.spotify.com/artist/…`)
- Egy YouTube Music-előadó URL, csatorna szerint (`https://music.youtube.com/channel/UC…`) vagy handle szerint (`https://music.youtube.com/@HenriqueeJuliano`)

A handle a figyelés hozzáadásakor feloldódik az előadó csatornájára, így ugyanaz az előadó handle-lel és csatorna-URL-lel beillesztve egy figyelésként ismerődik fel. Az a handle, amely nem YouTube Music-előadóhoz tartozik, elutasításra kerül.

Minden átfésüléskor a Downtify felsorolja az előadó diszkográfiáját, összeveti a már feldolgozott kiadványokkal, és letölti minden új kiadvány minden számát. Egy állandósult állapotú átfésülés egyetlen kérésbe kerül — a számlistákat csak azokhoz a kiadványokhoz kéri le, amelyeket még nem látott.

::: info Miért a YouTube Musicból jön a diszkográfia
A Spotify nyilvános embedje megadja egy előadó nevét és a legnépszerűbb számainak előnézetét, de a diszkográfiáját **nem** — ennek olvasásához Spotify API-hitelesítő adatok kellenének, amelyeket a Downtify szándékosan nem használ. Így egy Spotify-előadóhivatkozás a nevére oldódik fel, és ugyanazzal az előadóval egyeztetődik a YouTube Musicon, ahonnan a hang is jön. Az előny: minden kiadvány, amelyet a Downtify lát, olyan, amelyet ténylegesen le is tud tölteni. A kompromisszum: a hivatkozás a pontosan ilyen nevű YouTube Music-előadót követi (a kis- és nagybetűktől és az írásjelektől eltekintve), több azonos nevű esetén a YouTube Music legjobb találatát. Gyakori névnél ellenőrizd, hogy a figyelés az az előadó-e, akit szántál, és ha nem, illeszd be közvetlenül a YouTube Music-előadó URL-jét. Egy Spotify-előadót, akinek pontos nevét egyetlen YouTube Music-előadó sem viseli, csak így lehet hozzáadni: a Downtify nem találgat.
:::

::: warning Az első átfésülés a teljes régi katalógust letölti
Egy előadó hozzáadása **minden** kiadványát sorba állítja, ami egy termékeny előadónál több száz album és kislemez is lehet. Állítsd be a **[Szünet a letöltések között](download-settings.md#delay-between-downloads)** értéket, mielőtt előadók egy kötegét hozzáadnád, különben nagy eséllyel lelassítanak — vagy kapcsold be az **Csak új kiadások** lehetőséget (lent), hogy a régi katalógust teljesen kihagyd.
:::

### A letöltendők kiválasztása

Az **Előadók** fülön a hivatkozásmező alatt (és egy figyelés **Szerkesztés** párbeszédablakában) két opció dönti el, mit tölt le egy előadófigyelés:

| Opció | Mit csinál |
|--------|--------------|
| **Letöltés: Albumok / Kislemezek / EP-k** | Csak a bejelölt fajták kiadványai töltődnek le. Mindhárom alapértelmezetten be van kapcsolva; legalább egynek bekapcsolva kell maradnia. A fajta a YouTube Music saját címkéje az egyes kiadványokhoz — az a kiadvány, amelyet nem címkéz, albumnak számít. |
| **Csak új kiadások** | Minden, amit az előadó a figyelés indulásakor már kiadott, kimarad; csak ami utána jelenik meg, töltődik le. Alapértelmezetten ki. |

Hogyan viselkednek, ha később módosítod őket:

- **Egy fajta bekapcsolása** letölti az adott fajta kiadványait a figyelés következő ellenőrzésekor — a régi katalógusát is, hacsak a **Csak új kiadások** be nincs kapcsolva (ekkor csak azokat, amelyek a figyelés indulása óta, vagy az opció bekapcsolása óta jelentek meg). A kikapcsolt fajta kiadványai soha nem kerülnek rögzítésre, így semmi nem vész el, ha egy fajtát egy időre kikapcsolsz.
- A **Csak új kiadások bekapcsolása** egy meglévő figyelésen mindent, ami addig megjelent, kihagyottként rögzít; a már letöltött kiadványok maradnak, ahogy vannak.
- **Kikapcsolása** a következő ellenőrzéskor letölti a kihagyott kiadványokat (a bejelölt fajtákból).
- Bármelyik opció mentése a **Szerkesztés** párbeszédablakban azonnal ellenőrzi a figyelést, ahelyett hogy a következő ütemezett ellenőrzésre várna.

A meglévő kiadványok „kihagyásához” egy sikeres pillantás kell az előadó diszkográfiájára: ha a YouTube Music üres listát ad vissza (ami gyakrabban fennakadás, mint olyan előadó, akinek semmije nincs kint), semmi nem rögzítődik, és a következő ellenőrzés újra próbálkozik, így egy rossz válasz soha nem tehet olyat, hogy a régi katalógus később töltődjön le. Egy **Csak új kiadások** figyelés másik előadóra irányítása ugyanígy kihagyja annak az előadónak a régi katalógusát.

A Figyelő listája a figyelés szűrőit a hivatkozása alatt mutatja, ha nem az alapértelmezettek (pl. **Albumok** · **Csak új**).

Egy kiadvány csak akkor kerül feldolgozottként rögzítésre, ha minden száma rendezett, így az átmeneti hibán elbukó számot a következő átfésülés újra megpróbálja, ahelyett hogy örökre kihagyná. A már letöltött számokat soha nem kéri le kétszer.

Az előadófigyelések nem generálnak M3U-fájlokat — a számok a [fájlszervezés](file-organization.md) beállításaid szerint kerülnek el, nem lejátszási listaként.

### Javasolt előadók

Az előadófigyelések listája alatt az **Előadók** fül követhető előadókat javasol, két listában:

| Lista | Kik vannak benne |
|-------|------------------|
| **A hallgatásaid alapján** | Az előadók, akiket a legtöbbet hallgatsz: a saját lejátszásaid, amelyeket a [Felfedezés](discover.md) számol. A friss lejátszások többet számítanak: egy lejátszás súlya 45 naponta a felére csökken, így egy tavaly sokat hallgatott előadó lejjebb kerül annál, akit most minden nap hallgatsz. |
| **A könyvtárad alapján** | Az előadók az általad látott könyvtárban, a legtöbb szám, majd album szerint. |

A már figyelt előadók (a szüneteltetett figyelések is) és az olyan válogatásnevek, mint a **Various Artists**, kimaradnak. Minden lista egyszerre 20 előadót mutat; a **Több megjelenítése** betölti a következőket. A listák csak a tieid, adminként is: egy másik fiók lejátszásai sosem jelennek meg. Egy előadó, akit egy admin elrejtett a felhasználók elől, kimarad a felhasználó listáiból, ahogy a Könyvtárából is.

A listák betöltése semmit sem keres. A **Követés** megkeresi a nevet a YouTube Musicon, ahol egy előadófigyelés az előadót követi:

- ha ott pontosan egy előadónak ez a neve, a figyelés azonnal létrejön, a fenti mezőben beállított intervallummal és **Letöltés** / **Csak új kiadások** beállításokkal;
- különben (névrokonok, vagy egyetlen előadónak sem pontosan ez a neve) egy ablak mutatja a talált YouTube Music-előadókat, mindegyiket a fotójával és a profiljára mutató linkkel. Válassz egyet az **Előadó követése** gombbal, vagy a **Link beillesztése** gombbal illeszd be magad az előadó linkjét a fenti mezőbe.

A javaslatok csak azt választják ki, melyik előadót figyeld: a számok továbbra is a szokásos módon, a [hangforrásaidból](download-settings.md) töltődnek le.

### Egy előadó oldaláról a Könyvtárban

Egy előadó oldalán a Könyvtárban (`/library/artist`) van egy **Előadó figyelése** gomb, így követhetsz egy előadót, akitől már van zenéd, anélkül hogy kikeresnéd a linkjét. Ugyanúgy keresi meg a nevet a YouTube Musicon, mint a fenti **Követés**:

- ha ott pontosan egy előadónak ez a neve, a figyelés azonnal létrejön. Naponta ellenőrződik, és be van kapcsolva a **Csak új kiadások**, hiszen a korábbi zenéi már megvannak a könyvtárban;
- különben (névrokonok, egyetlen előadónak sem pontosan ez a neve, vagy a keresés nem sikerült) egy ablak mutatja a talált YouTube Music-előadókat, mindegyiket a fotójával és a profiljára mutató linkkel, valamint egy mezőt egy Spotify- vagy YouTube Music-előadó linkjének. A fenti **Letöltés** és **Csak új kiadások** beállítások arra vonatkoznak, akit követsz.

Amint a szerver létrehozta a figyelést, a gomb a **Figyelő** oldalra mutató linkké válik, ahol az intervallumot és a beállításokat módosíthatod; ha a szerver elutasítja (például mert az előadót már figyeled), az az ablakban jelenik meg. [Csak könyvtár módban](library-only.md) és a **Various Artists** oldalon nem jelenik meg.

## Ellenőrzési intervallumok

| Címke | Perc | Legjobb ehhez |
|-------|---------|----------|
| 15 percenként | 15 | Gyakran frissülő lejátszási listák |
| 30 percenként | 30 | |
| Óránként | 60 (alapértelmezett) | A legtöbb lejátszási lista |
| 3 óránként | 180 | |
| 6 óránként | 360 | |
| 12 óránként | 720 | |
| Naponta | 1 440 | Lassan változó lejátszási listák |
| 3 naponta | 4 320 | |
| Hetente | 10 080 | Hetente frissülő lejátszási listák |
| 2 hetente | 20 160 | |
| Havonta | 43 200 | Archívum vagy ritkán frissülő lejátszási listák |

Egy meglévő lejátszási lista intervallumát bármikor módosíthatod a figyelőkártyáról, eltávolítás és újbóli hozzáadás nélkül. Vagy egyszerre sok figyelésnél: lásd [Sok figyelés módosítása egyszerre](#changing-many-watches-at-once).

## A figyelt lejátszási listák kezelése

Minden fül csak a saját fajta figyeléseit listázza. A lista felett:

- **Szűrés** — gépeld be egy név vagy a hivatkozás egy részét (pl. egy lejátszásilista-azonosítót) a lista szűkítéséhez
- **Mind / Szüneteltetett** — csak a szüneteltetett figyelések megjelenítése
- **Összes ellenőrzése most** — az aktuális fül minden aktív figyelésének ellenőrzése
- Egy sáv arról, hány szám érkezett a választott időszakban (**7 nap**, **30 nap** vagy **90 nap**), és az összes figyelésre nézve hány számot tartanak, mennyi helyet foglalnak (**A lemezen**) és hány van **Több figyelésben** — lásd [Aktivitás és tárhely figyelésenként](#activity-and-storage-per-watch)

Minden soron:

- **Aktív** kapcsoló — a figyelés szüneteltetése vagy folytatása eltávolítás nélkül
- **Ellenőrzések** — milyen gyakran ellenőrzik
- **Ellenőrzés most** (↻) — azonnali ellenőrzés, az ütemezésen kívül
- **Aktivitás** — az új számok a választott időszakban, a heti átlag, és hogy ez a tempó nő vagy csökken; kattints rá a figyelés saját oldalához
- **Tárhely** — a csak ebben a figyelésben lévő számok helye, és hogy hányat oszt meg más figyelésekkel
- **Szerkesztés** (✎) — a figyelés hivatkozásának, intervallumának és aktív állapotának megtekintése és módosítása (lásd: [Figyelés szerkesztése](#editing-a-watch))
- **⋯** — **Aktivitás és számok** (a figyelés saját oldala), szüneteltetés/folytatás, a hivatkozás másolása, az eredeti megnyitása, vagy **Figyelés leállítása** (a bejegyzés törlődik; a letöltött fájlok megmaradnak)

Az **Aktivitás** és a **Tárhely** ugyanolyan oszlop, mint a többi: az **Oszlopok** alatt elrejtheted vagy átméretezheted őket.

### Sok figyelés módosítása egyszerre

Kattints a lista feletti **Kijelölés** gombra, és minden sorban megjelenik egy jelölőnégyzet. Jelöld be a figyeléseket (**Shift**+kattintással két kattintás között mindet), vagy használd **Az összes látható kijelölése** lehetőséget, amely figyelembe veszi a keresést és a **Mind / Szüneteltetett** szűrőt. A lista feletti sáv egy módosítást alkalmaz minden bejelöltre:

- **Ellenőrzés módosítása erre…** — ugyanaz az időköz mindegyiknek
- **Szüneteltetés** / **Folytatás**
- **Ellenőrzés most** — az aktívakat azonnal ellenőrzi
- **Figyelés leállítása** — megerősítés után; a letöltött fájlok megmaradnak

A **Lejátszási listák** és az **Előadók** lapon ugyanígy működik. A bejelöltek a keresés módosításakor is bejelölve maradnak. A **Kész** (vagy az **Esc**) kilép a kijelölésből; lapváltáskor a kijelölés törlődik.

### Figyelés szerkesztése

Kattints egy figyelés nevére vagy a **Szerkesztés** gombjára. A párbeszédablak megmutatja a követett teljes hivatkozást a **Link másolása** és **Eredeti megnyitása** gombokkal, valamint hogy mikor adták hozzá a figyelést, mikor ellenőrizték utoljára, és hány száma vagy kiadványa van. Módosíthatod:

- **Hivatkozás** — ugyanolyan fajtájú hivatkozásnak kell lennie (lejátszási lista a lejátszásilista-figyeléshez, előadó az előadófigyeléshez):
    - Egy másik hivatkozás ugyanahhoz a lejátszási listához vagy előadóhoz (például más `?si=` megosztási kóddal, vagy a `www.youtube.com` helyett a YouTube Music hivatkozásával) csak a tárolt címet frissíti. Semmi más nem változik.
    - Egy **másik** lejátszási listára vagy előadóra mutató hivatkozás odairányítja a figyelést. A figyelés megtartja az intervallumát és az aktív állapotát, de átveszi az új nevet, és elölről kezdi: a letöltési vagy kiadványtörténete törlődik, és ha aktív, azonnal ellenőrzik. A könyvtáradban már meglévő számok nem töltődnek le újra, az előző cél fájljai pedig ott maradnak, ahol vannak.
    - Egy már figyelt dologra mutató hivatkozást elutasít.
- **Ellenőrzés ennyi időnként** és **Aktív**.

Ez hasznos a lecserélt „élő” lejátszási listáknál: nyisd meg a figyelést, hogy lásd, valójában melyik listát követi, és illeszd be az újat, ha megváltozott.

## Nem olvasható figyelések

Minden ellenőrzés a lejátszási lista számainak (vagy az előadó kiadásainak) beolvasásával kezdődik. Ha ez nem sikerül — a listát törölték vagy priváttá tették, a szolgáltatás megváltozott vagy nem válaszolt —, a figyelés nem kap új számokat, és ez eddig csak a naplóban látszott.

Mostantól három egymás utáni sikertelen ellenőrzés után:

- a figyelés piros **Nem olvasható** címkét mutat a Figyelő oldalon (vidd fölé az egeret az okért, az időpontért és a hibáért), az oldala pedig megmondja, miért;
- a **Nem olvasható** szűrő az **Összes** mellett csak ezeket a figyeléseket listázza;
- a **figyelések** [értesítés](notifications.md) egyszer jelzi.

Az ok a hibából levont legjobb tipp: _nem található — törölték vagy priváttá tették?_, _a szolgáltatás nem válaszolt_ vagy _a Spotify megváltoztatta a lejátszóját_. Az első ellenőrzés, amely újra be tudja olvasni, eltávolítja a címkét, „újra működik” üzenettel, ha a riasztás kiment. A számlálók a `<data>/watch_reads.json` fájlban vannak, így újraindítás után is megmaradnak; egy figyelés törlése elfelejti a számlálóját.

## Rendezés

A lista feletti **Rendezés** vezérlő az aktuális fület ez szerint rendezi:

| Mező | Megjegyzések |
|-------|-------|
| Hozzáadás dátuma | Alapértelmezett — legújabb elöl |
| Név | Betűrendben |
| Utolsó ellenőrzés | A legutóbb ellenőrzött elöl; a soha nem ellenőrzöttek legvégül |
| Ellenőrzési gyakoriság | A legritkább (leghosszabb intervallum) elöl |
| Számok / kiadványok száma | A legtöbb elöl |
| Legutóbbi aktivitás | Új számok a választott időszakban |
| Átlagos tempó | Új számok naponta az időszakban |
| Tárhely növekedése | Az időszak új számainak helye |
| Saját tárhely | Azoknak a számoknak a helye, amelyek más figyelésben nincsenek |
| Letöltött számok | A lemezen lévő számok, amelyeket maga a figyelés töltött le |
| Állapot          | A letöltött számok aránya                                   |
| Sikertelen számok | A legtöbb sikertelen szám elöl                              |

Mellette lévő gomb váltogat a növekvő és csökkenő sorrend között. A választás megjegyződik a böngészőben, és csak a listát változtatja — az ellenőrzési sorrendet és az ütemezést nem.

## Napi szinkronizálási idő választása

Alapértelmezetten egy naponta (vagy hetente / 2 hetente / havonta) ellenőrzött lejátszási lista abban az időpontban szinkronizál, amikor eredetileg hozzáadták vagy utoljára ellenőrizték — nincs garantált napszak. Hogy a napos vagy hosszabb szinkronizálásokat egy adott órához rögzítsd (pl. éjjel 3-kor fussanak, bármikor helyett), állítsd be a `DOWNTIFY_MONITOR_SYNC_TIME` környezeti változót a `TZ` mellett. A teljes referenciáért lásd: [Környezeti változók](../getting-started/environment-variables.md#playlist-monitor).

- Csak a teljes napos vagy hosszabb intervallumokat érinti — a rövidebbeket (15 perc – 12 óra) nem, mert egyetlen napi időponthoz rögzítésük megtörné a ritmusukat.
- A lejátszási lista hozzáadása utáni legelső ellenőrzés mindig azonnal fut, ettől a beállítástól függetlenül.

## Számonkénti metaadat-gazdagítás

A Spotify lejátszási lista embed bejegyzéseiből hiányzik a megjelenés éve, és a számonkénti albumborító helyett a lejátszási lista borítóját használják. A Downtify minden új számot külön újra lekér, hogy letöltés előtt megkapja a helyes borítót és évet — ha a számonkénti lekérés meghiúsul, a lejátszásilista-szintű adatokra esik vissza. A YouTube Music-lejátszási lista bejegyzései kihagyják ezt a lépést: mindegyik már hordozza a saját videója metaadatait.

## M3U-integráció

A lejátszási lista M3U-ja **minden szám befejezése után** újraíródik, így az átfésülés letöltése közben nő, ahelyett hogy csak akkor jelenne meg, ha minden kész. A lista az első számtól kezdve lejátszható, és egy lassú vagy elakadt letöltés a lista lejjebb soha nem tartja fel a már megérkezett számokat. Az átfésülés végén egy utolsó újraírás mindent újra feloldoz a fájlrendszerrel szemben.

A kézi lejátszásilista-/albumletöltések és a CSV-importok ugyanígy viselkednek. A részletekért lásd: [M3U-exportálás](m3u-export.md#when-it-is-written).

Ha a [Lejátszási lista borítójának mentése](playlist-cover-art.md) be van kapcsolva, a borító átfésülésenként egyszer töltődik le, amelynek van letöltendő száma — az első előtt, hogy a mappa úgy nézzen ki, mint a lista, miközben telik. Az az átfésülés, amely nem talál újat, nem kéri le újra.

## Ha egy lejátszási listát átneveznek a szolgáltatásában

Nevezz át egy figyelt lejátszási listát a Spotify-on, a YouTube Musicon vagy a Deezeren, és a következő ellenőrzés a Downtifyban is átnevezi. A név a számokkal együtt érkezik, így ez nem jár külön kéréssel.

- A figyelés, a Könyvtár lejátszási listája és az M3U-ja megkapja az új nevet. A borító az M3U-val együtt költözik, a rejtett számok, a megosztás és a kedvencek pedig megmaradnak.
- **A hangfájlok maradnak a helyükön.** A már letöltött számok a régi név mappájában maradnak, és az új M3U ott mutat rájuk, így semmi sem töltődik le újra. Az új számok az új név mappájába kerülnek.
- **A Navidrome követi.** A Downtify saját Navidrome-lejátszási listája megtartja az azonosítóját és megkapja az új nevet, így a lejátszók, amelyek kitűzték, továbbra is látják. Bekapcsolt M3U-importnál a régi M3U Navidrome-beli importja törlődik, az átnevezett M3U-t pedig a következő szkennelés importálja.

A régi név két esetben marad, és a napló megmondja, miért:

- Saját nevet adtál a lejátszási listának az **Átnevezés** gombbal a Könyvtárban. Ez a név a tiéd, és a forrás új neve nem írja felül.
- Egy másik lejátszási listának már ez az új neve. A kettő soha nem olvad össze.

## Mi történik a listát elhagyó dalokkal

Az élő lejátszási listák (a Spotify *Top 50*-e, a *Discover Weekly*, szerkesztőségi toplisták) hetente változnak. A Downtify a figyelést **új zene forrásaként** kezeli, soha nem olyasmiként, ami azt szabályozza, mit tartasz meg:

- **A letöltött hangfájlokat egy figyelés soha nem törli.** Sem akkor, ha egy szám elhagyja a listát, sem ha minden általad figyelt listát elhagy, sem ha maga a lista zsugorodik, sem ha a **Figyelés leállítása** gombot nyomod.
- **Csak a lejátszási lista követi a lejátszási listát.** Minden átfésüléskor az [M3U-fájl](m3u-export.md) újraíródik a lista aktuális számaiból, az aktuális sorrendben, így egy kiesett szám eltűnik az M3U-ból. A fájlja a mappában marad, és a könyvtáradban is, kereshetően és lejátszhatóan — a Navidrome-on, Jellyfinen vagy bármin keresztül is, ami ugyanarra a mappára mutat.
- **Az a szám, amely semmilyen listán nincs rajta, továbbra is szám.** Semmi nem söpör „árva” fájlok után.

Ettől egy toplista használható felfedezési feeddé válik: új dalok érkeznek automatikusan, és amit hátrahagynak, az könyvtáradként gyűlik.

```
Top 50 - USA        →  new song appears   →  Downtify downloads it
                    →  song drops out     →  M3U updated, file kept
```

Az egyetlen dolgok, amelyek hangot törölnek, azok, amelyeket kifejezetten kérsz: **Törlés** egy számon vagy kijelölésen a Könyvtárban, egy lejátszási lista törlése a Könyvtárból (ami törli a számait — előtte rákérdez), vagy a fájlok saját kezű eltávolítása a fájlrendszerből.

Ha egy nem kívánt számot ki akarsz venni a listából, és minden ellenőrzéskor kint akarod tartani, rejtsd el: lásd [Elrejtett számok a listákban](hidden-playlist-songs.md). A fájlja a könyvtáradban marad.

::: info Figyelés törlése vs. lejátszási lista törlése
A **Figyelés leállítása** (a figyelés ⋯ menüjében) csak a figyelést felejti el: a lemezen semmi nem változik. A **Törlés** egy lejátszási listán a **Könyvtár** oldalon a romboló — eltávolítja a lista számait, az M3U-ját és a katalógusbejegyzését.
:::

Ha egy fájl tényleg eltűnik — kivitted a letöltési mappából, vagy kézzel törölted —, egy óránkénti átfésülés észreveszi, és elfelejti a Downtify róla vezetett nyilvántartását, így egy még listázott szám figyelésének következő ellenőrzése újra letölti. Egy csak a letöltési mappán *belül áthelyezett* fájl továbbra is megtalálható, és nem töltődik le újra.

### A lekerült számok takarítása

Alapból minden megmarad. Ha egy figyelés folyton változó slágerlistát vagy mixet követ, takaríthat maga után. Nyisd meg a figyelés oldalát; **A listáról lekerülő számok** alatt három lehetőség van:

- **Megtartás**: soha semmi nem törlődik. Ez az alapértelmezett.
- **Takarítás, hacsak meg nem tartottam**: a megadott számú hét után (**Hetek a takarításig**, alapból 4) a fájl a [zenei kukába](music-trash.md) kerül, hacsak nem kedvelted, csillagoztad vagy értékelted a számot, vagy nem hallgattad meg legalább 3-szor.
- **Takarítás, hacsak meg nem hallgattam**: ugyanaz, de egyetlen meghallgatás is elég a megtartásához.

Egy szám mindig marad, ha nem ez a figyelés töltötte le, vagy ha más lista, figyelés vagy fiók is tartalmazza. Az **Előnézet** megmutatja, mi történne a már lekerült számokkal, és semmit sem változtat.

- Ehhez a [zenei kukának](music-trash.md) bekapcsolva kell lennie, és a figyelésnek adminhoz kell tartoznia. A kukába tett számok 30 napig visszaállíthatók, utána törlődnek. A kukába tett szám addig nem töltődik le újra, amíg nem engedélyezed.
- A [meglévő zenemappáid](external-library.md) számaihoz soha nem nyúl.
- Semmi nem kerül a kukába, amíg a figyelés szünetel, az utolsó olvasása sikertelen volt vagy csak a lista egy részét adta, vagy két hete nem volt ellenőrizve.
- A Navidrome lejátszásai, csillagai és értékelései is számítanak, ha a [Navidrome](slskd-navidrome.md) be van állítva. A csak Navidrome-ban létrehozott listákat nem látja: csillagozd ott a számot, hogy megmaradjon.
- Kis lépésekben halad, óránként és figyelésenként legfeljebb 50 számmal.

## Tárolás

A figyelő állapota egy SQLite-adatbázisban van a `/data/downtify_monitor.db` helyen, ez az alapértelmezett backend. PostgreSQL-lel ([Adatbázis](../database.md)) ugyanezek a rekordok a PostgreSQL-adatbázisban vannak. Az adatbázis rögzíti:

- Minden figyelést (fajta, Spotify- vagy YouTube Music-lejátszásilista-azonosító vagy YouTube Music-csatornaazonosító, név, URL, intervallum, engedélyezett állapot, utolsó ellenőrzés ideje). Hogy egy figyelés Spotify vagy YouTube Music, azt a tárolt URL-jéből olvassa ki, így nem kell külön oszlop.
- Minden sikeresen letöltött számot figyelésenként, a lemezen lévő fájlnévvel együtt
- Az előadófigyeléseknél a már feldolgozott kiadványokat, hogy egy átfésülés csak a valóban újakhoz kérjen le számlistákat — beleértve azokat is, amelyeket a **Csak új kiadások** kihagyott, ekként megjelölve, hogy a kikapcsolása visszahozhassa őket — plusz a figyelés kiadványfajtáit és hogy csak új kiadásokra szól-e
- Minden szám, amelyet egy figyelés hozzáadott (`watch_events`): mikor, a fájl, melyik hangszolgáltató szerezte be, a figyelés letöltötte-e vagy már a könyvtárban találta, és az első ellenőrzésével jött-e. Ezek a sorok megőrzik a figyelés azonosítóját, nevét és tulajdonosát, ahogy akkor voltak, és túlélik a figyelést: leállítása vagy átirányítása után is megmaradnak, így a számai továbbra is megmondják, honnan jöttek
- Azok a számok, amelyeket egy figyelés továbbra sem tud letölteni (`watch_failures`), amíg az egyik sikerül, kikerül a listából, vagy a figyelést átirányítják

Az Előadófigyelés előtt létrehozott adatbázisok indításkor automatikusan migrálódnak; a meglévő sorok lejátszásilista-figyelésként működnek tovább. A fenti előzmény előtt rögzített számok az első indításkor egyszer bekerülnek ide ismeretlen eredménnyel (**A rögzítés előtt**) — a figyelés első napjáról származók az első ellenőrzéséhez számítanak.

## Letöltési állapot

A Monitor oldal minden lapja egy gyűrűvel kezdődik, amely megmutatja, hol tartanak együtt a figyelései, és minden figyelésnek van egy kisebb gyűrűje az **Állapot** oszlopban:

- **Zöld — Letöltve**: a figyelés által kért számok, amelyek megvannak a könyvtáradban
- **Sárga — Hátravan**: még nem próbált számok, amelyek a sorukra várnak
- **Piros — Sikertelen**: számok, amelyek egyik forrásban sem voltak meg a próbálkozáskor (nem működött a YouTube, nem volt fent a Soulseeken…). A figyelés később magától újra próbálkozik; a piros szám a sor **Még hiányzik** listáját nyitja meg, ahol most is újrapróbálhatod őket

A százalék lefelé kerekít, így a **100%** azt jelenti, hogy semmi sincs hátra. Előadó figyelésénél a letöltött kiadványok (a típusai és fajtái, valamint a bekapcsolt kiadványok) már megjelent számai számítanak: egy bejelentett kiadvány a megjelenése napjától számít, a figyelés előtt már meglévő számaid pedig letöltöttnek számítanak. Egy kiadvány, amelynek a számlistáját még nem olvastuk be, nem számolható; a gyűrű megmondja, hány ilyen van, és a végösszeg még nőhet — a **Keresett** lapon az **Összes előadó ellenőrzése** letöltés nélkül beolvassa őket. Lejátszási listánál a legutóbbi ellenőrzéskori számai számítanak.

**Többször letöltött számok** (sárga ↻ egy figyelés mellett) azokat a számokat számolja, amelyeket egy figyelés újra letöltött ahelyett, hogy megtalálta volna a könyvtárban. Néhány normális (egy törölt és újra letöltött fájl); ha egy figyelésnél sok van, az arra utal, hogy ugyanazokat a számokat tölti le újra és újra.

A **Sikertelen számok** szűrő csak a sikertelen számokkal rendelkező figyeléseket mutatja, a **Rendezés** pedig **Állapot** vagy **Sikertelen számok** szerint is rendezhet. A gyűrűk kétpercenként frissülnek, amíg az oldal nyitva van.

## Aktivitás és tárhely figyelésenként

A figyelő oldala és minden figyelés saját oldala (**Aktivitás és számok** a figyelés **⋯** menüjében, vagy kattintás az **Aktivitás** oszlopára) megmutatja, mely figyelések növelik a könyvtáradat — hasznos sok figyelés esetén, vagy ha ki akarod deríteni, miért hozott egy generált mix váratlan számokat.

**Mi számít aktivitásnak.** Csak azok a számok számítanak, amelyeket egy figyelés ténylegesen hozzáadott: amelyeket letöltött. Azok, amelyeket már a könyvtáradban talált (egy másik figyelés vagy a saját letöltésed már tartalmazta), külön számítanak **Már a könyvtárban** néven, ahogy az első ellenőrzés hozama is, amikor letölt mindent, ami a listán már rajta volt. Így egy statikus lista tétlennek látszik, még ha az első ellenőrzése 300 számot töltött is le, egy hetente 15 számot hozzáadó mix pedig heti 15-öt mutat. Az előzmény vezetése előtt rögzített számok hozzáadottnak számítanak, és az oldal megmondja, hány ilyen van.

A választott időszakban (7, 30 vagy 90 nap, a böngésző megjegyzi) egy figyelés ezt mutatja:

| Szám | Mi ez |
|--------|------------|
| Új számok | Az időszakban hozzáadott számok |
| Naponta / Hetente / Havonta | Az átlagos tempó az időszakban — vagy a figyelés kezdete óta, ha az későbbi |
| Trend | A tempó nő (**Mostanában többet ad hozzá**), csökken (**Mostanában kevesebbet ad hozzá**) vagy egyenletes, a napi (7 nap) vagy heti (30 és 90 nap) új számok alapján; **Még túl új**, amíg háromnál kevesebb van belőlük az összevetéshez |
| Tárhely növekedése | Az időszak új számainak helye, amelyek még a lemezen vannak |

**Tárhely.** Egy fájl egyszer tárolódik, akárhány figyelés tartalmazza, és a számok ezt mutatják: a **Csak ebben a figyelésben** azoknak a számoknak a helye, amelyek más figyelésben nincsenek (ennyi szabadulna fel, ha leállítanád a figyelést és törölnéd a számait), a **Közös** azok a számok, amelyek más figyelésekben is megvannak, a figyelő oldalának sávja pedig minden fájlt egyszer számol. Más fiókok figyelései beleszámítanak abba, hogy egy fájl közös-e, de név szerint nem jelennek meg.

Egy figyelés oldala ezeket is mutatja:

- **Számok a lemezen**, **Általa letöltve**, **Már a könyvtárban** és **Sikertelen** — hogyan kerültek oda a számai, és hány nem töltődik le újra meg újra (lejjebb felsorolva, a próbálkozások számával és az utolsó hibával)
- **Honnan jött a hanganyag** — YouTube Music, YouTube, Soulseek (slskd) vagy Deemix, a lemezen lévő számonként
- **Számok ebből a figyelésből** — minden szám, amit tartalmaz, a legújabbak elöl, azokkal együtt, amelyek azóta kikerültek a listából, szűrőkkel (**Elmúlt 30 nap** — vagy a választott időszak —, **Általa letöltve**, **Már a könyvtárban**, **A rögzítés előtt**). Jelölj ki számokat a lejátszáshoz, sorba állításhoz, listához adáshoz, ZIP-ként letöltéshez vagy törléshez — például hogy kitakarítsd, amit egy mix az elmúlt héten hozott
- **Megnyitás a könyvtárban** (a lista oldala, előadófigyelésnél az előadóé), **Eredeti megnyitása** és **Ellenőrzés most**

A figyelés azonosítója (`#12`) a neve mellett látszik, így ugyanannak a linknek két figyelése — például két fiók, amely ugyanazt a listát követi — megkülönböztethető.

### Egy előadó kiadványai

Egy előadó-figyelés oldala az előadó teljes katalógusát is mutatja a legutóbbi ellenőrzés szerint: minden kiadványt, amelyet a YouTube Music, a Deezer és a MusicBrainz listáz (ugyanaz az album két forrásból egyszer jelenik meg), albumok, mixtape-ek, EP-k, kislemezek, valamint élő, válogatás- és remixkiadványok szerint. Mindegyiknél látszik, mi van belőle a könyvtárban: **Teljes** a számok számával, **Részben**, **Letöltendő**, **A figyelés előtt jelent meg** (egy **Csak új kiadványok** figyelés kihagyta), **Nem figyelt** (olyan típus vagy fajta, amelyet a figyelés nem tölt le) vagy **Kikapcsolva**. A vendégszereplések és a bootlegek saját szűrőt kapnak, és soha nem töltődnek le.

A **Nézd meg, mi van meg** beolvassa minden kiadvány számlistáját, és összeveti a teljes könyvtárral úgy, ahogy az előadó-figyelés a dalokat párosítja (ugyanaz az előadó és cím, ugyanaz a hossz), bárki töltötte is le őket. Így egy album, amely már a figyelés előtt megvolt, **Teljes**-ként jelenik meg, a kiadvány melletti nyíl pedig kilistázza a számait, mindegyiket a könyvtáradban lévőként vagy hiányzóként jelölve. Semmi nem töltődik le. A háttérben fut, és nagy előadónál lassú, mert a MusicBrainz másodpercenként egy kérést enged. A számlisták megmaradnak, így egy későbbi ellenőrzés csak a még be nem olvasott kiadványokat olvassa; a rendes ellenőrzés is megőrzi az általa letöltött kiadványok számlistáit.

A **Hiányzók letöltése** ezután letölti a hiányzó dalokat minden olyan kiadványból, amelyet a figyelés letölt (bekapcsolt, vagy figyelt típusú és fajtájú), a már feldolgozottakból is, egy ellenőrzésként, amelyet a **sorban** követhetsz. Előtte rákérdez, a dalok számával. A könyvtáradban már meglévő dalok összekapcsolódnak, nem töltődnek le újra, a figyelés által nem letöltött kiadványokhoz pedig nem nyúl: egy kiadvány bevonásához előbb kapcsold be.

A kiadvány melletti kapcsoló felülírja a figyelést, mint a Lidarr albumonkénti figyelése. Bekapcsolva letölti akkor is, ha a típusát nem figyeled, vagy a figyelés kezdete előtt jelent meg, és azonnal indul egy ellenőrzés. Kikapcsolva többé nem tölti le. A könyvtárban már meglévő dalok mindkét esetben megmaradnak. A **MusicBrainzről töltsd le ezeket is** csak ennél az előadónál választja ki, mely, csak a MusicBrainz által megkülönböztetett kiadványfajták töltődjenek le: alapból a mixtape-ek és a filmzenék; az élő albumok, válogatások, remixek, DJ-mixek és demók bekapcsolva.

### Keresett

A Figyelő oldal **Keresett** lapja, a **Listák** és az **Előadók** mellett, egyetlen lista mindarról, amit az előadó-figyeléseid letöltenének, de a könyvtárban még nincs meg teljesen. Minden előadó-figyelésedhez (az admin mindenkiét látja) felsorolja azokat a kiadványokat, amelyeket a figyelés letölt (bekapcsolt, vagy figyelt típusú és fajtájú), és amelyek **Részben** vannak meg, vagy **Letöltendő** állapotúak, azzal, hány dala van meg belőlük a könyvtárban („meglévő / összes”). A szüneteltetett figyelések kimaradnak, ahogy az a kiadvány is, amelynek kikapcsolod a kapcsolóját. A kiadványok előadók szerint csoportosítva vannak, mindegyik csoportban a figyelés oldalára mutató hivatkozással és az adott előadó **Hiányzók letöltése** gombjával. Felül egy összegzés számolja a hiányzó dalokat és a kiadványokat, amelyekhez tartoznak, valamint hány kiadvány nincs még ellenőrizve. Egy keresőmező és egy típusszűrő szűkíti a listát.

A **Még nincs ellenőrizve** jelvényű kiadvány számlistáját még nem olvasták be (a **Nézd meg, mi van meg** olvassa be, lásd [Egy előadó kiadványai](#an-artists-releases)), így a mérete nem ismert: még ha a katalógus meg is ad egy darabszámot, lehet, hogy már megvan a könyvtáradban. Szám helyett a jelvényt mutatja, nem számít bele a hiányzó dalokba, az előadója pedig a lista feletti **Még nincs ellenőrizve** sorban szerepel (az első néhány név, utána „és még 85”). Az előadó **Hiányzók letöltése** gombja akkor érhető el, ha vannak ismerten hiányzó dalai vagy még nem ellenőrzött kiadványai.

Az **Összes előadó ellenőrzése** a **Nézd meg, mi van meg** műveletet futtatja az ilyen előadókon, egyszerre egyen, a háttérben. Nagy előadóknál lassú, mert a MusicBrainz másodpercenként egy kérést enged. A **Leállítás** az éppen soron lévő előadó beolvasását a következő kiadványánál fejezi be: ami beolvasódott, megmarad, egy későbbi **Összes előadó ellenőrzése** onnan folytatja.

Az **Az összes hiányzó letöltése** először rákérdez a dalok számával (és ha vannak még nem ellenőrzött kiadványok, jelzi, hogy ami azokból hiányzik, az még hozzájön: előbb az **Összes előadó ellenőrzése** pontos számot ad), majd minden előadó **Hiányzók letöltése** műveletét futtatja, egyszerre egy előadóét. A dalok a **sorban** töltődnek le. A **Leállítás** hagyja befejezni az éppen soron lévő előadót, aztán megáll.

A kettő közül egyszerre csak egy fut, és egy másik fiók futása a tiédet is blokkolja. A saját futásod előrehaladását látod (az admin bármelyikét), és csak könyvtár módban mindkettő le van tiltva. Az előrehaladás sora az éppen soron lévő előadót is számolja („Ellenőrzés: 1 / 87: Ace”), a **Leállítás** után pedig „Leállítás…” áll, amíg a futás véget nem ér.

## Honnan jött egy szám

A szám menüjében (bárhol a könyvtárban) a **Honnan jött** megmondja, melyik figyelés töltötte le először, mikor és melyik szolgáltatóval — **Első ellenőrzés**, ha az első ellenőrzéssel jött —, és felsorolja az összes figyelést, amely most tartalmazza, mindegyiket az azonosítójával, a tulajdonosával (adminnak), azzal, hogy mikor kapta meg a számot, és hogyan: **Letöltötte**, **Már a könyvtárban** vagy **A rögzítés előtt**. Ez egyetlen fájl: a számot megosztó figyelések mind ugyanarra a példányra mutatnak.

Innen az **Aktivitás és számok** a figyelés oldalát nyitja meg, a **Megnyitás a könyvtárban** pedig a listáját. A leállított vagy már más linket követő figyelés továbbra is az általa letöltött számok forrásaként jelenik meg. Az előzmény előtt rögzített számnál az első figyelés látszik, amely rögzítette, **Valószínűleg** jelöléssel. Egy szám, amelyet egyik figyelés sem töltött le (te töltötted le), ezt jelzi.

Egy felhasználó a saját figyeléseit név szerint látja; egy másik fiók figyelése által letöltött szám csak ennyit árul el, és hogy mikor.

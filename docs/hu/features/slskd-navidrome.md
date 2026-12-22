---
icon: lucide/share-2
---

# slskd és Navidrome

Két opcionális integráció saját üzemeltetésű könyvtárakhoz:

- **[slskd](https://github.com/slskd/slskd)** — tölts le számokat a Soulseek hálózatról a saját slskd szervereden keresztül, a YouTube Music és a YouTube melletti extra hangforrásként.
- **[Navidrome](https://www.navidrome.org/)** — tükrözd a letöltött lejátszási listákat a Navidrome-ba, hogy bármely Subsonic-kliensben megjelenjenek.

Mindkettő alapértelmezetten ki van kapcsolva, és a **Beállítások** között konfigurálható.

## Hangforrások és tartalék sorrend

A **Beállítások → Hangforrások** egy rendezett lista. Koppints egy forrásra a hozzáadásához vagy eltávolításához; ha egynél több van kijelölve, a nyilakkal rendezd át őket. Minden szám ebben a sorrendben próbálja a forrásokat, és az első olyannál áll meg, amely hangot ad:

| Forrás | Mit csinál |
|--------|-------------|
| **YouTube Music** | Az alapértelmezett. A YouTube Musicban keres, és a hagyományos YouTube-ra esik vissza, ha nincs elfogadható találat — lásd: [Hogyan működik](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Csak a hagyományos YouTube-on keres. |
| **SoundCloud** | Alapértelmezetten ki van kapcsolva. A SoundCloudon keres, és egy beillesztett SoundCloud link pontos számát tölti le — [SoundCloud](soundcloud.md). |
| **slskd** | A slskd-n keresztül keres a Soulseeken, és letölti a legjobban egyező fájlt. |

A slskd engedélyezése a lista elejére teszi. Ha a slskd lesz az egyetlen forrás, a YouTube Music és a YouTube akkor is ki lesz próbálva utána, így egy olyan szám is letöltődik, amelyet a slskd nem talál. A letöltési sor megmutatja, melyik forrás szolgálta ki az egyes számokat.

## slskd

### Beállítás

1. Futtasd a slskd-t, és hozz létre egy API-kulcsot a Downtifynak (lásd a slskd dokumentációját).
2. Csatold a slskd letöltési mappáját a Downtify konténerébe — ugyanazt a gazdagép-mappát, amelybe a slskd ír. Lásd: [Docker Compose → slskd-vel](../getting-started/docker-compose.md#with-slskd-soulseek).
3. A **Beállítások → slskd (Soulseek)** alatt engedélyezd a slskd-t, és töltsd ki:
    - **slskd URL** — pl. `http://slskd:5030`, ha a két konténer közös Docker-hálózaton van.
    - **API-kulcs**.
    - **Letöltési mappa** — az az útvonal *a Downtify konténerén belül*, ahová ez a mappa csatolva van (alapértelmezetten `/slskd`), nem a gazdagép útvonala.

A mentés hibaüzenettel elutasításra kerül, ha a slskd URL vagy API-kulcs nélkül van engedélyezve.

### A kapcsolat tesztelése

Nyomd meg a mezők alatti **Kapcsolat tesztelése** gombot, hogy mentés előtt ellenőrizd őket — azt használja, ami az űrlapba van írva, mentve vagy sem, és semmit nem változtat. Ezt jelzi:

| Eredmény | Mit jelent |
|--------|---------------|
| **Kapcsolódva a slskd 0.21.4-hez.** | A cím helyes, és az API-kulcsot elfogadták |
| **A slskd be van jelentkezve a Soulseekbe.** / **nincs bejelentkezve** | Hogy maga a slskd be van-e jelentkezve a Soulseek hálózatba. Ha nincs, a keresések semmit nem találnak, amíg be nem jelentkezik — figyelmeztetés, mert maguk a beállítások helyesek |
| **A Downtify olvasni tudja a `/slskd` mappát.** / **nem tudja olvasni** | Hogy a fenti letöltési mappa létezik-e *ebben* a konténerben, és olvasható-e. A figyelmeztetés szokásos oka egy nem csatolt mappa — lásd: [Beállítás](#setup) |
| **A slskd elutasította az API-kulcsot.** | A szerver válaszolt, de nem erre a kulcsra |
| **Nem érhető el … / nem válaszolt időben.** | Rossz cím vagy port, a szerver le van állva, vagy a Downtify konténerből nem érhető el |
| **Nem úgy néz ki, mint a slskd.** | Valami válaszolt, de nem a slskd — gyakran rossz port, vagy a címből hiányzó alapútvonal |
| **A HTTPS-tanúsítványban nem bíznak.** | Használj `http://`-t a saját hálózaton, vagy megbízható hatóságtól származó tanúsítványt; a Downtify nem hagyja ki a tanúsítvány-ellenőrzést |

Bármely mező szerkesztése törli az utolsó eredményt, mert az már nem azt írja le, ami az űrlapban van. A gomb le van tiltva, amíg a cím és a kulcs ki nincs töltve.

### Hogyan egyezik meg egy szám

A Downtify a szám címével és előadójával keres a slskd-ben, és a találatokat aszerint rangsorolja, mennyire illeszkedik a fájlnév és a hossz a számhoz. Hogy a találatok közül melyiket választhatja, és milyen sorrendben, azt a [minőségi létra](#the-quality-ladder) szabja meg. Minden lépésben legfeljebb a **Jelöltek próbálkozásai** szerinti számú fájlt próbálja (alapból 5), egymás után. Amikor egy átvitel befejeződik, a Downtify a megtartás előtt ellenőrzi a fájl címkéit és hosszát a számhoz képest. Az a fájl, amelynek a neve vagy mappája a dal egy másik változatát nevezi meg — mixet, editet, dubot, VIP-et, mashupot, demót, sessiont vagy akusztikus változatot, például `(Josh Harris Mix)` vagy `(Radio Edit)` —, kimarad, hacsak a szám saját címében, albumában vagy előadójában nincs benne ez a szó; az `(Original Mix)`, az `(Album Version)`, a remasterek és az olyan kiadásmappák, mint a `Hot Fuss (Deluxe Version)`, megmaradnak.

Ha nem akad semmi elfogadható, az átvitel nem fejeződik be a lépése időkorlátján belül, vagy a távoli peren előrehaladás nélkül tovább áll sorban, mint a **Sorban állási időkorlát**, a Downtify a következő hangforrásra lép.

Ha többen is ugyanolyan jó fájlt osztanak meg egy számból, a leggyorsabban feltöltő felhasználó következik először.

### Egész albumok egyszerre

Ha az slskd az első hangforrás, és egy [figyelt előadónak](playlist-monitor.md) van olyan kiadványa, amelyről legalább három szám hiányzik, a Downtify egyszer keres rá a Soulseeken az egész albumra. Kiválasztja azt a mappát, amelyben a legtöbb van belőle (a hiányzó számok legalább fele, a normál keresés sávjaiban), és onnan veszi a számokat. Így sokkal kevesebb keresés kell, és az album egy embertől érkezik egy tucatnyi helyett.

Minden fájl ugyanúgy ellenőrzésen megy át, mint máskor. Ami nincs a mappában vagy nem érkezik meg, az egy másik talált fájlból jön, vagy a Downtify külön keresi meg.

### A minőségi létra

A **Beállítások → Letöltések és fájlok → slskd minőség** dönti el, mely Soulseek-fájlokat választhatja az slskd. A fájlok szintekbe sorolódnak aszerint, hogyan szólnak. Minden szám azt jelenti: „úgy szól, mint az MP3 ezzel a bitrátával”; a többi formátumot beépített táblázat számolja át, így mindent MP3-ban szerkesztesz. A csoport mindig látszik, és az slskd bekapcsolásakor lép érvénybe.

| Szint | Úgy szól, mint az MP3 | Példák |
|-------|-----------------------|--------|
| **Veszteségmentes** | — | FLAC, WAV, AIFF, APE, WavPack és ALAC (500 kbps feletti `.m4a`) |
| **Magas** | 300 kbps-tól | MP3 320, AAC 320 |
| **Közepes** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (átlagosan kb. 245) |
| **Alacsony** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Gyenge** | 96–179 kbps | MP3 96–160 |
| **Szemét** | 96 kbps alatt | Minden ennél kisebb |
| **Ismeretlen** | nincs megadott bitráta | Fájlok, amelyek tulajdonosa nem oszt meg bitrátát |

A változó bitrátájú (VBR) fájl a szint legkisebb bitrátáját annak 85 %-ánál teljesíti, ezért az MP3 V0 Közepesnek számít. Az MP3, az M4A/AAC és az OGG Vorbis 1:1 arányban számít; az Opus 1,6-szoros (az Opus 160 úgy szól, mint az MP3 256). A **Szerkesztés formátumonként** gombbal láthatod és módosíthatod minden szint legkisebb bitrátáját az adott formátum saját kbps-értékében; az üres cella a szintlistát követi.

A lista a legjobb szinttől a legrosszabbig megy:

- Pipáld be a szintet az elfogadásához. A be nem pipált szint soha nem kerül használatra. A **Veszteségmentes**, a **Szemét** és az **Ismeretlen** alapból ki van kapcsolva.
- Két vonal osztja a listát, mindkettőt a nyilakkal mozgathatod. Az **Alaposabb keresés, mielőtt e vonal alá menne** felett van a **Normál keresés**: a legmagasabb bepipált szint a cél, a vonal feletti legalacsonyabb a minimum.
- A két vonal között van a **Végső megoldás**. Csak akkor jön, ha a normál keresés nem talált semmit, és bekapcsolt **Alaposabb keresés** esetén az alaposabb keresés után: a keresés újra lefut több megfogalmazással, és mindegyik ilyen keresés tovább tart és több választ fogad el.
- A **YouTube (következő forrás)** vonalnál a dal a [forrássorrend](#audio-sources-and-fallback-order) következő forrására megy. A vonal alatti szintek a **Tartalék**: csak akkor futnak, ha a későbbi források sem találják meg a dalt. A találat után elromló YouTube-letöltés nem tér vissza az slskd-hez.
- Ha az slskd az egyetlen forrás, a tartalék szintek egyszerűen a végső megoldás után jönnek.

A **Formátumok** lista az MP3-at, M4A-t, OGG-t, Opust és a veszteségmentes formátumokat tartalmazza. Pipáld be az elfogadottakat, és a nyilakkal állítsd be a sorrendjüket (legalább egy bepipálva marad): minden szinten belül a formátumokat ebben a sorrendben próbálja. Alapértelmezetten a szint van elöl, így a legjobb szint minden formátumát kipróbálja, mielőtt a következő szintre lépne. A **Kiindulópont** az egész létrát kitölti: **Veszteséges (ajánlott)** vagy **Előbb veszteségmentes** (a Veszteségmentes bepipálva, a FLAC az első); amint bármit módosítasz, **Egyéni** lesz. Az **Először a legnagyobb bitráta** egy szinten és formátumon belül a nagyobb bitrátát választja a legközelebbi fájlnév helyett.

Az alapértelmezett létra: Magas és Közepes, majd az **Alaposabb keresés** vonal, majd Alacsony, majd a **YouTube** vonal, majd Gyenge, a formátumok sorrendje MP3, M4A, OGG, Opus. A dalt Magas és Közepes szinten keresi. Ha nem jár sikerrel, az slskd alaposabban keres, és elfogadja az Alacsonyat. Ezután a dal a YouTube-hoz kerül, a Gyenge pedig csak akkor jön szóba, ha a YouTube sem találja meg.

Minden lépésnek saját időkorlátja van, hogy egy lassú normál keresés ne használja fel a későbbi lépések idejét:

| Lépés | Időkorlát |
|-------|-----------|
| **Normál keresés** | Alapból 10 perc, attól kezdve, hogy a dal letöltési helyet kap |
| **Alaposabb keresés + végső megoldás** | Alapból 5 perc |
| **Tartalék szintek** | Alapból 3 perc; a már megtalált eredményeket használja, új keresés nélkül |

A **Sorban állási időkorlát** és a **Jelöltek próbálkozásai** ugyanebben a csoportban van. Az a felhasználó, aki egy korábbi lépésben már sorban tartotta a dalt, a későbbi lépésekben kimarad.

::: info Hol van a YouTube a szinteken
A szintlista megjelöli, hogy **A YouTube legjobbja ≈ itt**, a Közepes és az Alacsony között.

- **Amit a YouTube letölt:** kb. 130–160 kbps-os Opus, ami nagyjából a Közepes és az Alacsony között szól.
- **„MP3 320”-ra alakítás után:** továbbra is Közepes/Alacsony, vagy kicsit rosszabb, és több helyet foglal.
- **Tehát:** egy Alacsony vagy gyengébb Soulseek-fájl nem szól jobban, mint a YouTube-os. Azért érdemes mégis elfogadni, mert sokkal valószínűbb, hogy a helyes dal. Tedd a YouTube-vonalat oda, ahol ez a csere már nem éri meg neked.
:::

::: warning A „Kerülendő formátumok” ráadásul érvényes
A **Beállítások → Letöltések és fájlok** alatti [Kerülendő formátumok](download-settings.md#formats-to-avoid) minden letöltésre vonatkozik, az slskd-ére is, a formátumlistán felül. A létrán bepipált, de ott felsorolt formátumot soha nem választja, és a sora ezt mutatja: **A Kerülendő formátumok között – az slskd kihagyja**. Ha minden bepipált formátum kerülendő, az slskd soha nem tud fájlt választani. Ha egy dal, aminek a Soulseeken kellene lennie, nem található, először ott nézd meg. A Sonos hangszórók egyáltalán nem tudnak Opus-fájlokat lejátszani; ha használsz ilyet, ott kerüld az Opust. Az az `.ogg` fájl, amelyről kiderül, hogy Opust tartalmaz, szintén kiesik, ha az Opus kerülendő.
:::

Ha az slskd megtalálta a dalt, de csak olyan szinteken, amelyeket nem pipáltál be, a [Miért nem az slskd töltötte le](download-queue.md#why-slskd-wasnt-used) panel megmondja, melyik szintet látta (például `found only Poor`), így tudod, melyik pipát kell módosítani.

**Frissítéskor.** A régi beállításaid (formátumprioritás, minimális bitrátek, szigorú formátumprioritás, **Csak a felsorolt formátumok** és a bitráta nélküli fájlokra vonatkozó szabály) a frissítéskor átalakulnak, így az slskd ugyanazokat a fájlokat fogadja el, mint korábban. Egy beállított maximális bitráta dönti el, hogy a **Veszteségmentes** kikapcsolva marad-e. A próbálkozás sorrendje változik: a legjobb minőségi szint jön előbb. Ha a **Szigorú formátumprioritás** be volt kapcsolva, az első formátum minden szintjét továbbra is a következő formátum előtt próbálja (a lista megjegyzést mutat), amíg ki nem választasz egy **Kiindulópontot**. Az új telepítés az alapértelmezett létrával indul.

### Ha az slskd nincs a Soulseek hálózaton

Az slskd weboldala működhet, miközben maga az slskd le van vágva a Soulseek hálózatról: a Soulseek szerver leállt, vagy az slskd lecsatlakozott, és nem tud újra bejelentkezni. Ilyenkor az slskd minden keresést elutasít, és minden szám a következő forrásból (YouTube Music, YouTube…) töltődne le helyette — egy hosszú sornál vagy egy adag új [előadófigyelésnél](playlist-monitor.md) ez több ezer szám.

Keresés előtt a Downtify megkérdezi az slskd-t, be van-e jelentkezve a Soulseekre. Ha nincs, a szám egyenesen a következő forráshoz kerül, a [Miért nem az slskd töltötte le](download-queue.md#why-slskd-wasnt-used) panel pedig **Az slskd nem volt a Soulseek hálózaton** okként számolja.

A **Letöltések szüneteltetése, ha az slskd nem működik** (Beállítások → Hangforrások → slskd, alapértelmezés `25`) megállítja ezt a sorozatot. Ennyi egymás utáni szám után, amelyet az slskd nem tudott keresni (nincs a hálózaton, nem érhető el, vagy elutasítja a kereséseket), a Downtify [szünetelteti a letöltési sort](download-queue.md#pausing-and-resuming), és szól az [értesítési](notifications.md) csatornáknak. Azok a számok, amelyeket az slskd keresett, de nem talált, nem számítanak, és minden szám, amelyre az slskd keres, újraindítja a számlálást.

Amíg a sor így szünetel, a Downtify percenként megkérdezi az slskd-t, és folytatja a sort, amint az slskd újra bejelentkezett, egy második üzenettel. Ha te magad nyomod meg a **Letöltések folytatása** (vagy **Letöltések szüneteltetése**) gombot, átveszed az irányítást: a Downtify nem vár tovább az slskd-re. Újraindítás után a sor szünetel, amíg nem folytatod. A `0` kikapcsolja.

### A keresések korlátozása

A Soulseek szerver körülbelül 30 percre kizárhatja a túl sokat kereső fiókot. Egy szám nyolc vagy több keresést is igényelhet, így sok új [figyelt előadó](playlist-monitor.md) egyszerre messze túllépheti azt, amit a szerver elfogad.

A **Keresések 220 másodpercenként** (Beállítások → Hangforrások → slskd, alapértelmezés: `34`) azt adja meg, hány keresést indít a Downtify ennyi idő alatt, az összes letöltésre, figyelésre és karbantartási feladatra együtt. A korláton felüli szám a **waiting to search** szöveget mutatja, amíg sorra nem kerül; nem megy tovább a következő forráshoz, és a várakozás nem számít bele az időkorlátjába. A nagy adagok így tovább tartanak. A `0` kikapcsolja a korlátot. A magában az slskd-ben vagy más, azt használó programban indított keresések nem számítanak bele: ha vannak ilyenek, csökkentse a számot.

### Fájlok helyben hagyása

Ha a **slskd-fájlok helyben hagyása** be van kapcsolva (alapértelmezés), a letöltött fájl a slskd mappájában marad: a Downtify ott helyben beleírja a metaadatokat, a borítót és a dalszöveget, és `slskd/…` útvonallal regisztrálja a könyvtárban. A Könyvtár, a lejátszó és az M3U-fájlok ezt az útvonalat használják, és a `/media/slskd/…` útvonalon szolgálódik ki.

Kapcsold ki, hogy a fájl helyette a többi letöltésed mellé másolódjon, a fájlnév-sablonod és a [fájlszervezés](file-organization.md) beállításai szerint.
Maga az átvitel az slskd mappában marad; a [Tárhely és használat](storage-usage.md#the-library-not-its-working-copies) ezeket a másolatokat a könyvtártól külön, *slskd munkapéldányokként* számolja, így látod, mennyi helyet foglalnak.

::: info
A slskd-fájlok megtartják az eredeti formátumukat — nem kódolódnak át a Beállításokban választott formátumra.
:::

## Navidrome

### Beállítás

1. Győződj meg róla, hogy a Navidrome zenemappája tartalmazza a Downtify letöltési mappáját (és a slskd mappáját, ha a slskd-fájlokat helyben hagyod). A Navidrome csak azután tud számokat lejátszási listához adni, hogy átvizsgálta őket.
2. A **Beállítások → Navidrome** alatt engedélyezd a Navidrome-ot, és add meg az URL-jét, felhasználónevét és jelszavát.
3. Opcionálisan adj meg egy **admin** felhasználónevet és jelszót. A Downtify ekkor megkéri a Navidrome-ot, hogy az új számok egyeztetése előtt vizsgálja át a könyvtárat, ahelyett hogy a Navidrome saját ütemezett vizsgálatára várna.

### A kapcsolat tesztelése

Nyomd meg a mezők alatti **Kapcsolat tesztelése** gombot, hogy mentés előtt ellenőrizd őket — azt használja, ami az űrlapba van írva, mentve vagy sem, és semmit nem változtat. Ezt jelzi:

| Eredmény | Mit jelent |
|--------|---------------|
| **Kapcsolódva a navidrome 0.53.3-hoz.** | A cím helyes, és a felhasználónevet és a jelszót elfogadták |
| **Ez a fiók indíthat könyvtárvizsgálatot.** | A vizsgálatokhoz használt fiók admin. Ez az általad megadott admin felhasználónév, vagy a normál, ha üresen hagytad |
| **Ez a fiók nem indíthat könyvtárvizsgálatot.** | A Navidrome csak adminoknak engedi a vizsgálat indítását, és nem mondja meg, amikor a Downtify megpróbálja — az új dalok egyszerűen későn jelennek meg. Add meg egy admin felhasználónevét és jelszavát |
| **Az admin fiók nem admin.** | A megadott admin bejelentkezés működik, de egy normál felhasználóé |
| **A Navidrome elutasította az admin felhasználónevet vagy jelszót.** | A vizsgálati fiók bejelentkezése hibás; a fő bejelentkezés külön jelződik |
| **A Navidrome elrejti, hol vannak a fájljai.** | A Navidrome kitalált útvonalat ad vissza (albumelőadó / album / sorszám - cím), hacsak a *Report Real Path* nincs bekapcsolva a Downtify lejátszójánál, így a dalok csak cím alapján párosíthatók, és néhány csendben kimarad a lejátszási listákból. A Navidrome-ban nyisd meg a **Players** oldalt, szerkeszd a Downtify kliensnevét viselő lejátszót (alapértelmezés: `Downtify`), és kapcsold be a **Report Real Path** beállítást. Az ellenőrzés a könyvtár első dalait nézi, így üres könyvtárnál kimarad |
| **A Navidrome elutasította a felhasználónevet vagy jelszót.** | A szerver válaszolt, de nem erre a bejelentkezésre |
| **Nem érhető el … / nem válaszolt időben.** | Rossz cím vagy port, a szerver le van állva, vagy a Downtify konténerből nem érhető el |
| **Nem úgy néz ki, mint a Navidrome.** | Valami válaszolt, de nem a Subsonic API — gyakran rossz port, vagy a címből hiányzó alap-URL |
| **A HTTPS-tanúsítványban nem bíznak.** | Használj `http://`-t a saját hálózaton, vagy megbízható hatóságtól származó tanúsítványt; a Downtify nem hagyja ki a tanúsítvány-ellenőrzést |

A vizsgálati jogosultságokat csak lekérdezi — a teszt soha nem indít vizsgálatot. Bármely mező szerkesztése törli az utolsó eredményt, és a gomb le van tiltva, amíg a cím, a felhasználónév és a jelszó ki nincs töltve.

::: info Semmi sem megy vissza az oldalnak
A válasz csak azt hordozza, amit találtak — egy verziót, egy útvonalat, egy állapotot — soha a jelszavadat vagy a Downtify kérését.
:::

### Lejátszási lista szinkronizálása

A tükrözést adminok állítják be (Beállítások → Navidrome); a normál fiókok nem hozhatnak létre tükröket, de a letöltéseiket mindenki máséhoz hasonlóan tükrözi a program, ha az integráció be van kapcsolva.

Ha a **Listák létrehozása a Navidrome-ban** be van kapcsolva, a Downtify ugyanazon a néven létrehoz (vagy frissít) egy Navidrome-lejátszási listát, miután:

- egy Spotify-lejátszási lista letöltése befejeződik,
- a [Lejátszási lista figyelő](playlist-monitor.md) egy átfésülése számokat ad hozzá,
- számokat töröltek a Könyvtárból, vagy [kijavították a könyvtárútvonalakat](library-catalog.md#fix-library-paths).

A számokat előbb útvonal, majd címkék alapján egyezteti a Navidrome-dalokkal. A **Navidrome-listák nyilvánossá tétele** a lista láthatóságát szabályozza a Navidrome-ban.

::: warning A lejátszási listához nem illő címkéjű fájlok törlődnek
Amikor egy lejátszási lista frissül (törlések, **Könyvtárútvonalak javítása** vagy egy már teljes listán a **Hiányzók letöltése** után), egy Spotify-számhoz regisztrált könyvtárfájl **törlődik a lemezről**, ha a beágyazott címe/előadója nyilvánvalóan nem egyezik azzal a számmal — a Downtify rossz letöltésnek tekinti. Tartsd észben, ha kézzel szerkeszted a címkéket.
:::

### Ha egy dal hiányzik egy Navidrome lejátszási listából

Az adminisztrátorok a Könyvtárban a dal menüjéből nyithatják meg a **Dal részletei** ablakot. Megmutatja, mit mentett a Downtify a fájlról: hol van a szerveren, a címkéit, a Spotify-dalt, melyik forrás töltötte le, hány figyelésben van, és a mentett Navidrome-dalazonosítót. Az **Ellenőrzés a Navidrome-ban most** ugyanazokat a kereséseket végzi, mint a lejátszási listák szinkronizálása, és felsorolja a Navidrome által kínált dalokat azzal, hogy melyik ellenőrzésen ment át mindegyik (útvonal, cím, előadó, hossz), és hogyan történt a párosítás, vagy miért nem. Ha a Navidrome semmit sem talált, lehet, hogy még nem olvasta be a mappát; ha minden dal elbukik az útvonal-ellenőrzésen, lásd fent: *A Navidrome elrejti, hol vannak a fájljai*.

### Lejátszási lista borítója

Nincs mit beállítani: ha a [Lejátszási lista borítójának mentése](playlist-cover-art.md) be van kapcsolva, a Navidrome felveszi a `.jpg` fájlt, amelyet a Downtify a lista M3U-ja mellé ír, **kísérőképként (sidecar)** — a saját módszere a listák képének feloldására —, amennyiben a zenemappája lefedi azt a fájlt. A Downtify ehhez nem hív API-t.

## Lejátszásilista-letöltések

A **Könyvtár** oldal a Downtifyon át letöltött Spotify-lejátszási listákat a **Lejátszásilista-letöltések** alatt sorolja fel. Bontsd ki, hogy listánként lásd, hány szám van a könyvtáradban a Spotify aktuális számlistájához képest. Innen:

- **Hiányzók letöltése** — csak a még nem a könyvtáradban lévő számokat állítja sorba.
- **Lejátszhatod** a már letöltött számokat.
- Kibonthatsz egy listát, hogy lásd és letöltsd az egyes hiányzó számokat.
- **Törölheted** a listát — lásd lent.

### Lejátszási lista törlése

Egy lejátszási lista törlése (ebből a panelből, vagy a Könyvtár listaszűrője melletti **Lista törlése** paranccsal) a lemezről eltávolít minden hozzá regisztrált számot — **azokat is, amelyeket más listák is tartalmaznak** — valamint az M3U-fájlját és a mellé mentett [borítót](playlist-cover-art.md), és megszünteti a követését. A többi lista, amely osztozott ezeken a számokon, az M3U-ját és a Navidrome-listáját a háttérben újraírja.

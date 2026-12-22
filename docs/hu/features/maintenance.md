---
icon: lucide/activity
---

# Karbantartás

Egyes feladatok a könyvtárad minden dalán végigmennek: hiányzó dalszövegek keresése, hibás fájlok keresése, hangerő mérése. Nagy könyvtárnál sok memóriát használhatnak, kis szerveren pedig több egyszerre az összeset elhasználhatja. A **Karbantartás** oldal egy helyre gyűjti ezeket a feladatokat, és **sorban futtatja** őket, hogy a Downtify a neki adott memórián belül maradjon.

Az oldalt csak az adminisztrátorok látják (lásd [Felhasználók és bejelentkezés](users.md#admins-and-users)). Az oldalsávban van, közvetlenül a **Várólista** után. A bejegyzés számot mutat, amíg feladatok futnak vagy várnak. A **Könyvtár** **Könyvtár feljavítása** gombja egyenesen a **Könyvtár feljavítása** szakasznál nyitja meg az oldalt.

## Mit mutat az oldal

- **Memória**: mennyi memóriát használ a Downtify, a **keret**, amely alatt igyekszik maradni, és a konténer korlátja, ha van. Üzenet jelenik meg, amikor a memória kezd megtelni.
- **Javasolt konténerkorlát**: mennyi memóriát adj a konténernek. A **Miért?** megmutatja, mire való a szám egyes részei. Amint a Downtify megmérte magát, egy **Mért** szám következik, a legnagyobb látott használat alapján.
- **Memória feladatonként**: mennyi memóriát használ a Downtify tétlenül, letöltés közben, ha minden letöltési hely foglalt, figyelések ellenőrzése közben és minden feladat alatt (lásd [Memória feladatonként](#memory-by-task)).
- **Sor**: a nagy feladatok, egyszerre egy.
  - **Fókusz mód**: megvárakoztatja a normál letöltéseket, amíg a feladatok dolgoznak. Lásd: [Fókusz mód](#focus-mode).
  - **Most fut**: minden futó nagy feladat az előrehaladásával és, ha van elég adat, a hátralévő idő becslésével. A **Részletek** megnyitja a feladat saját képernyőjét, ahol szüneteltetheted vagy leállíthatod. Azoknál a feladatoknál, amelyeknek van szakasza ezen az oldalon (**Könyvtár feljavítása**, **YouTube-letöltések feljavítása**, **Alacsony bitráta jelentés**, **Doktor**, **Hangerő**, **Értékelések a Deezerből** és **Előadói képek**), ez a szakaszuk lejjebb.
  - **Következő**, utána a számozott feladatok: a sorukra váró feladatok, sorrendben. A **↑** és a **↓** feljebb vagy lejjebb viszi a feladatot, az **✕** kiveszi. A sorrend mentődik, így újraindítás után is megmarad.
  - **Sor szüneteltetése**: a futó feladat befejeződik, utána semmi új nem indul, amíg meg nem nyomod a **Sor folytatása** gombot. Ez külön van a letöltések szüneteltetésétől.
  - **Visszatartva: kevés a memória**: a memória túl tele van ahhoz, hogy a következő feladat elinduljon. A sor magától folytatódik, amint a memória engedi.
- **Újraindítás miatt leállt**: feladatok, amelyek a Downtify újraindítása után nem tudták maguktól folytatni. Ahol az oldal maga is el tudja indítani a feladatot, az **Újraindítás** az elejéről indítja. Különben a **Megnyitás** a feladat saját képernyőjére visz, vagy ha van, a szakaszára ezen az oldalon.
- **Feladat indítása**: a választást nem igénylő feladatok (a Doktor állapotellenőrzése, hibás dalok keresése, átalakítandó formátumok keresése, a hangerő-vizsgálat, a Deezer-értékelések a mentett beállításokkal és az előadóképek élesítése). A választást igénylő feladatok, például a [könyvtárfrissítés](library-upgrade.md) és az [alacsony bitráta jelentés](low-bitrate-report.md), ehelyett saját szakaszt kaptak ezen az oldalon: **Könyvtár feljavítása**, **YouTube-letöltések feljavítása** és **Alacsony bitráta jelentés**. A már futó vagy várakozó feladatnál gomb helyett **Fut** vagy **Várakozik** látszik.
- **Értékelések a Deezerről**: csillagot ad a dalaidnak a Navidrome-ban a Deezeren mért népszerűségük alapján, a beállításaival és a **Futtatás most** gombbal. Korábban a **Beállítások → Navidrome** alatt volt; lásd: [Értékelések a Deezerről](navidrome-ratings.md).
- **Doktor**: a [Doktor](doctor.md) ellenőrzései és javításai: az állapotfelmérés, az átalakítandó formátumok, a sérült dalok és a hiányos albumok. Korábban a **Beállítások → Doktor** alatt volt. A fejléce megmondja, hány problémát talált a legutóbbi állapotfelmérés.
- **Hangerő**: megméri minden dal hangerejét a [Hangerő-kiegyenlítéshez](playback-normalization.md), és mutatja, hol tart. A kiegyenlítést bekapcsoló kapcsoló a **Beállítások → Általános** alatt marad.
- **Előadói képek**: mikor futott utoljára az [előadói képek](artist-images.md) napi élesítése, egy **Élesítés most** gomb, és hogy letöltődnek-e az előadói fotók és bannerek. A **Szerkesztés a Beállításokban** ehhez a két kapcsolóhoz visz.
- **MI-segéd**: elindítja és leállítja a Doktor [MI-segédjét](doctor.md#ai-helper), és felsorolja a javaslatait. A fejléce **Fut** feliratot mutat, amíg be van kapcsolva.
- **Legutóbbiak**: az utolsó feladatok, amelyek befejeződtek, leálltak, hibára futottak, kimaradtak vagy újraindítás miatt álltak le. Egy feladat **kimarad**, ha egy feladat, amelyre szüksége volt, előtte hibára futott vagy leállt, például a **Konvertálás MP3-ba** a **Konvertálandó formátumok keresése** után. A sora megmondja, miért.

Az oldal néhány másodpercenként magától frissül, így újratöltés után vagy másik eszközön is pontos. Az oldal szakaszai összecsukhatók: egy szakasz címére nyomva kinyitod vagy becsukod, és az oldal megjegyzi, melyik van nyitva. A becsukott szakasz is mutatja, hol tart a feladata, vagy hány dalt talált. A többi feladat képernyője a helyén marad; mostantól azt is jelzik, ha egy feladat a sorára vár. Az oldalsávban a **Karbantartás** mellett egy kis nyíl megnyitja a részeinek listáját, így mindegyik egy kattintásra van (a lista akkor is nyitva van, amíg az oldalon vagy). Egy pont jelzi azt a részt, amelyben fut vagy vár egy feladat. Telefonon és tableten ugyanezt az oldal tetején lévő chip-sor adja.

## Mely feladatok állnak sorba

Minden feladat, amely az egész könyvtáradat ellenőrzi vagy módosítja, a soron keresztül fut, bárhonnan indítod:

- a [könyvtárfrissítés](library-upgrade.md), a vizsgálata és a futása (dalszövegek, borítók, címkék stb.);
- a [YouTube-letöltések javítása](youtube-upgrade.md);
- az [slskd-másolat nélküli dalok újraellenőrzése](youtube-upgrade.md#rechecking);
- a [Doctor](doctor.md) minden feladata, például az állapotfelmérés, a sérült dalok keresése, a konvertálás MP3-ba, az slskd- és Navidrome-ellenőrzések és a duplikátumok összevonása;
- az [alacsony bitrátájú](low-bitrate-report.md) dalok keresése és jobb példányokra cserélése;
- a hangerő-vizsgálat ([Hangerő-normalizálás](playback-normalization.md));
- a [Deezer-értékelések](navidrome-ratings.md);
- az [előadóképek](artist-images.md) élesítése.

Egyszerre csak egy fut. Ha elindítasz egyet, miközben egy másik fut, a sor végére kerül, és a képernyő azt írja: **Sorban: … után fut**, az előtte lévő feladat nevével. Magától indul, amikor sorra kerül. Egyetlen dal javítása, például az [Audio cseréje](replace-audio.md), rövid, ezért a sor elejére kerül. Az ütemezett futások (az éjszakai YouTube-javítás, az ismétlődő értékelések és az előadóképek napi élesítése) a sor végére kerülnek, amikor esedékesek, akkor is, ha a sor szünetel. Soha nem kerülnek be kétszer. Egy szüneteltetett feladat folytatása is indításnak számít: a hangerőelemzés, illetve az olyan könyvtárfrissítés folytatása, amelynek az utolsó lépése nem sikerült, ugyanúgy kivárja a sorát. Ha újra kéred a hangerőelemzést vagy a csillagos értékelést, miközben egy már várakozik, az a várakozót módosítja: a legújabb választásod érvényes.

Semmi sem vész el: a sor mentődik. Újraindítás után magától folytatódik ugyanabban a sorrendben, és a futó feladat indul újra elsőként. Ha egy feladat hibára fut vagy leáll, a sor továbbmegy. Csak azok a feladatok maradnak ki, amelyeknek szükségük volt rá.

Ezek **nem** várnak, és soha nem tartja vissza őket semmi:

- **Letöltések és figyelési ellenőrzések.** Egy sorára váró feladat soha nem lassít vagy állít le letöltést, és a **Sor szüneteltetése** nem szünetelteti a letöltéseket. Ha azt szeretnéd, hogy a letöltések várjanak, kapcsold be a [Fókusz módot](#focus-mode).
- **Biztonsági mentések és a Wanted-ellenőrzés.** Ezek inkább a hálózatot használják, mint a memóriát, és egy biztonsági mentés soha ne várjon egy hosszú vizsgálat mögött. Amíg futnak, a Sor panel külön mutatja őket, a **Szintén fut, a soron kívül** alatt.

Az ütemezés által indított feladatok a [Csendes órák](download-settings.md#quiet-hours) alatt is várnak, ha beállítottad. A sor ilyenkor kiírja, meddig. Amit te indítasz, az közben is fut.

## Fókusz mód

A **Fókusz mód** a **Sor** panel tetején elsőbbséget ad a karbantartási feladatoknak: a normál letöltések várnak, amíg a sor ki nem ürül. Akkor használd, ha egy nagy feladatot hamarabb szeretnél befejezni. Ki van kapcsolva, amíg be nem kapcsolod, és újraindítás után is bekapcsolva marad. Soha nem indít el magától feladatot, de a bekapcsolása folytatja a szüneteltetett sort.

Amíg be van kapcsolva:

- **Ami vár:** a normál letöltések, a figyelési ellenőrzések, a podcastepizódok és az [Aurral](aurral.md) által kért dalok. A már futó letöltések előbb befejeződnek. Semmi sem vész el: a várakozó dalok a [letöltési sorban](download-queue.md) maradnak, ugyanabban a sorrendben.
- **Ami folytatódik:** a sorban lévő feladatok, mint mindig, egyszerre egy.
- **Aki az extra helyeket kapja:** csak a letöltő feladatok. Ezek a [YouTube-letöltések javítása](youtube-upgrade.md), a **Csere** az [Alacsony bitráta jelentésben](low-bitrate-report.md) és az [Audio cseréje](replace-audio.md). Minden letöltési helyet használhatnak, a [Párhuzamos letöltéseket](download-settings.md#parallel-downloads) és a [Helyek a karbantartásnak](download-settings.md#slots-for-maintenance) beállítást együtt. A többi feladat a szokásos sebességgel fut, versengő letöltések nélkül.

A Fókusz magától kikapcsol, körülbelül 15 másodperccel az utolsó feladat után. Ekkor a letöltések újra elindulnak, és egy [értesítés](notifications.md) szól róla. Ha üres sornál kapcsolod be, megvárja az első feladatot. Akkor is véget ér, ha:

- kikapcsolod a kapcsolót, vagy megnyomod a **Sor szüneteltetése** gombot;
- egy admin megnyomja a **Fókusz kikapcsolása és folytatás** gombot a letöltések **Sor** oldalán. Ekkor a letöltések újra elindulnak, akkor is, ha korábban szüneteltetted őket;
- egy feladat 10 percig szünetel, hogy a letöltések ne várjanak rá örökké.

Ha a letöltések már szüneteltek, amikor bekapcsoltad a Fókuszt:

- **Te szüneteltetted őket:** a feladatok ettől még letölthetnek, amíg a Fókusz be van kapcsolva. Utána a letöltések szüneteltetve maradnak, ahogy voltak.
- **A Downtify szüneteltette őket** (a lemez majdnem megtelt, az slskd nincs a Soulseek-hálózaton, vagy a Doctor az slskd-t ellenőrzi): ez a szünet érvényben marad, így a letöltő feladatok is várnak.
- **Könyvtárfrissítés futott:** a letöltések szüneteltetése azt is szüneteltette, és a Fókusz nem folytatja. Nyomd meg nála te a **Folytatás** gombot, különben a Fókusz 10 perc után véget ér.

## A memóriakeret

A **keret** az a memória, amely alatt a Downtify igyekszik maradni. Az oldalon a **Memória** alatt válassz:

- **Automatikus** (alapértelmezett): a konténer memóriakorlátjának 85%-a. Konténerkorlát nélkül a gép memóriájának fele; az oldal ilyenkor jelzi, hogy nem talált korlátot, és javasolja, hogy állíts be egyet.
- **Kézzel**: GB-ban megadott szám, 0,1 és 1024 között. Akkor használd, ha az automatikus szám nem illik a telepítésedhez. A 0 azt jelenti: automatikus.

A „használt” néven mutatott szám az a memória, amelyre a konténernek valóban szüksége van, és amely a memória elfogyásánál számít. Nem tartalmazza a gyorsítótárat, amelyet a rendszered már zenefájlok olvasásától is megtölt, és amely felszabadul, ha memória kell. A gyorsítótárat is számoló kijelző, például egy NAS-é, nagyobb számot mutathat. Beleszámítanak a Downtify által indított programok (ffmpeg, yt-dlp, Deno) is, konténerkorlát nélkül is.

A Downtify néhány másodpercenként megnézi a memóriát, és három szint egyikébe sorolja. Az oldal nagy feladatai, a [letöltési sor](download-queue.md) és a [figyelések ellenőrzése](playlist-monitor.md) mind ezeket követik:

| Szint        | Használt memória    | Nagy feladatok           | Letöltések és figyelések ellenőrzése                                                                                         |
| ------------ | ------------------- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| Normál       | A keret 70%-a alatt | Egymás után futnak.      | A Beállítások szerint.                                                                                                       |
| Óvatos       | 70% és 85% között   | Egyszerre egy.           | A [párhuzamos letöltések](download-settings.md#parallel-downloads) fele egyszerre, és kettő helyett egy figyelés-ellenőrzés. |
| Visszatartás | 85% fölött          | Egyik sem indul; várnak. | Nem indul új letöltés, figyelés-ellenőrzés vagy óránkénti fájlellenőrzés.                                                    |

Ami már fut, nem áll le: egy szint csak azt tartja vissza, ami ezután indulna, és minden magától folytatódik, amint a memória újra csökken. A Sor oldal kiírja, ha memóriára vár vagy lassabban tölt le; egyik sem számít szüneteltetésnek.

Egy rövid kiugrást nem vesz emelkedésnek. Egy szint csak akkor számít, ha a memória körülbelül 10 másodpercig a küszöbén maradt (néhány mérés egymás után), így egy egy-két másodperces kiugrás, amit egy mérés véletlenül elkap, nem változtat semmin. A kivétel a keret 95%-a: ott a visszatartás már az első méréskor kezdődik, mert a várakozás túl késő lehet.

A szintek között van hézag, hogy a feladatok ne induljanak és álljanak le néhány másodpercenként egy határ közelében. Az „Óvatos” szintből csak 65% alatt lépünk ki. A „Visszatartás” szintből csak 60% alatt, és legkorábban 30 másodperccel a kezdete után.

Amikor visszatartás kezdődik, egy **Memory nearly full** üzenet megy az [értesítési](notifications.md) csatornáidra. Elmondja, mennyi memóriát használt a Downtify, mi futott (például „downloading (all 6 slots busy) and running Doctor”) és mennyi memóriát adj inkább a Downtifynak: ennyi GB-os konténerkorlátot, vagy nagyobb keretet, ha kézzel állítottad be. Ha ez több, mint amennyi a gépben van, kevesebb párhuzamos letöltést javasol. Ugyanaz a tanács ugyanarra a munkára legfeljebb naponta egyszer jön. Amikor egy visszatartás először indul várakozó nagy feladatokkal, egy külön **Memória** üzenet szól, hogy várnak.

Az oldal minden feladata ezekre a csatornákra is jelzi, mikor indul, hol tart, és mikor ér véget vagy hiúsul meg: a Doktor feladatai, a könyvtár feljavítása, a hangosság mérése, az alacsony bitráta keresése és a csillagos értékelések (az időpontokat feladatonként választod). A feladatsornak saját **Karbantartás** üzenete van: egy feladat a sorára vár, egy várakozó feladat nem tudott elindulni, vagy egy újraindítás leállított feladatokat (egy perccel az indulás után megy ki, a maguktól folytatódók nélkül).

::: info Még nem egy feladat közepén
Egyelőre a keret azt dönti el, mikor **indulnak** a feladatok. Egy már futó feladat nem szünetel menet közben; minden feladat akkor tanulja meg, amikor kis kötegekben dolgozóra alakítják. Addig hagyj mozgásteret a konténerkorlát megadásakor (lásd lent).
:::

## Memória feladatonként

A Downtify néhány másodpercenként feljegyzi a memóriáját, és munkatípusonként megőrzi, mindegyik utolsó 20 futására, újraindítás után is:

| Sor                           | Mikor számít                                                     |
| ----------------------------- | ---------------------------------------------------------------- |
| Tétlen (semmi sem fut)        | Nem fut letöltés, figyelés-ellenőrzés vagy nagy feladat.         |
| Letöltés                      | Legalább egy letöltés fut.                                       |
| Minden letöltési hely foglalt | Annyi letöltés fut, amennyit a **Párhuzamos letöltések** enged.  |
| Figyelések ellenőrzése        | Legalább egy figyelést ellenőriz.                                |
| Minden nagy feladat           | Amíg az a feladat fut (Doktor, könyvtárfrissítés, hangerő stb.). |

A táblázat minden sorhoz mutatja az **átlagot**, a **szokásos csúcsot** (az egyes futások legnagyobb értékének átlaga, és hogy mennyivel van a tétlen fölött), a valaha látott **legnagyobbat** és hogy hány **futáson** alapul. Az éppen zajló sor a mostani csúcsát is mutatja. Minden szám a Downtify teljes memóriája, amíg az a munka futott, az általa indított programokkal együtt, így az egyszerre futó munka is beleszámít.

A konténer méretezéséhez adj a Downtifynak legalább a **legnagyobb** számot, tartalékkal. A javasolt korlát alatti **Mért** szám ezt elvégzi helyetted: a legnagyobb látott használat, az automatikus keret (a korlát 85%-a) Óvatos szintje (70%) alatt tartva, egész GB-ra felfelé kerekítve. Egy futás csak akkor számít, ha legalább két mérésben látszik, ezért a táblázat a Downtify indulása után néhány másodperccel kezd megtelni.

## A javasolt konténerkorlát

Az oldal négy részt összead, és az összeget egész GB-ra kerekíti felfelé:

| Rész                     | Méret                                                                                     |
| ------------------------ | ----------------------------------------------------------------------------------------- |
| Maga a Downtify          | Körülbelül 340 MB                                                                         |
| A könyvtárad             | Körülbelül 12 MB minden 1000 dalhoz                                                       |
| Egyidejű letöltések      | Körülbelül 60 MB minden [párhuzamos letöltéshez](download-settings.md#parallel-downloads) |
| Hely egy nagy feladatnak | Körülbelül 840 MB                                                                         |

A karbantartási letöltések helyei (Beállítások → Letöltések) itt párhuzamos letöltésnek számítanak. A méretek a Downtify 70 000 dalos könyvtáron végzett méréséből származnak; a letöltések mérete becslés, mert abban a tesztben nem volt letöltés. Például 70 000 dal és 8 párhuzamos letöltés 340 + 840 + 480 + 840 = 2500 MB, ezért az oldal **3 GB**-ot javasol. Tekintsd jó kiindulópontnak, nem ígéretnek: a valódi könyvtárakban hosszabbak a címkék, nagyobbak a borítók és több a duplikátum, mint a tesztkönyvtárban.

## Memóriakorlát beállítása a konténernek

Korlát nélkül a Downtify a szerver teljes memóriáját használhatja, és minden más szenved rajta. Korláttal a Downtify látja, mennyi helye van, és azon belül tartja a feladatokat.

### Docker Compose

Add hozzá a `mem_limit` sort a `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)) `downtify` szolgáltatásához, majd az alkalmazáshoz futtasd a `docker compose up -d` parancsot:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Sima `docker run` esetén add hozzá a `--memory` kapcsolót:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS és más NAS-felületek

Nyisd meg a Downtify alkalmazás menüjét, és válaszd a **Beállítások** pontot (egyes verziókban **Szerkesztés** vagy **Konfigurálás**). Keresd meg a memóriakorlátot, ami általában csúszka vagy MB-ban vagy GB-ban megadható mező a processzorbeállítás közelében, állítsd a javasolt méretre, és mentsd. Az alkalmazás az új korláttal újraindul. A nevek verziónként és NAS-márkánként eltérnek; minden mező, amely memóriakorlátot állít a konténernek, ugyanazt teszi, mint a `mem_limit`.

Az újraindítás után nyisd meg a Karbantartás oldalt: a korlátnak a keret mellett kell látszania, és az **Automatikus** alatti keretnek a korlát 85%-ának kell lennie.

## Jó tudni

- Egy feladat nem fut gyorsabban attól, hogy több memóriát adsz neki; a keret csak azt dönti el, hány fut egyszerre és mikor indulhat új.
- A szüneteltetett könyvtárfrissítés megtartja a helyét, amíg újra nem indítod vagy le nem állítod, így a többi nagy feladat mögötte vár.
- A keresés és a lejátszó soha nem vár memóriára. A letöltések és a figyelések ellenőrzése csak kevesebben futnak egyszerre, vagy várnak, amíg a memória magas (lásd a fenti szinteket).
- Ha a memória a rendszereden soha nem olvasható (például a Downtify konténeren kívül fut Windowson), az oldal jelzi, hogy nem tudja olvasni a memóriahasználatot, és a feladatok csak sorban, egyesével futnak.

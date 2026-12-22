---
icon: lucide/sliders-horizontal
---

# Letöltési beállítások

Nyisd meg a **Beállítások** oldalt az oldalsávról (telefonon: **Továbbiak → Beállítások**). Az oldal szakaszokra oszlik — Általános, Hangforrások, Letöltések és fájlok, Címkék és dalszövegek, Navidrome, Könyvtár és Névjegy. A módosítások addig függőben maradnak, amíg meg nem nyomod a lent megjelenő sávban a **Változások mentése** gombot; mentetlen módosításokkal az oldalt elhagyva előbb rákérdez. A beállítások lemezre mentődnek, és túlélik a konténer újraindításait.

Egy beállítás megtalálásához írj be néhány szót a nevéből — vagy abból, amit csinál — az oldal tetején lévő **Keresés a beállításokban** mezőbe, például *borító*, *Discord* vagy *diagnosztika*. A találatok beállításokat, gombokat (például a **Diagnosztika exportálása** gombot) és teljes szakaszokat mutatnak, mindegyiknél azzal a szakasszal, ahol található. Válassz egyet (vagy nyomj **Enter**-t az elsőhöz), és az oldal megnyitja azt a szakaszt, odagörget, és egy pillanatra kiemeli. Csak azokban a szakaszokban keres, amelyeket megnyithatsz.

## Formátum

| Formátum | Kiterjesztés | Megjegyzések |
|--------|-----------|-------|
| MP3 | `.mp3` | Alapértelmezett. Univerzális kompatibilitás. |
| FLAC | `.flac` | Veszteségmentes. A bitráta beállítása figyelmen kívül marad. |
| M4A | `.m4a` | AAC MPEG-4 konténerben. Jó Apple-eszközökhöz. |
| OGG | `.ogg` | Ogg Vorbis. Nyílt formátum, jó minőség/méret arány. |
| OPUS | `.opus` | A legjobb tömörítés alacsony bitrátáknál. |
| Eredeti | varies | Újrakódolás nélkül megtartja a legjobb elérhető hangfolyamot. A fájlkiterjesztés a forrástól függ (például `.opus` vagy `.m4a`). |

## Bitráta

Veszteséges formátumoknál (MP3, M4A, OGG, OPUS) érhető el. A FLAC figyelmen kívül hagyja ezt a beállítást.

| Opció | Kbps |
|--------|------|
| Alacsony | 128 |
| Közepes | 192 |
| Magas | 256 |
| Legjobb | **320** (alapértelmezett) |

A letöltött hang minden veszteséges formátumnál a választott bitrátán kódolódik. Ha a YouTube által szolgáltatott hang már a célkodekkel rendelkezik nagyjából azon a bitrátán (pl. a ~128 kbps AAC-adatfolyam az **M4A @ 128** esetén), akkor változatlanul megmarad az újrakódolás helyett, mert az újrakódolás csak minőséget veszítene.

::: info A magasabb bitráta nem ad hozzá minőséget
A YouTube hangja legfeljebb nagyjából **128–160 kbps**-ig terjed (AAC vagy Opus), a Downtify pedig mindig a legjobb elérhető adatfolyamot tölti le. 256 vagy 320 kbps-en kódolva nagyobb fájlokat kapsz, amelyek hűen megőrzik azt a forrást, de nem tudnak olyan részletet visszahozni, ami a forrásban sosem volt. Válassz alacsonyabb bitrátát, ha a fájlméret fontosabb.
:::

## YouTube-minőség és az eredeti megtartása

Mit ad valójában a YouTube, és mit jelent az eredeti megtartása:

- **Mit tölt le a YouTube.** Ingyenes fiókkal (sütikkel vagy anélkül) nagyjából 130–160 kbps-es Opust vagy 128 kbps-es AAC-t. A YouTube soha nem szolgál ki MP3-at. A Premium hozzáadja az AAC 256-ot.
- **Miután a Downtify „MP3 320”-ra alakította.** A fájl azt mondja, 320, de úgy szól, mint az Opus, amiből készült (nagyjából Mid vagy Low a slskd sávjain), vagy egy hajszállal rosszabbul, mert az egyik veszteséges formátum másikra alakítása még egy kicsit többet veszít. A fájl nagyjából 2,5-szer nagyobb az eredetinél (egy 4 perces dal: kb. 3,9 MB Opusként, kb. 9,6 MB MP3 320-ként).
- **Tehát.** Magasabb MP3-bitráta választása a YouTube-letöltésekhez nagyobb fájlokat ad, nem jobbakat.
- **Inkább az eredeti (Opus) megtartása.** Ellenőrizd, hogy minden használt alkalmazás, lejátszó és hangszóró le tud-e játszani Opust. A Sonos hangszórók egyáltalán nem tudnak Opus fájlokat lejátszani. A Navidrome és a lejátszó alkalmazások tudnak menet közben átalakítani, de az újabb veszteséges átalakítás, és lejátszási hibákat okozhat.

**A YouTube eredeti hangjának megtartása** (Beállítások → Letöltések és fájlok → Hang, alapból ki van kapcsolva) bekapcsolja ezt: a YouTube-dalok megtartják a saját Opusukat (vagy M4A-t, ha az Opus a [Kerülendő formátumok](#formats-to-avoid) között van) átalakítás nélkül. A fenti **Formátum** ekkor csak a többi forrásra vonatkozik, a **Bitráta** pedig nem vonatkozik a YouTube-dalokra.

Ha bekapcsolod az eredeti megtartását (vagy megváltoztatod a **Formátum**ot), majd bekapcsolt **Újratöltés, ha a fájl létezik** és kikapcsolt **Csak azonos vagy jobb hangra cserélje** mellett újra letöltesz, a `Song.mp3` a `Song.opus` mellett maradhat. Lásd: [Eltérő formátum esetén a régi fájl ott marad](#overwrite-existing-files).

## Kerülendő formátumok

A letöltések soha nem hoznak a könyvtárba ilyen formátumú fájlt, bármelyik forrásból. Az slskd kihagyja ezeket a választáskor, bármit mond a saját [minőségi létrája](slskd-navidrome.md#the-quality-ladder), és ha egy forrás mégis ilyet ad (a Deemix, vagy egy fájl, amely már megvolt az slskd-nél), az úgy számít, mintha semmit sem talált volna, és a következő forrás jön. A YouTube- és SoundCloud-letöltések a fenti **Formátum**ra alakulnak, így sosem adnak ilyet. Maga a letöltési formátum nem kerülhető el. A könyvtárban már meglévő fájlokat a Doctor **Átalakítandó formátumok** része alakítja át. A kivétel a **A YouTube eredeti hangjának megtartása**: bekapcsolva a YouTube-dalok nem lesznek átalakítva, de kerülendő formátumot soha nem tart meg.

## Letöltött hang ellenőrzése

A **Beállítások → Letöltések és fájlok → Letöltött hang ellenőrzése** (alapból be van kapcsolva) minden YouTube-ról vagy SoundCloudról letöltött dalt egyszer dekódol, közvetlenül a letöltés után és még azelőtt, hogy a fenti **Formátum**ra alakulna, így az ellenőrzés bármilyen formátummal működik. Összeveti a ténylegesen dekódolható hosszt azzal, amit a fájl fejléce állít, és azzal, amit a YouTube (vagy a SoundCloud) a videó hosszának mond. A YouTube időnként sérült streamet ad — leginkább a Premium Opus formátumát (774, ezt választja a yt-dlp, ha a sütijeid egy YouTube Premium-fiókhoz tartoznak): a fejléc 59 percet állít, de csak két és fél perc dekódolható, vagy a dekódolás több ezer hibába fut. Így átalakítva egy ilyen streamből ép kinézetű, de csonka vagy akadozó fájl lenne. Ehelyett törlődik, és ugyanannak a videónak a következő legjobb formátuma töltődik le, legfeljebb még három; közben a letöltési sor *Checking audio* feliratot mutat. Ha minden formátum sérülten érkezik, a letöltés ezt kimondó üzenettel meghiúsul, és semmi sem marad meg.

Egy letöltés akkor számít sérültnek, ha több mint 3 másodperccel vagy 10%-kal (amelyik több) rövidebbre dekódolódik, mint amit a fejléce vagy a videó hossza mond, vagy ha a dekódolás legalább 50 hibát jelez; egy ép letöltés egyet sem. Az ellenőrzés dalonként egy pillanatig tart. Ha az ffmpeg nem tudja elvégezni, a fájl megmarad, és az ok a naplóba kerül. A **Hang cseréje** ugyanezen az ellenőrzésen megy át; az slskd és a Deemix fájljait nem dekódolja. Kapcsold ki a beállítást, ha minden letöltést úgy akarsz megtartani, ahogy érkezik.

## Kimeneti fájlnév-sablon

Az alapértelmezett fájlnév-sablon:

```
{artists} - {title}
```

Ez olyan fájlneveket hoz létre, mint a `The Night Owls - Do I Still Recall.mp3`.

Elérhető tokenek:

| Token | Leírás |
|-------|-------------|
| `{title}` | A szám címe |
| `{artists}` | Minden közreműködő előadó, vesszővel elválasztva (pl. `Christina Aguilera, Lil' Kim, Mýa, P!nk`) |
| `{artist}` | Csak az első közreműködő előadó (pl. `Christina Aguilera`). A vesszőt tartalmazó név, például `Earth, Wind & Fire`, egyben marad. |
| `{album}` | Az album neve |
| `{tracknumber}` | A szám helye az albumán, 2 számjegyre nullákkal kiegészítve (pl. `01`, `12`). Üres, ha a forrásnak nincs számsorszáma (pl. szabad szöveges/YouTube-keresési találat). |
| `{year}` | Megjelenés éve (pl. `2025`). Üres, ha a forrásnak nincs megjelenési dátuma (pl. szabad szöveges/YouTube-keresési találat). |

A sablon `/` jelet is tartalmazhat almappák létrehozásához. Például egy könyvtár `Előadó/Album (2025)/01 - Cím.mp3` elrendezéséhez — hasznos egy teljes diszkográfia letöltésekor, mert minden album a saját mappájába kerül a megjelenési évével együtt:

```
{artist}/{album} ({year})/{tracknumber} - {title}
```

Mappában a `{artist}` tokent használd a `{artists}` helyett: a `{artists}` tokennel egy vendégelőadós szám saját mappát kap (`Christina Aguilera, Lil' Kim, Mýa, P!nk/`), ahelyett hogy az első előadóéba kerülne.

::: info
Ez független a **Rendezés előadó szerint** / **Rendezés album szerint** kapcsolóktól — azok a lejátszási lista-/albumletöltéseket közös előadónkénti vagy albumonkénti mappákba irányítják a teljes könyvtárban (lásd: [Fájlszervezés](file-organization.md)). A `{tracknumber}` és a `{year}` csak azt teszik lehetővé, hogy egy, a fentihez hasonló sablon ugyanezt az elrendezést kézzel, számonként felépítse, e kapcsolók bekapcsolása nélkül.
:::

::: tip Válogatások
A sablon egy több előadós válogatás számára ugyanúgy vonatkozik, mint bármely másikra: a `{artist}` a szám saját első előadója, soha nem „Various Artists”. Lásd: [Több előadó és válogatások](file-organization.md#several-artists-and-compilations).
:::

## Párhuzamos letöltések

Azt szabályozza, hány dal tölt le egyszerre. Válassz egy előbeállítást (1, 2, 3, 5, 8), vagy írj be bármilyen egyéni értéket **1 és 30** között a mellettük lévő számmezőbe.

| Érték | Viselkedés |
|-------|-----------|
| **1** | Egymás után — egyszerre egy dal (a legbiztonságosabb, legkisebb erőforrás-használat) |
| **3** | Alapértelmezett. Jó egyensúly a sebesség és a stabilitás között. |
| **8** | Gyorsabb nagy lejátszási listáknál |
| **legfeljebb 30** | Nagyon gyors kapcsolatokhoz a legjobb; több CPU-t és sávszélességet használ, és növeli az esélyét, hogy a YouTube korlátozza a kéréseidet. |

A korlát minden kötegelt letöltésre vonatkozik — lejátszási lista-/albumletöltések, a kötegelt sorvégpont és a CSV [könyvtárimportok](library-import.md) —, valamint a **[Meglévő zenei mappák](external-library.md)** szinkronizálási lekérdezéseire (dalszövegek, borítók, műfaj). A [Lejátszási lista figyelő](playlist-monitor.md) ellenőrzéseire is vonatkozik: egy figyelés letöltései a többihez hasonlóan szabad helyre várnak, és addig várakozóként látszanak a sorban, így sok figyelés egyszerre hozzáadása, az **Ellenőrzés most** vagy a **Minden hiányzó letöltése** sem indít ennél több letöltést. Ennek az értéknek a módosítása a Beállításokban újraindítás nélkül azonnal érvénybe lép; a szerver az `1–30` tartományon kívüli értékeket a tartományba szorítja.

## Helyek a karbantartásnak

Csak a karbantartási feladatok által használt letöltési helyek: dalok cseréje az [alacsony bitráta jelentésből](low-bitrate-report.md) és a [YouTube-letöltések javítása](youtube-upgrade.md). A Könyvtár **Hang cseréje** funkciója kézi javítás, ezért továbbra is a normál helyeket használja. Válaszd a **Ki (közös)** alapértéket, vagy **1–8** közötti számot.

- **Ki**: ezek a feladatok a **Párhuzamos letöltések** helyein osztoznak minden más letöltéssel, ahogy eddig.
- **1–8**: ennyi saját helyet kapnak a **Párhuzamos letöltések** mellé. A normál letöltések soha nem használják őket, és a karbantartási feladatok sem a normálokat, így egy hosszú javítás nem vár a letöltéseidre, és a letöltéseid sem várnak rá. 8 párhuzamos letöltéssel és 2 karbantartási hellyel egyszerre legfeljebb 10 dal töltődik le.

A **YouTube-letöltések javítása** ilyenkor annyi dalon dolgozik egyszerre, ahány hely van, és nem várja meg, hogy a saját letöltéseid befejeződjenek (a szüneteltetett letöltési sor továbbra is megállítja). Ezeknek a feladatoknak az slskd-keresései és -átvitelei ugyanezeket a helyeket használják. A [Karbantartás](maintenance.md) oldal ajánlott konténerkorlátja letöltésként számolja ezeket a helyeket. A változás újraindítás nélkül érvényes.

Amíg a [Fókusz mód](maintenance.md#focus-mode) be van kapcsolva, ezek a feladatok és a **Hang cseréje** az összes helyet együtt használják.

## Szünet a letöltések között

Azt éri el, hogy a Downtify egy dal befejezése után beállítható számú másodpercet várjon a következő megkezdése előtt, ahelyett hogy egymás után sorozatban lőné ki a kéréseket.

| Érték | Viselkedés |
|-------|-----------|
| **0** | Alapértelmezett — ki, nincs késleltetés. |
| **5 / 15 / 30 / 60** | Előbeállítások, vagy írj be bármilyen egyéni értéket **0 és 300 másodperc** között. |

Vonatkozik a lejátszási lista-, album- és kötegelt letöltésekre, a CSV [könyvtárimportokra](library-import.md) és a Lejátszási lista figyelő automatikus átfésüléseire. Kimarad egyetlen kézi számletöltésnél (nincs „következő” dal, amire várni kellene), és minden köteg *utolsó* száma után is, hogy egy futás ne záruljon értelmetlen várakozással.

Alacsonyabb **Párhuzamos letöltések** értékkel kombinálva ez a fő eszköz a YouTube sebességkorlátozásának elkerülésére, amikor egy nagy lejátszási listát vagy importált könyvtárat felügyelet nélkül töltesz le.

## Szünet a szinkronizálás között

Ugyanaz az ötlet, de a **[Meglévő zenei mappákra](external-library.md)** és nem a letöltésekre. A szinkronizálás a dalszövegeket, a hiányzó borítókat és a műfajt **[Párhuzamos letöltések](#parallel-downloads)** számú szám csoportjaiban keresi, majd annyi másodpercet vár a következő csoport előtt. Alapértelmezetten **0** (a lekérdezések továbbra is egyszerre futnak, a Párhuzamos letöltések továbbra is korlátozza őket). Nagy gyűjteménynél használj néhány másodpercet, hogy az LRCLIB, a borítóforrások és az iTunes ne kapjon mindent egyszerre.

## Csendes órák

A **Beállítások → Letöltések és fájlok** részben megadhatsz egy napi időszakot, amikor az automatikus munka vár, például amíg ugyanazon a kapcsolaton filmet streamelsz. Alapból **ki van kapcsolva**. A kezdet és a vég a szerver helyi ideje szerint értendő, és a vége éjfél utánra is eshet. Válaszd ki, mi várjon:

- **Az ütemezett figyelés-ellenőrzések várjanak**: nem indul új ütemezett ellenőrzés, a futó pedig nem kezd új számba. A figyelések esedékesek maradnak, és a csendes órák után folytatódnak.
- **Az ütemezett karbantartási feladatok várjanak**: az ütemezés által indított feladatok a [Karbantartás](maintenance.md) sorában várnak. A már futó feladat folytatódik.

Amit te indítasz, az soha nem vár: beillesztett linkek, kézzel indított ellenőrzés, a Karbantartás oldalról indított feladatok és a letöltési sor. A kézzel bekapcsolt [Fókusz mód](maintenance.md#focus-mode) elsőbbséget élvez a csendes órákkal szemben. A [Spotify-kiegészítőn](spotify-companion.md) át olvasott listákat akkor ellenőrzi, amikor az elhozza őket, csendes órákban is.

## Borítók letöltése

Azt szabályozza, hogy a Downtify beágyaz-e egyáltalán albumborítót. Alapértelmezetten be van kapcsolva. Kapcsold ki, hogy teljesen kihagyja a borítók lekérését — az összes többi címke (cím, előadó, album, év, dalszöveg) továbbra is normálisan beágyazódik, de a fájlok kisebbek lesznek és kicsit gyorsabban töltődnek le, mert a borítóképet soha nem kéri le és nem írja ki.

Ennek kikapcsolása azt a különálló `cover.jpg` fájlt is kihagyja, amelyet a *Rendezés album szerint* opció (lásd: [Fájlszervezés](file-organization.md)) hoz létre, és a [lejátszó](player.md)/könyvtár nem mutat borítót az így letöltött számokhoz (helyette a tartalék hangjegy ikon látszik).

Ezt a `cover.jpg` fájlt az albummappa összes száma megosztja. Egy szám törlése a Könyvtár oldalról ezt is törli, de csak akkor, ha az a mappában maradt **utolsó** szám — amíg ugyanazon album másik száma még ott van, a borító marad.

## Borító felbontása

Csak akkor számít, ha a **Borítók letöltése** (fent) be van kapcsolva. A **Borító mérete** az a méret, amelyre minden letöltés beágyazott borítója törekszik, pixelben (szélesség és magasság). Válassz egy előbeállítást (600, 1000, 1200, 1400, 2000), vagy írj be bármilyen értéket **300 és 3000** között. Az alapértelmezett 1200.

Ha a dal saját forrásának borítója kisebb — a Spotify legnagyobbja 640 px, a Deezeré 1000 px —, a Downtify egyszerre kéri a Spotifytól, az iTunestól, a YouTube Musictól és a Deezertől ugyanannak a dalnak a borítóját, mindegyiktől ebben a méretben, és a legnagyobbat ágyazza be. Egy borító csak akkor számít, ha az előadó és a cím egyezik a dallal, így más dal borítója sosem kerül bele.

A borítókat sosem nagyítja. Az iTunes és a YouTube Music az eredeti képét a kért méretre kicsinyíti, és magát az eredetit küldi, ha az kisebb — a legtöbb kiadás ott 1400 px vagy nagyobb. A Deezer csak négy rögzített méretet kínál (56, 250, 500 és 1000 px); a legkisebb, amely eléri a méretet, lesz használva. Ha egyik forrás sem éri el, a legnagyobb talált borító kerül beágyazásra, és a napló ezt jelzi.

A **Borító minimális mérete** (alapból kikapcsolva) megemeli ezt a célt: a borítónak a két érték közül a nagyobbat kell elérnie, és a minimum alatti **Borító mérete** gombok szürkék.

A könyvtáradban már meglévő borítók erre a méretre hozásához futtasd a **Könyvtár feljavítása** funkciót a borítók kategóriájával; alapból az 1200 px alatti borítókat javítja.

Az érték módosítása a Beállításokban azonnal érvényes — nem kell újra letölteni semmit, ami már a lemezen van.

## Meglévő fájlok felülírása

Alapértelmezetten be van kapcsolva, a Downtify korábbi viselkedésének megfelelően: minden letöltés végigmegy a folyamaton (hang lekérése, címkézés, borító, dalszöveg), és felülírja azt, ami már a kiszámított kimeneti útvonalon van.

### Mit jelent valójában az „újra”

Bekapcsolva az újralétöltés **teljesen új futás**, nem a meglévő fájl javítása. A Downtify nem nézi meg, mid van már: a beállított sorrendben végigkeresi a [hangforrásaidat](#audio-provider) — tehát ha a slskd az első, először a slskd-t próbálja, nem csak tartalékként —, a hangot attól a forrástól kéri le, amelyik válaszol, és ráírja a mai címkéket, borítót és dalszövegeket.

Ennek van egy következménye, amit érdemes tudni, mielőtt egy nagy könyvtárat újra letöltesz:

::: warning Eltérő formátum esetén a régi fájl ott marad
Az új fájl abba az útvonalra íródik, amelyet a [fájlnév-sablon](#output-filename-template) előállít, az **új** hang kiterjesztésével. A Downtify a régi fájlt csak akkor írja felül, ha mindkettő ugyanazzal a kiterjesztéssel végződik.

Tehát ha az `Előadó - Dal.mp3` újralétöltésekor a slskd FLAC-cel válaszol, **mindkettőt** megkapod: az `Előadó - Dal.mp3` (a régi, érintetlenül) és az `Előadó - Dal.flac` fájlt. Ha a [slskd-fájlok helyben hagyása](slskd-navidrome.md#leave-files-in-place) be van kapcsolva — ez az alapértelmezés —, a slskd-fájl még a letöltési mappádba sem másolódik, így a régi pontosan ott marad, ahol volt, az új pedig a `slskd/` alatt él.

Semmi sem vész el, de duplikátumokat kapsz. Egy fájl tényleges lecseréléséhez lásd: [Hang cseréje](replace-audio.md), amely megtartja az útvonalat, a formátumot és a címkéket.
:::

### A borító a Spotifyból vagy a YouTube Musicból jön, nem a fájlból

Bármilyen grafikát is hordoz a letöltött hang — beleértve a slskd-fájlba ágyazott nagy felbontású borítót is —, azt a címkézés során **eldobja és lecseréli**. A Downtify mindig azt a borítót ágyazza be, amelyet a számhoz a Spotifyból vagy a YouTube Musicból kér le, az általad beállított [borító felbontásában](#cover-art-resolution) (alapértelmezetten 600 px). Ugyanez igaz a címre, az előadókra, az albumra és a többi címkére: a forrás saját címkéi nem maradnak meg.

Ha nagyobb borítót szeretnél a már meglévő fájlokra, az újralétöltés a hosszú út. A [Könyvtár feljavítása](library-upgrade.md) pontosan ezt teszi — minden fájl beágyazott borítóját összeveti a Spotifyéval, az iTunesével és a YouTube Musicéval, a legnagyobbat írja be, kitölti a hiányzó dalszövegeket és címkéket, és soha nem nyúl a hanghoz.

Kapcsold ki, hogy soha ne töltsön le olyan dalt, amely már a lemezen van. Ez leginkább lejátszási lista letöltésekor, [CSV-könyvtár](library-import.md) importálásakor vagy akkor számít, ha a [Lejátszási lista figyelő](playlist-monitor.md) olyan listákat szinkronizál, amelyek egymással vagy a könyvtárad meglévő dalaival közös számokat tartalmaznak — bekapcsolt opciónál minden ilyen duplikátum újra letöltődik.

Kikapcsolva a Downtify a dalt **a letöltési mappa bármely pontján** keresi, nem csak ott, ahová az új letöltés kerülne:

- a könyvtár gyökerében (egyedi számletöltések),
- bármelyik lejátszási lista mappájában (lejátszási lista-letöltések, CSV-importok, Lejátszási lista figyelő),
- egy előadó-/albummappában, vagy a *Rendezés előadó/album szerint* be- vagy kikapcsolása előtti lapos elrendezésben.

Egy dal akkor számít már letöltöttnek, ha egy hangfájl (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`) neve megegyezik azzal, amit a [kimeneti fájlnév-sablon](#output-filename-template) előállít hozzá, kis- és nagybetűket nem megkülönböztetve összehasonlítva. Egy magában maradt `.lrc` dalszövegfájl nem számít. Ha a sablon mappákat tartalmaz (pl. `{artists}/{title}`), azoknak a mappáknak is egyezniük kell, hogy egy másik előadó azonos című dala ne legyen összetévesztve ezzel. Mivel a fájlok nem hordoznak Spotify-/YouTube-szám azonosítót, az egyeztetés név alapján történik: egy átnevezett fájl vagy egy másik fájlnév-sablonnal mentett nem lesz felismerve.

Amikor egy dalt kihagy:

- Semmi sem kerül lekérésre: se hang, se borító, se dalszöveg, se újracímkézés. A Spotify-számoknál az ellenőrzés még a YouTube Music keresés előtt lefut, így a már letöltött dalok egyetlen keresési kérésbe sem kerülnek.
- A sor késznek mutatja a dalt, a lejátszási listák [M3U-fájljai](m3u-export.md) pedig a meglévő fájlra mutatnak, bárhol is van (pl. `../Előadó - Cím.mp3`), így a lejátszási lista továbbra is teljes egészében lejátszható.
- Ha ugyanazt a dalt egyszerre kétszer sorba állítják (kétszer szerepel egy listában, vagy két párhuzamosan letöltődő listában), csak egy példány töltődik le. A másik megvárja, majd kimarad.

## Hosszú számok

A **Beállítások → Letöltések és fájlok → Leghosszabb szám** a számhosszt a letöltésekre *és* a streamekre egyaránt korlátozza (alapértelmezés **10 perc**, a `0` mindent elfogad). A hosszabb dalokat elutasítja, mielőtt bármit lekérne, a *„… feletti számokat nem tölti le”* sorhibával — az órás mixek és feltöltések sosem azok, aminek egy könyvtári számnak lennie kellene. Ugyanez a korlát védi a streamelést is: egy hosszabb számot `400`-zal utasít el (azok a hívók, akik ismerik a hosszát, átadják a `duration` értéket, és a gyorsítótárazott fájlt amúgy is megvizsgálja), így a hosszú feltöltések a stream-gyorsítótárban sem halmozódnak fel. A már letöltött fájlokat és a podcast-epizódokat (amelyek rendszeresen hosszabbak) ez nem érinti.

## Hangszolgáltató

Az alapértelmezett hangszolgáltató a **YouTube Music**. A Downtify a [`ytmusicapi`](https://ytmusicapi.readthedocs.io/) segítségével keresi a legjobb találatot a szám hosszának összevetésével. Ha a YouTube Musicnak nincs elfogadható találata, vagy csak olyan, amelynek hossza jócskán eltér (valószínűleg másik felvétel), a Downtify automatikusan a hagyományos YouTube-keresésre vált — lásd: [Hogyan működik](../how-it-works.md#fallback-to-standard-youtube).

A **Beállítások → Hangforrások** használhat csak hagyományos **YouTube**-ot vagy **slskd**-t (Soulseek) is rendezett tartaléklistaként — lásd: [slskd és Navidrome](slskd-navidrome.md#audio-sources-and-fallback-order).

### Adott hangforrás kényszerítése

Ha a Downtify rossz YouTube Music videót választ (pl. feldolgozást az eredeti helyett), számonként felülbírálhatod:

**A opció — illessz be közvetlenül egy YouTube Music URL-t**

Illeszd be a `https://music.youtube.com/watch?v=…` címet (vagy egy hagyományos `youtube.com/watch?v=…` URL-t) a keresősávba, és nyomd meg a letöltést. A Downtify a hangot pontosan arról a videóról kéri le.

::: info
YouTube URL-lel letöltve a metaadatok (cím, előadó, borító) a YouTube-ról jönnek a Spotify helyett. Tiszta címkékhez használd a B opciót.
:::

**B opció — hang kényszerítése egy sikertelen számra**

1. A **Letöltési sorban** kattints a **Hangforrás kényszerítése** gombra egy sikertelen szám alatt.
2. Illessz be egy YouTube vagy YouTube Music URL-t a megjelenő mezőbe.
3. Nyomd meg az **Entert**, vagy kattints az **Alkalmaz** gombra.

A Downtify újra letölti a számot pontosan azzal a videóval, miközben megtartja az összes Spotify-metaadatot (cím, előadó, album, borító, dalszöveg).

## Beágyazott metaadatok

A Downtify a következő címkéket ágyazza be minden letöltött fájlba, formátumtól függetlenül:

| Címke | Forrás |
|-----|--------|
| Cím | Spotify embed |
| Előadó(k) | Spotify embed |
| Album | Spotify embed — egyedi számletöltésnél az az album, amelyet a szám nyilvános Spotify-oldala megnevez (maga a szám embedje nem tartalmaz ilyet) |
| Év | Spotify embed (számszintű lekérés) |
| Albumborító | Spotify embed (számszintű borító) a Spotify által feloldott számoknál; egyébként YouTube Music bélyegkép vagy Deezer-borító. Opcionális — lásd: [Borítók letöltése](#download-cover-art) és [Borító felbontása](#cover-art-resolution) |
| Dalszöveg | lrclib (ha engedélyezett) |
| ISRC | Deezer, csak ha biztos. Opcionális — **ISRC-kódok írása** (lásd lent) |

Az **ISRC** az a kód, amelyet egy kiadó egy felvételnek ad, például `USCM51600061`. Ha a **Beállítások → Címkék és dalszövegek → ISRC-kódok írása** be van kapcsolva (alapértelmezés), minden új letöltést kikeres a Deezeren: egy Deezer-letöltés a saját számának kódját kapja; minden mást előadó, cím és hossz alapján keres, és a kódot csak akkor írja be, ha minden találat egyezik. Az a dal, amelyet a Deezer nem tud biztosan azonosítani, inkább kód nélkül marad, mint hogy rosszat kapjon. Az Előadófigyelés és a duplikátumellenőrzés először e kód alapján hasonlít össze, így ugyanaz a felvétel akkor is felismerhető, ha két katalógus másképp nevezi. A könyvtáradban már meglévő fájlok nem változnak, a Navidrome pedig nem az ISRC alapján azonosítja a dalokat, így a beírása ott semmit sem változtat.

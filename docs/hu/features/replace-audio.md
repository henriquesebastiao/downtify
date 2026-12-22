---
icon: lucide/replace
---

# Hang cseréje

A Downtify automatikusan kiválasztja az egyes dalok hangját, és néha rosszat választ: egy másik, azonos nevű dalt, élő felvételt, remixet vagy hosszú intróval feltöltött verziót. A **Hang cseréje** lehetővé teszi, hogy kézzel válaszd ki a helyes verziót. A szám mindenhol megtartja a helyét — a lejátszási listáiban, az M3U fájlokban, a kedvelésekben és a párosított alkalmazásokban —, és csak a hang változik.

Hangot csak adminisztrátorok cserélhetnek (lásd: [Felhasználók és bejelentkezés](users.md#admins-and-users)).

## Egy szám hangjának cseréje

1. A **Könyvtárban** nyisd meg a szám menüjét (jobb gombbal, vagy a **⋯** gombbal), és válaszd a **Hang cseréje…** lehetőséget.
2. A Downtify megkeresi az „Előadó - Cím” kifejezést a **YouTube Musicban** és a **YouTube-on**, és felsorolja a találatokat. Módosítsd a keresést, vagy illessz be egy YouTube- vagy YouTube Music-hivatkozást egy videóhoz vagy dalhoz, hogy pontosan a kívánt feltöltést kapd.
3. Válassz egy verziót. Mindegyik megmutatja, honnan származik és milyen hosszú, a fájlod hossza mellett. A fájlod hosszától legfeljebb 3 másodpercre eltérő verzió ki van emelve. A ↗ gomb megnyitja a YouTube-on, hogy választás előtt meghallgathasd.
4. Nyomd meg a **Hang cseréje** gombot. A csere letöltésként fut: a párbeszédablakban és a **Sorban** mutatja az előrehaladását, a párbeszédablak pedig jelzi, mikor végzett.

Ha meghiúsul (a videó nem érhető el, vagy a YouTube bejelentkezést kér — lásd: [YouTube sütik](youtube-cookies.md)), a fájlod pontosan úgy marad, ahogy volt. A Sor **Újra** gombja ugyanazt a videót próbálja meg újra, a Sorban egy másik hivatkozást beillesztve pedig azzal cserél.

## Fájl választása a Soulseekről

Ha az [slskd](slskd-navidrome.md) be van állítva, a párbeszédablakban megjelenik egy **YouTube / Soulseek** kapcsoló. Válaszd a **Soulseek** lehetőséget, és a Downtify megkeresi a számot a hálózaton; ez egy-két percig is tarthat.

1. Minden talált hangfájl szerepel a listán (legfeljebb 60), nem csak azok, amelyeket a Downtify magától letöltene. Elöl állnak azok, amelyek neve illik a számhoz (**Jó egyezés** jelöléssel), utánuk azok, amelyek azonnal küldhetők, majd a jobb minőségűek.
2. Mindegyiknél látszik a fájlnév és a mappa, a formátum és a bitráta, a hossz, a méret, hogy ki osztja meg, és hányan várnak a sorában. Kiemelve jelenik meg az a hossz, amely legfeljebb 3 másodperccel tér el a fájlodétól; ha a fájlod a rossz változat, inkább a jó változat hosszát keresd.
3. Módosítsd a keresést, ha más szavakkal próbálnád (kevesebb szó többet talál), válassz egy fájlt, és nyomd meg a **Hang cseréje** gombot.

A Downtify pontosan ezt a fájlt tölti le az slskd-vel, és úgy használja, mint a saját fájlodat (lásd lent): változtatás nélkül, ha a szám formátumában van, különben átalakítva. A címkéit nem ellenőrzi, hiszen te választottad. Ha a megosztó nem fogadja el a letöltést, vagy a fájl nem érkezik meg időben, a fájlod marad, ahogy volt: válassz másikat.

## Fájl használata az eszközödről

Ha a helyes változat nincs fent a YouTube-on (CD-rip, Soulseek-letöltés, egy fájl, amit valaki küldött), használd a saját fájlodat:

1. A párbeszédablakban a **Vagy használj egy fájlt az eszközödről** résznél nyomd meg a **Fájl kiválasztása…** gombot, és válaszd ki a hangfájlt.
2. Nyomd meg a **Hang cseréje** gombot. A fájl feltöltődik, a Downtify ellenőrzi, hogy olvasható hang-e, és megkapja a régi fájl címkéit.

A szám saját formátumában lévő fájl (`.mp3` egy `.mp3` helyett) pontosan úgy kerül felhasználásra, ahogy van. Más formátum (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.aiff`, `.aac` vagy `.webm`) a szám formátumára alakul a [Letöltési beállítások](download-settings.md) között választott bitrátával, ezért ha van, ugyanazt a formátumot használd. Csak könyvtár módban is működik, mert semmi sem töltődik le az internetről.

## A letöltések békén hagyják a lecserélt fájlt

Ha az **Újratöltés, ha a fájl létezik** be van kapcsolva, ugyanannak a dalnak egy későbbi letöltése (egy másik figyelt lejátszási listából, előadó-figyelésből vagy lejátszási lista letöltéséből) felülírná a cserédet azzal, amit az automatikus keresés talál. Ezért a Downtify megjegyez minden fájlt, amelynek a hangját lecserélted, bármelyik módon, és egy ilyen letöltés inkább már letöltöttnek számítja. A [Könyvtár feljavítása](library-upgrade.md) sem cseréli le a hangját; a borítója, a dalszövege és a címkéi továbbra is feljavíthatók.

A párbeszédablak jelzi, ha egy szám hangját kézzel cserélted le. **A letöltések lecserélhetik** feloldja ezt az adott fájlra.

## Ami változatlan marad

- **A fájl.** Az új hang ugyanarra az útvonalra, ugyanabban a formátumban íródik: az `.mp3` MP3 marad (a [Letöltési beállításokban](download-settings.md) választott bitrátával), a `.flac` FLAC, és így tovább. Így minden lejátszási lista, M3U fájl, kedvelt szám, Navidrome-bejegyzés és párosított alkalmazás, amely a fájlra mutat, tovább mutat rá.
- **A címkék.** A cím, az előadók, az album, a sorszám, az év, a borító, a beágyazott dalszöveg és minden más címke változatlanul másolódik a régi fájlból az új hangra. A `.lrc` kísérőfájlhoz nem nyúl. Az időzített dalszöveg a régi hanghoz volt időzítve: ha az új verzió máshol kezdődik, elcsúszhat.
- **A dátum.** A fájl megtartja a módosítási dátumát, így nem ugrik a „Nemrég hozzáadva” elejére.

Csak `.mp3`, `.flac`, `.m4a`, `.ogg` és `.opus` fájlok — a Downtify által írt formátumok — cserélhetők.

## Hogyan működik

A kiválasztott videót a fájl mellé tölti le a könyvtár által figyelmen kívül hagyott ideiglenes néven (`<név>.downtify-upgrade.<kiterjesztés>`), átalakítja a fájl formátumára, ellenőrzi, hogy olvasható hang-e, ráteszi a régi fájl címkéit, és csak ezután mozgatja a régi fájl fölé. Az API az [API-referenciában](../api-reference.md#get-apilibraryreplacecandidates) található.

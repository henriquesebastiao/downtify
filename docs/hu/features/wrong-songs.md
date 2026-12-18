---
icon: lucide/search-check
---

# Rossz dalok

Néha egy YouTube-letöltés rossz hangot tartalmaz: **tiszta változatot** sípszóval eltakart káromkodással, videoklipet hosszú intróval, remixet, élő felvételt vagy feldolgozást. A **Rossz dalok** megtalálja ezeket a YouTube-ról letöltött dalok között, és felsorolja őket, hogy meghallgathasd. Semmi sem cserélődik, amíg nem szólsz.

Csak adminok használhatják (lásd [Felhasználók és bejelentkezés](users.md#admins-and-users)).

## Ellenőrzés

Nyisd meg a **Karbantartás → Rossz dalok** részt, és nyomd meg a **YouTube-letöltések ellenőrzése** gombot. Első alkalommal egy rövid üzenet elmondja, mit csinál az ellenőrzés, mielőtt bármi elindulna. Az ellenőrzés a [Karbantartás](maintenance.md) sorában várja, hogy sorra kerüljön. Az új YouTube-letöltéseket a befejezésükkor ellenőrzi.

Egy dal akkor kerül a listára, ha:

- **Tiszta változat**: a dal szókimondó, de a YouTube Music-feltöltés nem.
- **A videó címe másik változatot jelez**: a YouTube-cím _live_, _remix_, _cover_, _karaoke_, _sped up_ stb., a dal saját címe viszont nem.
- **Eltérő hossz**: a fájl több mint 10 másodperccel és több mint 5 %-kal hosszabb vagy rövidebb a dalnál.
- **Másik felvételnek hangzik**: az [Alaposabb hallgatás](#listen-deeper) másik felvételt talált.
- **Talán tiszta** (szürkén): egy sima YouTube-feltöltés nem jelzi, hogy szókimondó-e, ezért egy szókimondó dal sima YouTube-ról csak _talán_ jelölést kap.

Az ellenőrzés előtt letöltött daloknál a szókimondó jelzés és a hossz a Deezertől jön.

## Döntés

Minden dalnál látszik a borító, egy lejátszó és az okok. Nyomd meg a **Helyes** gombot a megtartásához: nem kerül újra a listára, hacsak a fájl nem változik. A **Rossz** gomb a **Cserélendő** fülre teszi. A **Visszavonás** visszateszi az **Átnézendő** fülre. Ha egy dalt rossznak jelölsz, a Downtify azt a YouTube-feltöltést sem választja újra hozzá.

## Alaposabb hallgatás

Az **Alaposabb hallgatás** ujjlenyomatot készít a lista minden daláról, és megkérdezi az AcoustID-t, melyik felvétel az. AcoustID alkalmazáskulcs kell hozzá ([Dalok felismerése hangzás alapján](acoustid.md)). Másik felvétel esetén a **Másik felvételnek hangzik** ok kerül mellé. Ugyanaz a felvétel csak megjegyzés: egy tiszta változat ujjlenyomata ugyanaz, mint a dalé, ezért a listán marad.

## Csere

A **Cserélendő** fülön nyomd meg a **Csere most** gombot, vagy hagyd ott a dalokat későbbre. Minden dalt először Soulseeken próbál meg, ahogy a [YouTube-letöltések feljavítása](youtube-upgrade.md) is, ha az [slskd](slskd-navidrome.md) és a [zenei lomtár](music-trash.md) be van kapcsolva. Jó Soulseek-példány nélkül a Downtify másik YouTube-feltöltést keres, soha nem azt, amelyet rossznak jelöltél, és úgy cseréli a hangot, ahogy a [Hang cseréje](replace-audio.md). Az új példányt újra ellenőrzi: ha még mindig rossznak tűnik, visszakerül az **Átnézendő** fülre.

Egy dal, amelyet nem sikerült kicserélni, az okkal együtt a **Cserélendő** fülön marad, az **Újra** pedig csak azt az egyet próbálja újra. Amíg a YouTube-letöltések szünetelnek, mert a sütik kijelentkeztek ([YouTube-sütik](youtube-cookies.md)), a YouTube-lépés vár.

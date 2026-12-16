---
icon: lucide/image
---

# Lejátszási lista borítók

A Downtify elmentheti a lejátszási lista saját borítóját az [M3U fájl](m3u-export.md) mellé, hogy a médiaszerverek és fájlböngészők a lejátszási lista valódi képét mutassák egy általános ikon helyett.

Alapértelmezetten be van kapcsolva. Kikapcsolása: **Beállítások → Letöltések és fájlok → Lejátszási lista borítójának mentése**.

## Hová kerül a fájl

A borító **a lejátszási lista M3U-jával azonos néven és azonos mappába** íródik, `.jpg` kiterjesztéssel:

```
<downloads>/<lejátszási-lista-neve>/<lejátszási-lista-neve>.m3u
<downloads>/<lejátszási-lista-neve>/<lejátszási-lista-neve>.jpg
```

Ha a *Rendezés előadó szerint* vagy a *Rendezés album szerint* be van kapcsolva, a számok előadómappákban oszlanak szét, az M3U pedig egy központi `Playlists/` könyvtárba kerül (lásd: [Fájlszervezés](file-organization.md)) — a borító követi:

```
<downloads>/Playlists/<lejátszási-lista-neve>.m3u
<downloads>/Playlists/<lejátszási-lista-neve>.jpg
```

::: info Kell hozzá az M3U
Ha az **M3U listák írása** ki van kapcsolva, borító sem mentődik: a Downtify a képet az M3U útvonala alapján helyezi el, enélkül nincs hova tenni. A beállítás rejtve van, amíg az M3U-írás ki van kapcsolva.
:::

## Források és felbontás

| Forrás | Felbontás |
|--------|-----------|
| **Spotify** | A legnagyobb méret, ami a Spotifynál van: 1280×1280 a Spotify saját listáinál és mixeinél („Disney Hits”, „Chill Mix”, „This Is …”), még ha az oldaluk csak 640-et vagy 320-at ad is meg. A többi lista az oldala által kínált legnagyobb képet kapja |
| **YouTube Music** | Mindig 1200×1200-ban kéri, függetlenül a [Borító felbontásától](download-settings.md#cover-art-resolution), amely csak a számonkénti borítókat érinti |
| **Deezer** | 1200×1200, bár a Deezer legfeljebb 1000-et ad meg |

Mindkét szolgáltatás JPEG-et szolgáltat ezekhez az URL-ekhez, még ha az eredeti kép PNG volt is, ezért a fájl mindig `.jpg`-ként mentődik. Ha egy képnek nincs nagyobb mérete, a legnagyobb megadott méret lesz használva.

## Mikor töltődik le

**A számok előtt**, mindkét esetben — a mappa már töltés közben a lejátszási listához hasonlít, és egy letöltés közben szkennelő médiaszerver a képet találja meg, nem egy csupasz mappát:

- **Kézi lejátszásilista-letöltés** — egyszer, amint a lejátszási lista neve feloldódott, az első szám indulása előtt.
- **[Lejátszási lista figyelő](playlist-monitor.md)** — átfutásonként egyszer, amelynek van letöltenivalója, az adott átfutás első száma előtt. Az az átfutás, amely nem talál semmi újat, nem tölti le újra.

Egy mentett képet sosem cserél le ugyanannak a képnek egy kisebb példánya, például amikor a nagyobb méret egy ellenőrzésnél nem válaszolt. Egy új kép a szolgáltatásnál a méretétől függetlenül lecseréli a régit.

A borító feloldásának vagy letöltésének kudarca (hálózati hiba, kép nélküli lejátszási lista) naplózásra kerül, és kimarad — magát a letöltést soha nem tartja fel és nem buktatja meg.

## Régi képek javítása

Egy régebbi Downtify által mentett képek kisebbek lehetnek annál, ami most a szolgáltatásnál van: 300 vagy 320 pixel ott, ahol 1280 is van. Egy figyelt lejátszási lista képe a következő ellenőrzésnél magától felzárkózik. Ha egyszerre szeretnéd mindet, használd a **Borítók ellenőrzése** vagy a **Borítók javítása** gombot. Ugyanezek a gombok három helyen vannak: a **Beállítások → Letöltések és fájlok** alatt, a **Lejátszási lista borítójának mentése** alatt; a [Doktor](doctor.md) **Kis lejátszásilista- és albumborítók** szakaszában; és a [Karbantartás](maintenance.md) oldal **Feladat indítása** listájában, amely mindig javít.

- A **Borítók ellenőrzése** felsorol minden képet, amely nagyobb lehet, a mostani és az új méretével, és semmit sem változtat. A lista alatti **N borító javítása** aztán elvégzi.
- A **Borítók javítása** egy lépésben keres és cserél.

Megnéz minden figyelt lejátszási listát, amelynek van mentett képe, és a letöltési mappa minden albummappáját, amelyben van `cover.jpg`. Egy album `cover.jpg`-jét a dalaiban lévő legnagyobb borító váltja, ha az nagyobb, így miután a [könyvtár javítása](library-upgrade.md) 1200 pixeles borítót adott a dalokhoz, a mappa képe követi. A letöltések és a könyvtár javítása mostantól ezt maguktól is megteszik. Egy [meglévő zenei mappa](external-library.md) mappáihoz nem nyúl. Az ellenőrzés a többi nagy feladattal együtt várja a sorát, és a **Leállítás** két kép között fejezi be.

## A Downtify felületén

Az a lejátszási lista, amelynek saját képe van (Spotify- vagy YouTube-lejátszási listával letöltve), mindenhol azt mutatja, ahol a Könyvtár lejátszási listákat sorol fel — a rácson, a lejátszási lista oldalán, az oldalsávon és a lejátszóban. Azok a listák, amelyeknek nincs, és a Könyvtárban létrehozott listák legfeljebb négy különböző számborítóból álló mozaikot mutatnak: kettőt egymás mellett, hármat egy magas bal oldali csempeként és két egymásra helyezettként jobb oldalt, négyet 2×2-es rácsban. Ugyanez a kollázs `<lejátszási-lista-neve>.jpg` néven kerül egy kézi lejátszási lista M3U-ja mellé, hogy a Navidrome is lássa, és újra elkészül, valahányszor dalt adsz hozzá vagy távolítasz el.

## Navidrome

Nincs mit beállítani: a Navidrome a lejátszási lista képét egy **kísérő képből** oldja fel — a lejátszási lista nevét viselő fájlból ugyanabban a mappában —, és a Downtify pontosan ezt írja. Amíg a Navidrome zenemappája lefedi a letöltési mappádat, a kép a következő szkennelésekor megjelenik. A Downtify részéről nincs szükség API-hívásra. Lásd: [slskd és Navidrome](slskd-navidrome.md#navidrome).

## Takarítás

Egy lejátszási lista törlése a Könyvtár oldalról a borítóját is eltávolítja az M3U-val és a számokkal együtt — lásd: [Lejátszási lista törlése](slskd-navidrome.md#deleting-a-playlist).

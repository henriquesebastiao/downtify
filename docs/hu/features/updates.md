---
icon: lucide/download
---

# Frissítési értesítések

A Downtify óránként egyszer ellenőrzi a saját [GitHub Releases oldalát](https://github.com/henriquesebastiao/downtify/releases). Ha újabb verzió jelent meg, minden oldalon értesítés jelenik meg az oldalsáv alján — telefonon egy pont a **Továbbiak** fülön és egy sor a lapja tetején —, valamint a **Beállítások → Névjegy** oldalon:

> ✦ 3.0.1 frissítés elérhető

Kattints rá, hogy megnyisd a kiadást a GitHubon.

## Újdonságok frissítés után

Amikor a Downtify frissítése után először nyílik meg a webalkalmazás, egy **A Downtify 3.12.0 újdonságai** ablak sorolja fel a verzió legfontosabb újdonságait, egy **Teljes változásnapló** gombbal, amely megnyitja a kiadást a GitHubon, és egy visszafogott sorral, amellyel csillagot adhatsz a tárolónak. Az **Értem** (vagy a bezárás) elrejti a következő frissítésig. A **Beállítások → Névjegy → Újdonságok** újra megnyitja.

- Böngészőnként tárolódik: minden böngésző (és minden benne bejelentkezett személy) frissítésenként egyszer látja. Egy böngésző, amely még sosem nyitotta meg a Downtifyt — egy új telepítés — nem látja.
- Az újdonságok az alkalmazással együtt érkeznek, így az ablak internet nélkül is működik; csak a két hivatkozás vezet a GitHubra. Egy megírt újdonságok nélküli kiadás csak a változásnaplójára mutató hivatkozást mutatja.
- Megvárja a bejelentkezést, és nem nyílik meg az alapértelmezett jelszó megváltoztatására figyelmeztető ablak fölött.

## Hogyan működik

- A backend egy háttérfeladata (`downtify/core/update_check.py`) induláskor azonnal egyszer, majd óránként lekéri a legújabb kiadást a GitHub API-jából. „Elindítom és elfelejtem” jellegű: a felületen semmi sem vár rá.
- A webes felület óránként egyszer olvassa a gyorsítótárazott eredményt a `GET /api/check_update` végpontról (lásd: [API-referencia](../api-reference.md)), és megjeleníti az értesítést, ha újabb verziót talál.
- A verziókat számszerűen hasonlítja össze (a `2.10.0` < `2.9.0` hamis, ellentétben az egyszerű szövegösszehasonlítással), a kiadási címke elején álló opcionális `v` előtagot pedig figyelmen kívül hagyja.

## Ha a GitHub nem érhető el

A sikertelen ellenőrzést (offline gazdagép, GitHub-korlát) naplózza, és a következő óránkénti körben egyszerűen újrapróbálja — az előző eredmény, ha van, addig érvényben marad. Az ellenőrzés soha nem akadályoz semmi mást, amit a Downtify csinál; nincs róla felhasználónak szóló hibaüzenet.

## Semmi sem töltődik le automatikusan

Ez csak *szól*, hogy létezik új verzió — a Downtify nem frissíti magát (csak a yt-dlp tudja, lásd lent). A tényleges frissítéshez húzd le az új képet, és hozd létre újra a konténert:

```bash
docker compose pull
docker compose up -d
```

## yt-dlp frissítések

A YouTube néhány hetente megváltoztatja az oldalait, és ilyenkor egy régebbi [yt-dlp](https://github.com/yt-dlp/yt-dlp) minden YouTube-letöltést elront, amíg nem frissül. Minden Downtify-kiadás a saját idejének yt-dlp-jét hozza, így a javítás általában a következő kiadásra vár. A **Beállítások → Hangforrások → YouTube → yt-dlp** két kiadás között is frissítheti. Alapból ki van kapcsolva.

Ha a **yt-dlp automatikus frissítése** be van kapcsolva, naponta egyszer (és két órán belül, ha a YouTube-letöltések folyamatosan hibáznak) a Downtify:

1. megkérdezi a [PyPI](https://pypi.org/project/yt-dlp/)-t a legújabb yt-dlp-kiadásról;
2. letölti a wheel-jét, és ellenőrzi a PyPI által közzétett SHA-256 ellenőrzőösszeggel;
3. csak a `yt_dlp` csomagot bontja ki ide: `<data>/yt-dlp/<version>/` (semmi sem települ a képbe, és nem fut telepítő kód);
4. külön folyamatban teszteli: be kell olvasnia egy YouTube-videó hangformátumait, ahogy egy letöltés kezdődik (a sütijeiddel, ha feltöltöttél ilyet);
5. csak akkor tartja meg, ha a teszt sikerül, és a Downtify következő indulásakor tölti be.

Ha az **Újraindítás, ha nincs tennivaló** be van kapcsolva (alapértelmezés), a Downtify ezután magától újraindul, amint semmi sem töltődik le, és nem fut hosszú feladat (Doctor, könyvtárfrissítés, értékelések, mentés…). Ugyanabban a konténerben indul újra, ahogy a port módosítása a **Beállítások → Szerver** alatt. Az **Újraindítás most** azonnal megteszi.

Ha valami elromlik:

- Az a verzió, amely elbukik a teszten, miközben a használatban lévő átmegy, sosem kerül használatba.
- Ha mindkettő elbukik, lehet, hogy a YouTube nem érhető el, vagy friss sütiket kér: semmi sem változik, a következő ellenőrzés újra próbálja.
- Egy mentett példány, amely nem töltődik be a Downtify indulásakor, félre lesz téve, és helyette az előző verzió (vagy a beépített) kerül használatba.
- A **Vissza a(z) … verzióhoz** visszatér az előző verzióhoz, és az újabb verzió nem települ újra. **A beépített verzió használata** visszatér a képpel érkezett yt-dlp-hez, és kikapcsolja a frissítést. Mindkettő a következő újraindításkor lép életbe.

A lemezen csak a jelenlegi és az előző verzió marad meg. Egy Downtify-frissítés új beépített yt-dlp-t hoz; a nála régebbi mentett példány nem kerül használatba.

### Ha a YouTube-letöltések folyamatosan hibáznak

Akár be van kapcsolva a frissítés, akár nem, a Downtify figyeli a YouTube-letöltéseket. Ha tíz egymás után hibázik, legalább három különböző számnál, olyan okból, amely nem egyetlen számra (eltávolított, privát, régióhoz kötött, korhatáros) vagy a hálózatra vonatkozik, a **yt-dlp** kártya mutatja, és a **yt-dlp** [értesítés](notifications.md) jelzi, a használt yt-dlp-vel és az utolsó hibával. Ha a frissítés ki van kapcsolva, azt is jelzi, ha újabb yt-dlp jelent meg. Az első újra működő YouTube-letöltés „újra működik” üzenetet küld.

Ha e hibák többsége a YouTube botellenőrzése („Sign in to confirm you're not a bot”), az üzenet helyette **YouTube-sütik** értesítésként érkezik, és friss [sütiket](youtube-cookies.md) kér.

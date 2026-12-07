---
icon: lucide/file-text
---

# Diagnosztika exportálása

A **Beállítások → Névjegy → Diagnosztika exportálása** letölt egy szövegfájlt, amelyből valaki más kiderítheti, mi romlott el: a karbantartó és más felhasználók egy GitHub-issue-ban, vagy egy AI-csevegő (ChatGPT, Claude, Gemini, …), akitől segítséget kérsz. Csak az adminok látják.

## Mi van a fájlban

- **Rendszer**: a Downtify, a yt-dlp, a Python és az ffmpeg verziója, az operációs rendszer, hogy Dockerben fut-e, a memóriahasználat és a korlát, a szabad lemezterület, mióta fut a Downtify és hány dal van a könyvtárban.
- **Funkciók**: mely integrációk vannak bekapcsolva (slskd, Navidrome, Deemix, AcoustID, értesítések, …).
- **Beállítások**: minden, ami a Beállítások oldalon van, és az értesítési beállítások.
- **Környezet**: a környezeti változók, amelyeket a Downtify olvas (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Legutóbbi naplósorok**: a napló utolsó kb. 1 MB-ja, a legújabbak alul.

A fájl neve `downtify-diagnostics-<date>-<time>.txt`. Az adatbázis, a hallgatási előzmények, a fiókok, a `cookies.txt`, a biztonsági mentések és a zene soha nincs benne.

## Mi kerül ki belőle

A jelszavak, API-kulcsok, tokenek, Discord- és más webhook-linkek, bot-tokenek, sütik, aláírt linkek aláírásai és e-mail-címek helyére `<removed>` kerül, a beállításokban és a naplósorokban egyaránt. A soha be nem állított titok üres marad, így látszik, hogy ki volt-e töltve. A Downtify háromféleképpen ellenőriz: minden beállítás neve alapján, a titkok kinézete alapján (`api_key=…`, `user:password@` egy linkben, egy e-mail-cím), és a ténylegesen elmentett titkos értékek alapján, bárhol is jelennek meg.

A szervercímek, felhasználónevek, mappaútvonalak, valamint a dalok, előadók és lejátszási listák nevei szándékosan benne maradnak: sokszor épp ezek magyarázzák a hibát. A fájl sima szöveg, így közzététel előtt bármit kitörölhetsz belőle. Olvasd át, mielőtt bárhol nyilvánosan közzéteszed.

## A naplófájl

A Downtify a naplóját a `logs/downtify.log` fájlba is írja az adatmappában (Dockerben `/data/logs`), legfeljebb két 5 MB-os fájlba, a legrégebbit törölve először, így az újraindítás vagy összeomlás előtti sorok is megmaradnak. A `DOWNTIFY_LOG_LEVEL` szintet követi. Ha a mappába nem lehet írni, a Downtify csak a terminálba naplóz tovább, a fájl pedig jelzi, hogy még nincs napló.

## Hogyan használd

- **GitHub-issue**: húzd a fájlt az issue szövegmezőjébe, és írd le, mit csináltál és mi történt.
- **AI-csevegés**: csatold a fájlt (vagy illeszd be a szövegét), írd le a hibát, és kérdezd meg, mi okozza.

Lásd még: [Hibaelhárítás](../troubleshooting.md).

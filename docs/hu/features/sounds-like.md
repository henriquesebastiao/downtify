---
icon: lucide/audio-waveform
---

# Hasonló hangzás

Az [AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) egy ingyenes szerver, amelyet te magad futtatsz. Meghallgatja a Navidrome, Jellyfin vagy más médiaszervered minden számát, és kideríti, melyek szólnak hasonlóan, bármit is írnak a műfajcímkéik. Csatlakoztasd a Downtifyhoz, és minden szám menüjébe bekerül a **Hasonló hangzás**: egy mix a könyvtárad hozzá legközelebb álló számaiból, amelyet lejátszhatsz vagy listaként elmenthetsz.

Csak abból a zenéből válogat, amely már megvan neked. A még hiányzó számokhoz használd a [Hasonlók](similar.md) oldalt.

## Az AudioMuse-AI csatlakoztatása

Az AudioMuse-AI-nak már futnia kell, és be kell fejeznie a könyvtárad első elemzését.

1. Adminként nyisd meg a Downtifyban a **Beállítások → Alkalmazások → AudioMuse-AI** részt, és kapcsold be az **AudioMuse-AI használata** kapcsolót.
2. Az **AudioMuse-AI URL** mezőbe írd be azt a címet, amelyen a Downtify szervere eléri, például `http://audiomuse:8000`.
3. Az **API-token** mezőbe írd be az AudioMuse-AI beállításakor megadott tokent. Hagyd üresen, ha ott ki van kapcsolva a bejelentkezés.
4. Nyomd meg a **Kapcsolat tesztelése** gombot, majd ments.

## Mix készítése

Nyisd meg egy szám menüjét, és válaszd a **Hasonló hangzás** pontot. A mix ezzel a számmal kezdődik, utána jön a többi, a legközelebbiekkel az elején. Válassz **25**, **50** vagy **100** számot, majd játszd le, vagy nyomd meg a **Mentés listaként** gombot. Az elmentett mix egy szokásos lista: szerkeszd, ahogy szeretnéd, magától nem változik.

## Jó tudni

- Minden bejelentkezett felhasználó készíthet mixet azokból a számokból, amelyeket a fiókja lát.
- Az AudioMuse-AI csak a következő elemzése után ismeri meg az új számokat. Addig a Downtify jelzi, hogy a számot még nem elemezte.
- A Downtify előadó és cím alapján keresi meg az AudioMuse-AI által megnevezett számokat. Amelyik nincs a Downtify könyvtárában, az kimarad, ezért a mix rövidebb lehet a kértnél.
- A Downtify egy szám címét és előadóját csak a saját AudioMuse-AI szerverednek küldi el, máshová nem. Ott semmit sem indít el és nem változtat meg.

## API

Lásd a [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) végpontot az API-referenciában.

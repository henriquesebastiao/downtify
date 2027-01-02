---
icon: lucide/search-check
---

# Yanlış şarkılar

Bazen bir YouTube indirmesi yanlış sestir: küfürleri bip sesiyle kapatılmış bir **temiz sürüm**, uzun girişli bir müzik videosu, bir remix, bir canlı kayıt ya da bir cover. **Yanlış şarkılar** bunları YouTube'dan indirilen şarkılar arasında bulur ve dinlemen için listeler. Sen söyleyene kadar hiçbir şey değiştirilmez.

Yalnızca yöneticiler kullanabilir (bkz. [Kullanıcılar ve oturum açma](users.md#admins-and-users)).

## Kontrol

**Bakım → Yanlış şarkılar** bölümünü aç ve **YouTube indirmelerini kontrol et**'e bas. İlk seferde, bir şey başlamadan önce kısa bir mesaj kontrolün ne yaptığını söyler. Kontrol, [Bakım](maintenance.md) kuyruğunda sırasını bekler. Yeni YouTube indirmeleri bittikçe kontrol edilir.

Bir şarkı şu durumlarda listeye girer:

- **Temiz sürüm**: şarkı müstehcen, ama YouTube Music yüklemesi değil.
- **Video başlığı başka bir sürümü belirtiyor**: YouTube başlığında _live_, _remix_, _cover_, _karaoke_, _sped up_ gibi sözcükler var, şarkının kendi başlığında yok.
- **Farklı süre**: dosya şarkıdan 10 saniyeden ve %5'ten fazla uzun ya da kısa.
- **Başka bir kayıt gibi duyuluyor**: [Daha dikkatli dinle](#listen-deeper) farklı bir kayıt buldu.
- **Belki temiz** (gri): düz bir YouTube yüklemesi müstehcen olup olmadığını söylemez, bu yüzden düz YouTube'dan gelen müstehcen bir şarkı yalnızca _belki_ olarak işaretlenir.

Bu kontrol yokken indirilen şarkılarda müstehcen işareti ve süre Deezer'dan gelir.

## Karar

Her şarkı kapağını, bir oynatıcıyı ve nedenlerini gösterir. Tutmak için **Doğru**'ya bas: dosya değişmedikçe yeniden listelenmez. **Değiştirilecek**'e taşımak için **Yanlış**'a bas. **Geri al** şarkıyı **İncelenecek**'e geri koyar. Bir şarkıyı yanlış olarak işaretlemek, Downtify'ın onun için aynı YouTube yüklemesini yeniden seçmesini de engeller.

## Daha dikkatli dinle

**Daha dikkatli dinle**, listedeki her şarkının parmak izini çıkarır ve AcoustID'ye hangi kayıt olduğunu sorar. Bir AcoustID uygulama anahtarı gerekir ([Şarkıları sesinden tanıma](acoustid.md)). Farklı bir kayıt **Başka bir kayıt gibi duyuluyor** ekler. Aynı kayıt yalnızca bir nottur: temiz sürümün parmak izi şarkınınkiyle aynıdır, bu yüzden listede kalır.

## Değiştirme

**Değiştirilecek** sekmesinde **Şimdi değiştir**'e bas ya da şarkıları sonrası için orada bırak. Her şarkı önce Soulseek'te denenir, tıpkı [YouTube indirmelerini iyileştir](youtube-upgrade.md) gibi; bunun için [slskd](slskd-navidrome.md) ve [müzik çöp kutusu](music-trash.md) açık olmalıdır. İyi bir Soulseek kopyası yoksa Downtify başka bir YouTube yüklemesi arar, asla yanlış olarak işaretlediğini değil, ve sesi [Sesi değiştir](replace-audio.md) gibi değiştirir. Yeni kopya yeniden kontrol edilir: hâlâ yanlış görünüyorsa **İncelenecek**'e geri döner.

Değiştirilemeyen bir şarkı nedeniyle birlikte **Değiştirilecek**'te kalır ve **Tekrar dene** yalnızca onu dener. Çerezlerin oturumu kapandığı için YouTube indirmeleri duraklatılmışken ([YouTube çerezleri](youtube-cookies.md)) YouTube adımı bekler.

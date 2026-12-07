---
icon: lucide/download
---

# Güncelleme bildirimleri

Downtify, kendi [GitHub Releases sayfasını](https://github.com/henriquesebastiao/downtify/releases) saatte bir kontrol eder. Daha yeni bir sürüm çıktığında her sayfada kenar çubuğunun altında bir bildirim görünür — telefonlarda **Daha fazla** sekmesinde bir nokta ve sayfasının en üstünde bir satır — ayrıca **Ayarlar → Hakkında** içinde:

> ✦ 3.0.1 güncellemesi mevcut

Bu sürümü GitHub’da açmak için üzerine tıklayın.

## Güncellemeden sonra yenilikler

Downtify güncellendikten sonra web uygulaması ilk açıldığında, **Downtify 3.12.0 sürümündeki yenilikler** penceresi sürümün öne çıkanlarını listeler; sürümü GitHub'da açan bir **Tüm değişiklik günlüğü** düğmesi ve depoya yıldız vermek için göze batmayan bir satır içerir. **Anladım** (veya kapatmak) onu bir sonraki güncellemeye kadar gizler. **Ayarlar → Hakkında → Yenilikler** onu yeniden açar.

- Tarayıcı başına hatırlanır: her tarayıcı (ve onda oturum açan her kişi) onu her güncellemede bir kez görür. Downtify'ı hiç açmamış bir tarayıcı — yeni bir kurulum — onu görmez.
- Öne çıkanlar uygulamayla birlikte gelir, bu yüzden pencere internet olmadan çalışır; yalnızca iki bağlantı GitHub'a gider. Öne çıkanları yazılmamış bir sürüm yalnızca değişiklik günlüğünün bağlantısını gösterir.
- Oturum açılmasını bekler ve varsayılan parolayı değiştirme isteminin üzerine açılmaz.

## Nasıl çalışır

- Arka uçtaki bir arka plan görevi (`downtify/core/update_check.py`) en son sürümü GitHub API’sinden başlangıçta hemen bir kez, ardından her saat alır. “Gönder ve unut” türündedir: arayüzdeki hiçbir şey onu beklemez.
- Web arayüzü önbelleğe alınmış sonucu saatte bir `GET /api/check_update` üzerinden okur ([API başvurusu](../api-reference.md)’na bakın) ve daha yeni bir sürüm bulunduğunda bildirimi gösterir.
- Sürümler sayısal olarak karşılaştırılır (`2.10.0` < `2.9.0` ifadesi, düz bir metin karşılaştırmasının aksine, yanlıştır) ve sürüm etiketindeki isteğe bağlı `v` öneki yok sayılır.

## GitHub’a ulaşılamazsa

Başarısız bir kontrol (çevrimdışı ana makine, GitHub istek sınırı) günlüğe yazılır ve bir sonraki saatlik turda yeniden denenir — varsa önceki sonuç o zamana kadar geçerli kalır. Kontrol, Downtify’ın yaptığı başka hiçbir şeyi engellemez; bunun için kullanıcıya gösterilen bir hata yoktur.

## Hiçbir şey otomatik indirilmez

Bu yalnızca yeni bir sürüm olduğunu *söyler* — Downtify kendini güncellemez (yalnızca yt-dlp güncelleyebilir, aşağıya bakın). Gerçekten güncellemek için yeni imajı çekin ve kapsayıcıyı yeniden oluşturun:

```bash
docker compose pull
docker compose up -d
```

## yt-dlp güncellemeleri

YouTube sayfalarını birkaç haftada bir değiştirir ve o zaman eski bir [yt-dlp](https://github.com/yt-dlp/yt-dlp) güncellenene kadar her YouTube indirmesinde başarısız olur. Her Downtify sürümü kendi zamanının yt-dlp’siyle gelir, bu yüzden bir düzeltme genellikle bir sonraki sürümü bekler. **Ayarlar → Ses kaynakları → YouTube → yt-dlp** arada onu güncelleyebilir. Varsayılan olarak açıktır; kapatırsanız bu hatırlanır.

**yt-dlp’yi kendiliğinden güncelle** açıkken, günde bir kez (ve YouTube indirmeleri sürekli başarısız olduğunda iki saat içinde) Downtify:

1. [PyPI](https://pypi.org/project/yt-dlp/)’a en yeni yt-dlp sürümünü sorar;
2. wheel dosyasını indirir ve PyPI’ın yayımladığı SHA-256 sağlama toplamıyla doğrular;
3. yalnızca `yt_dlp` paketini `<data>/yt-dlp/<version>/` içine açar (imaja hiçbir şey kurulmaz ve kurulum kodu çalışmaz);
4. ayrı bir süreçte dener: bir indirmenin başladığı gibi bir YouTube videosunun ses biçimlerini okuyabilmelidir (yüklediysen çerezlerinle);
5. yalnızca test geçerse saklar ve Downtify bir sonraki başlatılışında yükler.

**Sakin olduğunda yeniden başlat** açıkken (varsayılan), Downtify ardından hiçbir şey indirilmiyor ve uzun bir iş (Doctor, kitaplık yükseltme, puanlar, yedekleme…) çalışmıyorken kendiliğinden yeniden başlar. **Ayarlar → Sunucu** içinde port değiştirmedeki gibi aynı kapsayıcının içinde yeniden başlar. **Şimdi yeniden başlat** bunu hemen yapar.

Bir şeyler ters giderse:

- Kullanımdaki sürüm testi geçerken testi geçemeyen bir sürüm asla kullanılmaz.
- İkisi de başarısız olursa YouTube’a ulaşılamıyor ya da yeni çerezler isteniyor olabilir: hiçbir şey değişmez ve bir sonraki kontrol yeniden dener.
- Downtify başlarken yüklenemeyen kayıtlı bir kopya kenara alınır ve onun yerine önceki sürüm (ya da yerleşik olan) kullanılır.
- **… sürümüne dön** önceki sürüme döner ve o daha yeni sürüm yeniden kurulmaz. **Yerleşik sürümü kullan** imajla gelen yt-dlp’ye döner ve güncellemeyi kapatır. İkisi de bir sonraki yeniden başlatmada geçerli olur.

Diskte yalnızca şu anki ve önceki sürüm tutulur. Bir Downtify güncellemesi yeni bir yerleşik yt-dlp getirir; ondan eski kayıtlı bir kopya kullanılmaz.

### YouTube indirmeleri sürekli başarısız olduğunda

Güncelleme açık olsun ya da olmasın, Downtify YouTube indirmelerini izler. En az üç farklı parçada, tek bir parçayla (kaldırılmış, özel, bölgeye kilitli, yaş sınırlı) ya da ağla ilgili olmayan nedenlerle art arda on indirme başarısız olunca **yt-dlp** kartı bunu gösterir ve **yt-dlp** [bildirimi](notifications.md), kullanılan yt-dlp ve son hatayla birlikte bunu söyler. Güncelleme kapalıyken daha yeni bir yt-dlp çıktığını da söyler. Yeniden çalışan ilk YouTube indirmesi “yeniden çalışıyor” gönderir.

Bu başarısızlıkların çoğu YouTube’un bot kontrolüyse (“Sign in to confirm you're not a bot”), mesaj onun yerine **YouTube çerezleri** bildirimi olarak gelir ve yeni [çerezler](youtube-cookies.md) ister.

### Kendini onarma

YouTube indirmeleri sürekli başarısız olduğunda Downtify yalnızca haber vermekle kalmaz. Birkaç dakika içinde çözümleri sırayla dener ve testi geçen ilkinde durur:

1. yt-dlp önbelleğini temizler (eski oynatıcı veya çözücü verileri);
2. Downtify'ın listesi yerine yt-dlp'nin kendi oynatıcı istemcilerini kullanır ya da tersini yapar. Yeniden başlatma gerekmez ve **Downtify'ın istemcilerini kullan** geri alır;
3. kullanılandan daha yeniyse en yeni yt-dlp sürümü;
4. en yeni **gecelik sürüm**: yt-dlp, YouTube düzeltmelerini kararlı sürümden günler önce orada yayınlar. Daha yeni bir kararlı sürüm testi geçince günlük denetim ona geri döner;
5. yt-dlp isterse ya da testi kontrollerin çözülemediğini gösterirse daha yeni bir **Deno** (yt-dlp'nin YouTube'un JavaScript kontrollerini çözdüğü program). PyPI'daki `deno` paketinden gelir, sağlama toplamıyla doğrulanır ve `<data>/deno/` içinde tutulur.

1. ve 2. adımlar güncelleme kapalıyken de çalışır; 3–5. adımlar için **yt-dlp'yi kendiliğinden güncelle** açık olmalıdır. yt-dlp kartındaki **Şimdi onar** aynı adımları hemen çalıştırır ve kart son onarımı gösterir. **yt-dlp** bildirimi neyin işe yaradığını ya da nelerin denendiğini söyler.

Her yeni yt-dlp, istediği tam çözücüyü (`yt-dlp-ejs`) de beraberinde getirir ve her test gerçek indirmelerin ayarlarını (oynatıcı istemcileri, çerezler, Deno) kullanır; böylece testi geçen bir sürüm gerçekten de indirir.

YouTube başarısız olurken çözüm yeni bir yt-dlp ise Downtify kuyruğun boşalmasını beklemez: süren indirmelere beş dakika tanınır, sonra yeniden başlatılır ve kuyruk kaldığı yerden devam eder. Uzun işler (Doctor, kitaplık yükseltmesi, yedekleme…) yeniden başlatmayı hâlâ bekletir.

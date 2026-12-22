---
icon: lucide/share-2
---

# slskd ve Navidrome

Kendi sunucunuzda barındırılan kitaplıklar için iki isteğe bağlı entegrasyon:

- **[slskd](https://github.com/slskd/slskd)** — YouTube Music ve YouTube’un yanında ek bir ses kaynağı olarak, kendi slskd sunucunuz üzerinden Soulseek ağından parça indirin.
- **[Navidrome](https://www.navidrome.org/)** — indirdiğiniz çalma listelerini Navidrome’a yansıtın, böylece herhangi bir Subsonic istemcisinde görünsünler.

İkisi de varsayılan olarak kapalıdır ve **Ayarlar**’da yapılandırılır.

## Ses kaynakları ve yedek sırası

**Ayarlar → Ses kaynakları** sıralı bir listedir. Eklemek ya da kaldırmak için bir kaynağa dokunun; birden fazlası seçiliyse yeniden sıralamak için okları kullanın. Her parça kaynakları bu sırayla dener ve ses veren ilkinde durur:

| Kaynak | Ne yapar |
|--------|-------------|
| **YouTube Music** | Varsayılan. YouTube Music’te arar, kabul edilebilir eşleşme yoksa standart YouTube’a geçer — bkz. [Nasıl çalışır](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Yalnızca standart YouTube’da arar. |
| **SoundCloud** | Varsayılan olarak kapalı. SoundCloud’da arar ve yapıştırılan bir SoundCloud bağlantısının parçasını olduğu gibi indirir — [SoundCloud](soundcloud.md). |
| **slskd** | slskd üzerinden Soulseek’te arar ve en iyi eşleşen dosyayı indirir. |

slskd’yi etkinleştirmek onu listenin başına koyar. slskd tek kaynak kalırsa YouTube Music ve YouTube yine de ondan sonra denenir; böylece slskd’nin bulamadığı bir parça yine iner. İndirme kuyruğu, her parçayı hangi kaynağın sunduğunu gösterir.

## slskd

### Kurulum

1. slskd’yi çalıştırın ve Downtify için bir API anahtarı oluşturun (slskd belgelerine bakın).
2. slskd’nin indirme klasörünü Downtify kapsayıcısına bağlayın — slskd’nin yazdığı aynı ana makine klasörü. Bkz. [Docker Compose → slskd ile](../getting-started/docker-compose.md#with-slskd-soulseek).
3. **Ayarlar → slskd (Soulseek)** içinde slskd’yi etkinleştirin ve şunları doldurun:
    - **slskd URL’si** — iki kapsayıcı bir Docker ağını paylaşıyorsa örn. `http://slskd:5030`.
    - **API anahtarı**.
    - **İndirme klasörü** — o klasörün bağlandığı yol, *Downtify kapsayıcısının içinde* (varsayılan `/slskd`), ana makine yolu değil.

slskd URL’siz veya API anahtarsız etkinleştirilirse kaydetme bir hata iletisiyle reddedilir.

### Bağlantıyı sınama

Kaydetmeden önce alanları denetlemek için alanların altındaki **Bağlantıyı sına**’ya basın — formda yazılanı, kaydedilmiş olsun olmasın kullanır ve hiçbir şeyi değiştirmez. Şunları bildirir:

| Sonuç | Ne anlama gelir |
|--------|---------------|
| **slskd 0.21.4’e bağlanıldı.** | Adres doğru ve API anahtarı kabul edildi |
| **slskd, Soulseek’te oturum açmış.** / **oturum açmamış** | slskd’nin kendisinin Soulseek ağında oturum açıp açmadığı. Açmamışsa arama açana kadar hiçbir şey bulmaz — bir uyarı, çünkü ayarların kendisi doğru |
| **Downtify `/slskd`’yi okuyabiliyor.** / **okuyamıyor** | Yukarıdaki indirme klasörünün *bu* kapsayıcıda var olup olmadığı ve okunabilir olup olmadığı. Bir uyarının olağan nedeni bağlanmamış bir klasördür — bkz. [Kurulum](#setup) |
| **slskd API anahtarını reddetti.** | Sunucu yanıtladı, ama bu anahtara değil |
| **… erişilemiyor / zamanında yanıt vermedi.** | Yanlış adres veya bağlantı noktası, sunucu kapalı ya da Downtify kapsayıcısından erişilemiyor |
| **slskd’ye benzemiyor.** | Bir şey yanıtladı ama slskd değil — çoğu zaman yanlış bir bağlantı noktası ya da adreste eksik bir temel yol |
| **HTTPS sertifikasına güvenilmiyor.** | Kendi ağınızda `http://` ya da güvenilir bir otoriteden sertifika kullanın; Downtify sertifika denetimlerini atlamaz |

Herhangi bir alanı düzenlemek son sonucu temizler, çünkü artık formdakini tanımlamaz. Düğme, adres ve anahtar doldurulana kadar devre dışı kalır.

### Bir parça nasıl eşleştirilir

Downtify slskd’de parçanın başlığı ve sanatçısıyla arar ve sonuçları dosya adı ve süresinin parçayla ne kadar uyuştuğuna göre sıralar. Eşleşen dosyalardan hangilerini ve hangi sırayla seçebileceğini [kalite merdiveni](#the-quality-ladder) belirler. Her adımda **Aday denemeleri** kadar dosyayı (varsayılan 5) sırayla dener. Bir aktarım bitince Downtify dosyayı tutmadan önce etiketlerini ve süresini parçayla karşılaştırır. Adı veya klasörü şarkının başka bir sürümünü belirten bir dosya — `(Josh Harris Mix)` ya da `(Radio Edit)` gibi bir mix, edit, dub, VIP, mashup, demo, session veya akustik sürüm — parçanın kendi başlığında, albümünde ya da sanatçısında o kelime yoksa atlanır; `(Original Mix)`, `(Album Version)`, remaster’lar ve `Hot Fuss (Deluxe Version)` gibi baskı klasörleri korunur.

Kabul edilebilir bir şey bulunmazsa, aktarım kendi adımının zaman sınırı içinde bitmezse ya da uzak kullanıcının kuyruğunda ilerlemeden **Kuyruk zaman aşımı** süresinden uzun beklerse Downtify sıradaki ses kaynağına geçer.

Birkaç kişi bir parçanın eşit derecede iyi dosyalarını paylaşıyorsa, önce yüklemesi en hızlı olandan istenir.

### Albümün tamamı tek seferde

slskd ilk ses kaynağınızsa ve [izlenen bir sanatçının](playlist-monitor.md) indirilecek üç veya daha fazla parçası olan bir yayını varsa, Downtify Soulseek’te albümün tamamını bir kez arar. Albümün en büyük bölümünü içeren klasörü (eksik parçaların en az yarısı, normal aramanın bantlarında) seçer ve parçaları oradan alır. Böylece çok daha az arama gerekir ve albüm bir düzine kişi yerine tek kişiden gelir.

Her dosya yine her zamanki gibi denetlenir. O klasörde bulunmayan ya da ulaşmayan bir parça, bulunan başka bir dosyadan alınır veya tek başına aranır.

### Kalite merdiveni

**Ayarlar → İndirmeler ve dosyalar → slskd kalitesi**, slskd'nin hangi Soulseek dosyalarını seçebileceğini belirler. Dosyalar nasıl duyulduklarına göre seviyelere ayrılır. Her sayı “bu bit hızında bir MP3 gibi duyulur” demektir; diğer biçimler yerleşik bir tabloyla çevrilir, yani her şeyi MP3 cinsinden düzenlersiniz. Grup her zaman görünür ve slskd açıldığında geçerli olur.

| Seviye | MP3 gibi duyulur | Örnekler |
|--------|------------------|----------|
| **Kayıpsız** | — | FLAC, WAV, AIFF, APE, WavPack ve ALAC (500 kbps üzeri bir `.m4a`) |
| **Yüksek** | 300 kbps ve üzeri | MP3 320, AAC 320 |
| **Orta** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (ortalama yaklaşık 245) |
| **Düşük** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Zayıf** | 96–179 kbps | MP3 96–160 |
| **Çöp** | 96 kbps altı | Daha düşük her şey |
| **Bilinmiyor** | bit hızı bildirilmemiş | Paylaşanın bit hızını paylaşmadığı dosyalar |

Değişken bit hızlı (VBR) bir dosya, seviyenin en düşük bit hızını onun %85'inde geçer; bu yüzden MP3 V0 Orta sayılır. MP3, M4A/AAC ve OGG Vorbis 1:1 sayılır; Opus 1,6 kat sayılır (Opus 160, MP3 256 gibi duyulur). **Biçime göre düzenle** ile her seviyenin en düşük bit hızını biçimin kendi kbps değerinde görüp değiştirebilirsiniz; boş hücre seviye listesini izler.

Liste en iyi seviyeden en kötüye doğru gider:

- Bir seviyeyi kabul etmek için işaretleyin. İşaretlenmemiş seviye hiç kullanılmaz. **Kayıpsız**, **Çöp** ve **Bilinmiyor** varsayılan olarak kapalıdır.
- İki çizgi listeyi böler ve her birini oklarla taşıyabilirsiniz. **Bu çizginin altına inmeden önce daha kapsamlı ara** çizgisinin üstü **Normal arama**dır: işaretli en yüksek seviye hedeftir, çizginin üstündeki en düşük seviye asgaridir.
- İki çizginin arası **Son çare**dir. Yalnızca normal arama hiçbir şey bulamadıktan sonra ve **Daha kapsamlı ara** açıksa daha kapsamlı aradıktan sonra denenir: arama daha fazla ifadeyle yeniden yapılır ve bu aramaların her biri daha uzun sürer ve daha fazla yanıt kabul eder.
- **YouTube (sıradaki kaynak)** çizgisinde şarkı, [kaynak sırasındaki](#audio-sources-and-fallback-order) sonraki kaynağa gider. Bu çizginin altındaki seviyeler **Yedek**tir: yalnızca sonraki kaynaklar da şarkıyı bulamazsa çalışır. Eşleşmeden sonra bozulan bir YouTube indirmesi slskd'ye geri dönmez.
- slskd tek kaynaksa yedek seviyeler doğrudan son çareden sonra gelir.

**Biçimler** listesinde MP3, M4A, OGG, Opus ve kayıpsız biçimler bulunur. Kabul ettiklerinizi işaretleyin ve sıralarını oklarla ayarlayın (en az biri işaretli kalır): her seviyenin içinde biçimler bu sırayla denenir. Varsayılan olarak seviye önce gelir; yani en iyi seviyenin tüm biçimleri sonraki seviyeden önce denenir. **Başlangıç noktası** merdivenin tamamını doldurur: **Kayıplı (önerilen)** ya da **Önce kayıpsız** (Kayıpsız işaretli, önce FLAC); bir şeyi değiştirdiğiniz anda **Özel** yazar. **Önce en yüksek bit hızını dene**, bir seviye ve biçim içinde en yakın dosya adı yerine daha yüksek bit hızını seçer.

Varsayılan merdiven şöyledir: Yüksek ve Orta, sonra **Daha kapsamlı ara** çizgisi, sonra Düşük, sonra **YouTube** çizgisi, sonra Zayıf; biçimler sırayla MP3, M4A, OGG ve Opus. Şarkı Yüksek ve Orta'da aranır. Bulunamazsa slskd daha kapsamlı arar ve Düşük'ü kabul eder. Sonra şarkı YouTube'a gider; Zayıf yalnızca YouTube da bulamazsa kullanılır.

Her adımın kendi zaman sınırı vardır, böylece yavaş bir normal arama sonraki adımların süresini tüketmez:

| Adım | Zaman sınırı |
|------|--------------|
| **Normal arama** | Varsayılan 10 dakika, şarkı bir indirme yuvası aldığı andan başlar |
| **Daha kapsamlı ara + son çare** | Varsayılan 5 dakika |
| **Yedek seviyeler** | Varsayılan 3 dakika; yeni arama yapmadan, bulunmuş sonuçları kullanır |

**Kuyruk zaman aşımı** ve **Aday denemeleri** aynı grupta yer alır. Şarkıyı önceki bir adımda kuyruğunda tutmuş bir kullanıcı sonraki adımlarda atlanır.

::: info YouTube seviyelerde nerede
Seviye listesi, Orta ile Düşük arasında **YouTube'un en iyisi ≈ burada** işaretini gösterir.

- **YouTube'un indirdiği:** yaklaşık 130–160 kbps Opus; kabaca Orta ile Düşük arası duyulur.
- **“MP3 320”ye dönüştürüldükten sonra:** yine Orta/Düşük ya da biraz daha kötü duyulur ve daha fazla yer kaplar.
- **Yani:** Düşük veya altındaki bir Soulseek dosyası YouTube'unkinden daha iyi duyulmaz. Onu kabul etmenin nedeni, doğru şarkı olma ihtimalinin çok daha yüksek olmasıdır. YouTube çizgisini, bu takasın sizin için değmediği yere koyun.
:::

::: warning “Kaçınılacak biçimler” ayrıca geçerlidir
**Ayarlar → İndirmeler ve dosyalar** altındaki [Kaçınılacak biçimler](download-settings.md#formats-to-avoid), biçim listesinin üstüne, slskd dahil her indirme için geçerlidir. Merdivende işaretli ama orada listelenen bir biçim asla seçilmez ve satırında **Kaçınılacak biçimler'de — slskd bunu atlayacak** yazar. İşaretli her biçim kaçınılan bir biçimse slskd hiçbir dosya seçemez. Soulseek'te olması gereken bir şarkı bulunamıyorsa önce oraya bakın. Sonos hoparlörler Opus dosyalarını hiç çalamaz; kullanıyorsanız Opus'tan orada kaçının. Opus içerdiği anlaşılan bir `.ogg` dosyası da Opus'tan kaçınıldığında elenir.
:::

slskd şarkıyı buldu ama yalnızca işaretlemediğiniz seviyelerde bulduysa [slskd neden kullanılmadı](download-queue.md#why-slskd-wasnt-used) paneli gördüğü seviyeyi söyler (örneğin `found only Poor`); böylece hangi işareti değiştireceğinizi bilirsiniz.

**Yükseltme.** Eski ayarlarınız (biçim önceliği, asgari bit hızları, katı biçim önceliği, **Yalnızca listelenen biçimlere izin ver** ve bit hızı olmayan dosyalar kuralı) güncellemede dönüştürülür; böylece slskd öncekiyle aynı dosyaları kabul eder. Ayarladığınız bir azami bit hızı, **Kayıpsız** seviyesinin kapalı kalıp kalmayacağını belirler. Değişen şey deneme sırasıdır: önce en iyi kalite seviyesi gelir. **Katı biçim önceliği** açıksa, bir **Başlangıç noktası** seçene kadar ilk biçimin tüm seviyeleri sonraki biçimden önce denenmeye devam eder (listede bir not görünür). Yeni kurulum varsayılan merdivenle başlar.

### slskd, Soulseek ağının dışındayken

slskd’nin web sayfası açık olabilir ama slskd’nin kendisi Soulseek ağından kopmuş olabilir: Soulseek sunucusu çökmüştür ya da slskd’nin bağlantısı kopmuştur ve yeniden giriş yapamıyordur. slskd o zaman her aramayı reddeder ve her parça onun yerine bir sonraki kaynaktan (YouTube Music, YouTube…) indirilir — uzun bir kuyrukta ya da bir grup yeni [sanatçı takibinde](playlist-monitor.md) binlerce parça.

Aramadan önce Downtify, slskd’ye Soulseek’e giriş yapıp yapmadığını sorar. Yapmamışsa parça doğrudan bir sonraki kaynağa gider ve [slskd neden kullanılmadı](download-queue.md#why-slskd-wasnt-used) paneli bunu **slskd, Soulseek ağının dışındaydı** olarak sayar.

**slskd çalışmadığında indirmeleri duraklat** (Ayarlar → Ses kaynakları → slskd, varsayılan `25`) bu seriyi durdurur. slskd’nin arayamadığı (ağ dışında, ulaşılamaz ya da aramaları reddeden) bu kadar parça art arda gelince Downtify [indirme kuyruğunu duraklatır](download-queue.md#pausing-and-resuming) ve [bildirim](notifications.md) kanallarına haber verir. slskd’nin aradığı ama bulamadığı parçalar sayılmaz ve slskd’nin aradığı herhangi bir parça sayımı sıfırlar.

Kuyruk bu şekilde duraklatılmışken Downtify her dakika slskd’ye sorar ve slskd yeniden giriş yapınca kuyruğu ikinci bir mesajla sürdürür. **İndirmeleri sürdür** (ya da **İndirmeleri duraklat**) düğmesine kendin basarsan kontrol sende olur: Downtify slskd’yi beklemeyi bırakır. Yeniden başlatmadan sonra kuyruk, sen sürdürene kadar duraklatılmış kalır. `0` bunu kapatır.

### Aramaları sınırlama

Soulseek sunucusu çok fazla arama yapan bir hesabı yaklaşık 30 dakika engelleyebilir. Bir parça sekiz veya daha fazla arama gerektirebilir; bu yüzden bir anda eklenen çok sayıda yeni [izlenen sanatçı](playlist-monitor.md) sunucunun kabul ettiğini fazlasıyla aşabilir.

**220 saniyedeki arama sayısı** (Ayarlar → Ses kaynakları → slskd, varsayılan `34`), Downtify’ın bu sürede tüm indirmeler, izlemeler ve bakım işleri için toplam kaç arama başlatacağıdır. Sınırı aşan parça sırası gelene kadar **waiting to search** gösterir; sonraki kaynağa gönderilmez ve bekleme, parçanın süre sınırına sayılmaz. Büyük gruplar bu yüzden daha uzun sürer. `0` sınırı kapatır. slskd’nin kendisinde ya da onu kullanan başka bir programda yapılan aramalar sayılmaz: böyle aramalar varsa sayıyı düşürün.

### Dosyaları yerinde bırak

**slskd dosyalarını yerinde bırak** açıkken (varsayılan) indirilen dosya slskd klasöründe kalır: Downtify üst verileri, kapağı ve sözleri doğrudan orada içine yazar ve kitaplıkta `slskd/…` yoluyla kaydeder. Kitaplık, oynatıcı ve M3U dosyaları bu yolu kullanır ve `/media/slskd/…` üzerinden sunulur.

Dosyayı bunun yerine dosya adı şablonunuza ve [dosya düzeni](file-organization.md) ayarlarınıza göre diğer indirmelerinizin yanına kopyalamak için kapatın.
Aktarımın kendisi slskd klasöründe kalır; [Depolama ve kullanım](storage-usage.md#the-library-not-its-working-copies) bu kopyaları kitaplıktan ayrı, *slskd çalışma kopyaları* olarak sayar; böylece ne kadar yer kapladıklarını görebilirsiniz.

::: info
slskd dosyaları özgün biçimlerini korur — Ayarlar’da seçilen biçime dönüştürülmezler.
:::

## Navidrome

### Kurulum

1. Navidrome’un müzik klasörünün Downtify’ın indirme klasörünü (ve slskd dosyalarını yerinde bırakıyorsanız slskd klasörünü) içerdiğinden emin olun. Navidrome bir çalma listesine ancak taradıktan sonra parça ekleyebilir.
2. **Ayarlar → Navidrome** içinde Navidrome’u etkinleştirin ve URL’sini, kullanıcı adını ve parolasını girin.
3. İsteğe bağlı olarak bir **yönetici** kullanıcı adı ve parolası ekleyin. Downtify böylece yeni parçaları eşleştirmeden önce Navidrome’un kendi zamanlanmış taramasını beklemek yerine Navidrome’dan kitaplığı taramasını ister.

### Bağlantıyı sınama

Kaydetmeden önce alanları denetlemek için alanların altındaki **Bağlantıyı sına**’ya basın — formda yazılanı, kaydedilmiş olsun olmasın kullanır ve hiçbir şeyi değiştirmez. Şunları bildirir:

| Sonuç | Ne anlama gelir |
|--------|---------------|
| **navidrome 0.53.3’e bağlanıldı.** | Adres doğru ve kullanıcı adı ile parola kabul edildi |
| **Bu hesap kitaplık taraması başlatabilir.** | Taramalar için kullanılan hesap bir yöneticidir. Doldurduğunuz yönetici kullanıcı adı ya da boş bıraktıysanız normal olandır |
| **Bu hesap kitaplık taraması başlatamaz.** | Navidrome yalnızca yöneticilerin tarama başlatmasına izin verir ve Downtify denediğinde bunu söylemez — yeni şarkılar yalnızca geç görünür. Bir yönetici kullanıcı adı ve parolası doldurun |
| **Yönetici hesabı yönetici değil.** | Girdiğiniz yönetici girişi çalışıyor ama normal bir kullanıcıya ait |
| **Navidrome yönetici kullanıcı adını veya parolasını reddetti.** | Tarama hesabının girişi yanlış; ana giriş ayrıca bildirilir |
| **Navidrome dosyalarının yerini gizliyor.** | Downtify'ın oynatıcısında *Report Real Path* açık değilse Navidrome uydurma bir yol (albüm sanatçısı / albüm / numara - başlık) döndürür; şarkılar yalnızca başlığa göre eşleşir ve bazıları sessizce çalma listelerinin dışında kalır. Navidrome'da **Players**'ı açın, Downtify'ın istemci adını taşıyanı (varsayılan `Downtify`) düzenleyin ve **Report Real Path**'i açın. Kontrol kütüphanenin ilk şarkılarına bakar; boş kütüphanede atlanır |
| **Navidrome kullanıcı adını veya parolayı reddetti.** | Sunucu yanıtladı, ama bu girişe değil |
| **… erişilemiyor / zamanında yanıt vermedi.** | Yanlış adres veya bağlantı noktası, sunucu kapalı ya da Downtify kapsayıcısından erişilemiyor |
| **Navidrome’a benzemiyor.** | Bir şey yanıtladı ama Subsonic API değil — çoğu zaman yanlış bir bağlantı noktası ya da adreste eksik bir temel URL |
| **HTTPS sertifikasına güvenilmiyor.** | Kendi ağınızda `http://` ya da güvenilir bir otoriteden sertifika kullanın; Downtify sertifika denetimlerini atlamaz |

Tarama hakları yalnızca sorgulanır — sınama hiçbir zaman tarama başlatmaz. Herhangi bir alanı düzenlemek son sonucu temizler ve düğme adres, kullanıcı adı ve parola doldurulana kadar devre dışı kalır.

::: info Sayfaya hiçbir şey geri gönderilmez
Yanıt yalnızca bulunanı taşır — bir sürüm, bir yol, bir durum — asla parolanızı ya da Downtify’ın yaptığı isteği.
:::

### Çalma listesi eşitleme

Yansıtma yöneticiler tarafından yapılandırılır (Ayarlar → Navidrome); normal hesaplar yansı oluşturamaz, ama entegrasyon açıldığında indirmeleri başkalarınınki gibi yansıtılır.

**Navidrome’da çalma listesi oluştur** açıkken Downtify, şunlardan sonra aynı adda bir Navidrome çalma listesi oluşturur (veya günceller):

- bir Spotify çalma listesi indirmesi bittikten,
- bir [Çalma Listesi İzleyici](playlist-monitor.md) taraması parça ekledikten,
- parçalar Kitaplıktan silindikten ya da [kitaplık yolları düzeltildikten](library-catalog.md#fix-library-paths).

Parçalar Navidrome şarkılarıyla önce yola, sonra etiketlere göre eşleştirilir. **Navidrome çalma listelerini herkese açık yap**, çalma listesinin Navidrome’daki görünürlüğünü denetler.

::: warning Etiketleri çalma listesiyle uyuşmayan dosyalar silinir
Bir çalma listesi yenilendiğinde (silmelerden, **Kitaplık yollarını düzelt**’ten ya da zaten tam bir çalma listesinde **Eksikleri indir**’den sonra), bir Spotify parçası için kaydedilmiş bir kitaplık dosyası, gömülü başlığı/sanatçısı o parçayla açıkça uyuşmuyorsa **diskten silinir** — Downtify bunu yanlış bir indirme sayar. Etiketleri elle düzenliyorsanız bunu aklınızda tutun.
:::

### Bir şarkı Navidrome çalma listesinde yoksa

Yöneticiler Kütüphane'de bir şarkının menüsünden **Şarkı ayrıntıları**'nı açabilir. Downtify'ın dosya hakkında kaydettiklerini gösterir: sunucudaki yeri, etiketleri, Spotify parçası, hangi kaynağın indirdiği, kaç izlemede olduğu ve kayıtlı Navidrome şarkı kimliği. **Navidrome'da şimdi kontrol et**, çalma listesi eşitlemenin yaptığı aramaların aynısını yapar ve Navidrome'un sunduğu şarkıları, her birinin geçtiği kontrollerle (yol, başlık, sanatçı, süre) ve eşleşmenin nasıl yapıldığıyla ya da neden yapılmadığıyla listeler. Navidrome hiçbir şey bulmadıysa klasörü henüz taramamış olabilir; tüm şarkılar yol kontrolünde kalıyorsa yukarıdaki *Navidrome dosyalarının yerini gizliyor* bölümüne bakın.

### Çalma listesi kapağı

Kurulacak bir şey yok: [Çalma listesi kapağını kaydet](playlist-cover-art.md) açıkken Navidrome, Downtify’ın çalma listesinin M3U’sunun yanına yazdığı `.jpg`’yi, müzik klasörü o dosyayı kapsadığı sürece bir **yan görüntü (sidecar)** olarak — çalma listesi görsellerini çözmenin kendi yolu — alır. Downtify bunun için hiçbir API çağrısı yapmaz.

## Çalma listesi indirmeleri

**Kitaplık** sayfası, Downtify üzerinden indirdiğiniz Spotify çalma listelerini **Çalma listesi indirmeleri** altında listeler. Her çalma listesi için kitaplığınızda kaç parçanın, geçerli Spotify parça listesine kıyasla bulunduğunu görmek için genişletin. Buradan şunları yapabilirsiniz:

- **Eksikleri indir** — yalnızca henüz kitaplığınızda olmayan parçaları sıraya alır.
- Zaten indirilmiş parçaları **çal**.
- Eksik tek tek parçaları görmek ve indirmek için bir çalma listesini genişletin.
- Çalma listesini **sil** — aşağıya bakın.

### Bir çalma listesini silme

Bir çalma listesini silmek (bu panelden ya da Kitaplığın çalma listesi süzgecinin yanındaki **Çalma listesini sil** ile) ona kayıtlı her parçayı diskten kaldırır — **diğer çalma listelerinin de içerdiği parçalar dahil** — ayrıca M3U dosyasını ve yanına kaydedilen [kapağı](playlist-cover-art.md), ve onu izlemeyi bırakır. Bu parçaları paylaşan diğer çalma listelerinin M3U’su ve Navidrome çalma listesi arka planda yeniden yazılır.

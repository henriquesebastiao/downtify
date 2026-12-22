---
icon: lucide/activity
---

# Bakım

Bazı işler kütüphanendeki her şarkıya dokunur: eksik şarkı sözlerini aramak, bozuk dosyaları aramak, ses seviyesini ölçmek. Büyük bir kütüphanede çok bellek kullanabilirler, küçük bir sunucuda ise birkaçı aynı anda belleğin tamamını doldurabilir. **Bakım** sayfası bu işleri tek yerde toplar ve **sırayla çalışmalarını** sağlar, böylece Downtify verdiğin bellekte kalır.

Sayfayı yalnızca yöneticiler görür (bkz. [Kullanıcılar ve Giriş](users.md#admins-and-users)). Kenar çubuğunda **Kuyruk**'tan hemen sonra yer alır. İşler çalışırken veya beklerken bu girişte bir sayı görünür. **Kitaplık** içindeki **Kitaplığı iyileştir** düğmesi sayfayı doğrudan **Kitaplığı iyileştir** bölümünde açar.

## Sayfa neyi gösterir

- **Bellek**: Downtify'ın şu an ne kadar bellek kullandığı, altında kalmaya çalıştığı **bütçe** ve varsa kapsayıcının sınırı. Bellek dolmaya başlayınca bir uyarı çıkar.
- **Önerilen kapsayıcı sınırı**: kapsayıcıya ne kadar bellek verilmesi gerektiği. **Neden?** bu sayının her bir parçasının ne için olduğunu gösterir. Downtify kendini ölçtükten sonra, gördüğü en yüksek kullanıma göre hesaplanan bir **Ölçülen** değer gelir.
- **Göreve göre bellek**: Downtify'ın boştayken, indirirken, tüm indirme yerleri doluyken, takip kontrolleri sırasında ve her iş sırasında ne kadar bellek kullandığı ([Göreve göre bellek](#memory-by-task) bölümüne bakın).
- **Sıra**: büyük işler, birer birer.
  - **Odak modu**: işler çalışırken normal indirmeleri bekletir. Bkz. [Odak modu](#focus-mode).
  - **Şimdi çalışanlar**: çalışan her büyük iş, ilerlemesiyle ve yeterli veri olunca yaklaşık kalan süresiyle. **Ayrıntılar** işin kendi ekranını açar; orada duraklatabilir veya durdurabilirsin. Bu sayfada bölümü olan işler için (**Kitaplığı iyileştir**, **YouTube indirmelerini iyileştir**, **Düşük bit hızı raporu**, **Doktor**, **Ses düzeyi**, **Deezer puanları** ve **Sanatçı görselleri**) bu, aşağıdaki kendi bölümleridir.
  - **Sıradaki**, sonra numaralı işler: sırasını bekleyen işler, sırasıyla. **↑** ve **↓** bir işi yukarı ya da aşağı taşır, **✕** onu çıkarır. Sıra kaydedilir, yeniden başlatmadan sonra da aynı kalır.
  - **Sırayı duraklat**: çalışan iş biter, sonra **Sırayı sürdür**e basana kadar yeni bir iş başlamaz. Bu, indirmeleri duraklatmaktan ayrıdır.
  - **Bekletiliyor: bellek az**: bellek, sıradaki işin başlaması için fazla dolu. Bellek yettiğinde sıra kendiliğinden devam eder.
- **Yeniden başlatma yüzünden durdu**: Downtify yeniden başladıktan sonra kendiliğinden devam edemeyen işler. Sayfanın kendisi başlatabildiği işlerde **Yeniden başlat** işi baştan başlatır. Aksi halde **Aç** seni işin ekranına ya da bölümü varsa bu sayfadaki bölümüne götürür.
- **Bir iş başlat**: seçim gerektirmeyen işler (Doktor'un sağlık kontrolü, bozuk şarkıları bulma, dönüştürülecek biçimleri bulma, ses seviyesi taraması, kayıtlı seçeneklerle Deezer'dan puanlar ve sanatçı resimlerini netleştirme). Seçim gerektiren işler, örneğin [kütüphane yükseltme](library-upgrade.md) ve [düşük bit hızı raporu](low-bitrate-report.md), bunun yerine bu sayfada kendi bölümlerine sahiptir: **Kitaplığı iyileştir**, **YouTube indirmelerini iyileştir** ve **Düşük bit hızı raporu**. Zaten çalışan ya da bekleyen bir iş, düğme yerine **Çalışıyor** ya da **Sırada** gösterir.
- **Deezer’dan puanlar**: Navidrome’daki şarkılarına Deezer’daki popülerliğine göre yıldız verir; seçenekleri ve **Şimdi çalıştır** düğmesi buradadır. Eskiden **Ayarlar → Navidrome** altındaydı; bkz. [Deezer’dan puanlar](navidrome-ratings.md).
- **Doktor**: [Doktor](doctor.md)’un denetimleri ve onarımları: sağlık denetimi, dönüştürülecek biçimler, bozuk şarkılar ve eksik albümler. Eskiden **Ayarlar → Doktor** altındaydı. Başlığı, son sağlık denetiminin kaç sorun bulduğunu söyler.
- **Ses düzeyi**: [Ses düzeyi normalleştirme](playback-normalization.md) için her şarkının ses düzeyini ölçer ve ne kadar ilerlediğini gösterir. Normalleştirmeyi açan anahtar **Ayarlar → Genel** altında kalır.
- **Sanatçı görselleri**: [sanatçı görsellerinin](artist-images.md) günlük keskinleştirmesinin en son ne zaman çalıştığı, bir **Şimdi keskinleştir** düğmesi ve sanatçı fotoğraflarıyla afişlerinin indirilip indirilmediği. **Ayarlar’da düzenle** seni bu iki anahtara götürür.
- **Yapay zekâ yardımcısı**: Doktor’un [yapay zekâ yardımcısını](doctor.md#ai-helper) başlatır ve durdurur, önerilerini listeler. Açıkken başlığında **Çalışıyor** yazar.
- **Son işler**: biten, durdurulan, başarısız olan, atlanan ya da yeniden başlatma yüzünden duran son işler. Bir işin ihtiyaç duyduğu iş önce başarısız olursa ya da durdurulursa o iş **atlanır**; örneğin **Dönüştürülecek biçimleri bul**dan sonraki **MP3'e dönüştür**. Satırı nedenini söyler.

Sayfa birkaç saniyede bir kendiliğinden yenilenir; bu yüzden yeniden yükledikten sonra veya başka bir cihazda doğrudur. Sayfanın bölümleri katlanır: bir bölümü açmak veya kapatmak için başlığına bas; sayfa hangilerinin açık olduğunu hatırlar. Kapalı bir bölüm de işinin ne kadar ilerlediğini ya da kaç şarkı bulduğunu gösterir. Diğer işlerin ekranları olduğu yerde kalır; artık bir iş sırasını beklerken bunu da söylerler. Kenar çubuğunda **Bakım** öğesinin yanındaki küçük ok, bölümlerinin listesini açar; böylece her bölüme tek tıkla ulaşırsınız (sayfadayken liste zaten açıktır). Bir görevin çalıştığı veya beklediği bölümde nokta görünür. Telefonda ve tablette aynı işi sayfanın üstündeki çip sırası görür.

## Hangi işler sırada bekler

Tüm kitaplığını kontrol eden ya da değiştiren her iş, nereden başlatırsan başlat, sıradan geçer:

- [kitaplık yükseltmesi](library-upgrade.md), taraması ve çalıştırması (şarkı sözleri, kapaklar, etiketler vb.);
- [YouTube indirmelerini yükselt](youtube-upgrade.md);
- [slskd kopyası olmayan şarkıları yeniden denetle](youtube-upgrade.md#rechecking);
- sağlık kontrolü, bozuk şarkıları bulma, MP3'e dönüştürme, slskd ve Navidrome kontrolleri ve kopyaları birleştirme gibi her [Doctor](doctor.md) işi;
- [düşük bit hızlı](low-bitrate-report.md) şarkı araması ve şarkıları daha iyi kopyalarla değiştirme;
- ses yüksekliği taraması ([Ses normalleştirme](playback-normalization.md));
- [Deezer'dan puanlar](navidrome-ratings.md);
- [sanatçı resimlerini](artist-images.md) netleştirme.

Aynı anda yalnızca biri çalışır. Başka bir iş çalışırken bir iş başlatırsan, sıranın sonuna geçer ve ekran **Sırada: … bittikten sonra çalışır** diyerek öndeki işi söyler. Sırası gelince kendiliğinden başlar. [Sesi değiştir](replace-audio.md) gibi tek bir şarkıya yapılan düzeltme kısadır, bu yüzden sıranın başına geçer. Zamanlanmış çalıştırmalar (gece YouTube yükseltmesi, tekrarlanan puanlar ve sanatçı resimlerinin günlük netleştirilmesi) zamanı gelince, sıra duraklatılmış olsa bile sıranın sonuna geçer. Asla iki kez eklenmezler. Duraklatılmış bir işi sürdürmek de bir başlatmadır: ses yüksekliği analizini ya da son adımı başarısız olan bir kütüphane yükseltmesini sürdürmek de aynı şekilde sırasını bekler. Biri beklerken ses yüksekliği analizini ya da yıldız puanlarını yeniden istersen bekleyen değişir: en son seçimin kullanılır.

Hiçbir şey kaybolmaz: sıra kaydedilir. Yeniden başlatmadan sonra aynı sırayla kendiliğinden devam eder ve çalışmakta olan iş ilk olarak yeniden başlar. Bir iş başarısız olur ya da durdurulursa sıra devam eder. Yalnızca ona ihtiyaç duyan işler atlanır.

Bunlar **beklemez** ve asla geri tutulmaz:

- **İndirmeler ve izleme kontrolleri.** Sırasını bekleyen bir iş bir indirmeyi asla yavaşlatmaz ya da durdurmaz, **Sırayı duraklat** da indirmeleri duraklatmaz. İndirmelerin beklemesini istiyorsan [Odak modunu](#focus-mode) aç.
- **Yedekler ve Wanted kontrolü.** Bellekten çok ağı kullanırlar ve bir yedek asla uzun bir taramanın arkasında beklememelidir. Çalıştıkları sürece Sıra panelinde ayrı olarak, **Sıranın dışında da çalışıyor** altında görünürler.

Zamanlayıcının başlattığı işler, ayarladıysan [Sessiz saatler](download-settings.md#quiet-hours) boyunca da bekler. Sıra, ne zamana kadar beklediğini gösterir. Kendi başlattığın işler yine çalışır.

## Odak modu

**Sıra** panelinin en üstündeki **Odak modu**, bakım işlerine öncelik verir: normal indirmeler sıra boşalana kadar bekler. Büyük bir işin daha çabuk bitmesini istediğinde kullan. Sen açana kadar kapalıdır ve yeniden başlatmadan sonra açık kalır. Kendiliğinden hiçbir iş başlatmaz, ama açtığında duraklatılmış bir sıra yeniden çalışır.

Açıkken:

- **Bekleyenler:** normal indirmeler, izleme kontrolleri, podcast bölümleri ve [Aurral](aurral.md) üzerinden istenen şarkılar. Zaten süren indirmeler önce biter. Hiçbir şey kaybolmaz: bekleyen şarkılar [indirme kuyruğunda](download-queue.md) aynı sırayla kalır.
- **Devam edenler:** sıradaki işler, her zamanki gibi birer birer.
- **Ek yuvaları alanlar:** yalnızca indirme yapan işler. Bunlar [YouTube indirmelerini yükselt](youtube-upgrade.md), [Düşük bit hızı raporundaki](low-bitrate-report.md) **Değiştir** ve [Sesi değiştir](replace-audio.md) işleridir. [Eşzamanlı indirmeler](download-settings.md#parallel-downloads) ile [Bakım için yuvalar](download-settings.md#slots-for-maintenance) birlikte olmak üzere tüm indirme yuvalarını kullanabilirler. Diğer işler normal hızında, indirmelerle yarışmadan çalışır.

Odak, son iş bittikten yaklaşık 15 saniye sonra kendiliğinden kapanır. O zaman indirmeler yeniden başlar ve bir [bildirim](notifications.md) sana haber verir. Sıra boşken açarsan ilk işini bekler. Şu durumlarda da biter:

- anahtarı kapattığında ya da **Sırayı duraklat** düğmesine bastığında;
- bir yönetici, indirmelerin **Kuyruk** sayfasında **Odak modunu kapat ve sürdür** düğmesine bastığında. Daha önce duraklatmış olsan bile indirmeler yeniden başlar;
- bir iş 10 dakika duraklatılmış kaldığında; böylece indirmeler onu sonsuza kadar beklemez.

Odak modunu açtığında indirmeler zaten duraklatılmışsa:

- **Sen duraklattıysan:** Odak açıkken işler yine de indirebilir. Sonrasında indirmeler, önceden olduğu gibi duraklatılmış kalır.
- **Downtify duraklattıysa** (disk neredeyse dolu, slskd Soulseek ağının dışında ya da Doctor slskd'yi kontrol ediyor): bu duraklatma geçerli kalır, bu yüzden indirme yapan işler de bekler.
- **Bir kütüphane yükseltmesi çalışıyorduysa:** indirmeleri duraklatmak onu da duraklatmıştır ve Odak onu sürdürmez. Onun **Sürdür** düğmesine kendin bas; yoksa Odak 10 dakika sonra biter.

## Bellek bütçesi

**Bütçe**, Downtify'ın altında kalmaya çalıştığı bellektir. Sayfada **Bellek** altında şunlardan birini seç:

- **Otomatik** (varsayılan): kapsayıcının bellek sınırının %85'i. Kapsayıcı sınırı yoksa makinenin belleğinin yarısı; sayfa bu durumda sınır bulunamadığını söyler ve bir sınır koymanı önerir.
- **Elle ayarla**: GB cinsinden bir sayı, 0,1 ile 1024 arasında. Otomatik sayı kurulumuna uymuyorsa kullan. 0 sayısı otomatik demektir.

«Kullanılan» olarak gösterilen sayı, kapsayıcının gerçekten ihtiyaç duyduğu bellektir; belleğin bitmesi bakımından önemli olan odur. Sistemin yalnızca müzik dosyalarını okuyarak doldurduğu ve bellek gerektiğinde boşaltılan önbelleği içermez. Bir NAS'ınki gibi önbelleği sayan bir pano daha büyük bir sayı gösterebilir. Konteyner sınırı olmasa bile Downtify'ın başlattığı programları (ffmpeg, yt-dlp, Deno) da kapsar.

Downtify belleğe birkaç saniyede bir bakar ve üç seviyeden birine ayırır. Bu sayfadaki büyük işler, [indirme kuyruğu](download-queue.md) ve [takip kontrolleri](playlist-monitor.md) bu seviyelerin hepsine uyar:

| Seviye   | Kullanılan bellek         | Büyük işler                  | İndirmeler ve takip kontrolleri                                                                                     |
| -------- | ------------------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Normal   | Bütçenin %70'inin altında | Birbiri ardına çalışır.      | Ayarlarda belirlendiği gibi.                                                                                        |
| Dikkatli | %70 ile %85 arası         | Aynı anda bir tane.          | [Paralel indirmelerin](download-settings.md#parallel-downloads) yarısı aynı anda, ve iki yerine tek takip kontrolü. |
| Bekletme | %85'in üstünde            | Hiçbiri başlamaz; beklerler. | Yeni indirme, takip kontrolü veya saatlik dosya kontrolü başlamaz.                                                  |

Zaten çalışan hiçbir şey durdurulmaz: bir seviye yalnızca sıradaki başlayacak olanı tutar, bellek yeniden düşünce her şey kendiliğinden devam eder. Kuyruk sayfası bellek beklediğini veya daha yavaş indirdiğini söyler; ikisi de duraklatma sayılmaz.

Kısa bir sıçrama yükseliş sanılmaz. Bir seviye ancak bellek eşiğinde yaklaşık 10 saniye (art arda birkaç ölçüm) kaldıktan sonra geçerli olur; bu yüzden bir ölçümün denk geldiği bir-iki saniyelik sıçrama hiçbir şeyi değiştirmez. İstisna bütçenin %95'idir: orada beklemek geç olabileceği için bekletme ilk ölçümde başlar.

Seviyeler arasında bir aralık vardır; böylece işler bir sınırın yakınında birkaç saniyede bir başlayıp durmaz. «Dikkatli»den yalnızca %65'in altında çıkılır. «Tutma»dan yalnızca %60'ın altında ve başladıktan en az 30 saniye sonra çıkılır.

Bekletme başladığında [bildirim](notifications.md) kanallarınıza bir **Memory nearly full** mesajı gider. Downtify'ın ne kadar bellek kullandığını, ne çalıştığını (örneğin “downloading (all 6 slots busy) and running Doctor”) ve Downtify'a ne kadar bellek vermeniz gerektiğini söyler: şu kadar GB'lık bir konteyner sınırı ya da elle ayarladıysanız daha yüksek bir bütçe. Bu, bilgisayarın sahip olduğundan fazlaysa daha az paralel indirme önerir. Aynı iş için aynı öneri günde en fazla bir kez gelir. Büyük işler beklerken bekletme ilk kez başladığında, ayrı bir **Bellek** mesajı beklediklerini söyler.

Bu sayfadaki her iş, ne zaman başladığını, ne kadar ilerlediğini ve ne zaman bittiğini ya da başarısız olduğunu da bu kanallara bildirir: Doctor işleri, kütüphane iyileştirme, ses yüksekliği ölçümü, düşük bit hızı araması ve yıldız puanları (anları her görev için sen seçersin). İş sırasının kendine ait bir **Bakım** mesajı vardır: bir iş sırasını bekliyor, bekleyen bir iş başlayamadı ya da bir yeniden başlatma işleri durdurdu (açılıştan bir dakika sonra gönderilir, kendiliğinden devam edenler hariç).

::: info Henüz bir işin ortasında değil
Şimdilik bütçe, işlerin ne zaman **başlayacağına** karar verir. Zaten çalışan bir iş yarıda duraklatılmaz; her iş, küçük gruplar halinde çalışacak şekilde değiştirildiğinde bunu öğrenecek. O zamana kadar kapsayıcı sınırını biraz payla belirle (aşağıya bak).
:::

## Göreve göre bellek

Downtify birkaç saniyede bir belleğini not eder ve iş türüne göre, her birinin son 20 çalışması için, yeniden başlatmadan sonra da saklar:

| Satır                         | Ne zaman sayılır                                                     |
| ----------------------------- | -------------------------------------------------------------------- |
| Boşta (hiçbir şey çalışmıyor) | İndirme, takip kontrolü veya büyük iş çalışmıyor.                    |
| İndiriliyor                   | En az bir indirme çalışıyor.                                         |
| Tüm indirme yerleri dolu      | **Paralel indirmeler** izin verdiği kadar indirme çalışıyor.         |
| Takip kontrolleri             | En az bir takip kontrol ediliyor.                                    |
| Her büyük iş                  | O iş çalışırken (Doktor, kütüphane yükseltmesi, ses yüksekliği vb.). |

Tablo her satır için **ortalamayı**, **olağan tepeyi** (her çalışmanın en yüksek değerinin ortalaması ve boşun ne kadar üstünde olduğu), görülen **en yüksek** değeri ve kaç **çalışmaya** dayandığını gösterir. Şu anda süren bir satır mevcut tepesini de gösterir. Her sayı, o iş çalışırken Downtify'ın tüm belleğidir; başlattığı programlar dahil, bu yüzden aynı anda çalışan işler de sayılır.

Konteyneri boyutlandırmak için Downtify'a en az **en yüksek** sayıyı, pay bırakarak verin. Önerilen sınırın altındaki **Ölçülen** değer bunu sizin için yapar: görülen en yüksek kullanım, otomatik bütçenin (sınırın %85'i) Dikkatli seviyesinin (%70) altında tutulur ve tam GB'a yukarı yuvarlanır. Bir çalışma ancak en az iki ölçümde görülürse sayılır, bu yüzden tablo Downtify başladıktan birkaç saniye sonra dolmaya başlar.

## Önerilen kapsayıcı sınırı

Sayfa dört parçayı toplar ve toplamı tam GB'a yukarı yuvarlar:

| Parça                 | Boyut                                                                              |
| --------------------- | ---------------------------------------------------------------------------------- |
| Downtify'ın kendisi   | Yaklaşık 340 MB                                                                    |
| Kütüphanen            | Her 1.000 şarkı için yaklaşık 12 MB                                                |
| Aynı anda indirmeler  | Her [paralel indirme](download-settings.md#parallel-downloads) için yaklaşık 60 MB |
| Bir büyük iş için pay | Yaklaşık 840 MB                                                                    |

Bakım indirmeleri için yuvalar (Ayarlar → İndirmeler) burada eşzamanlı indirme sayılır. Boyutlar, Downtify'ın 70.000 şarkılık bir kütüphanede ölçülmesinden gelir; indirme boyutu bir tahmindir, çünkü o testte indirme yapılmadı. Örneğin 70.000 şarkı ve 8 paralel indirme 340 + 840 + 480 + 840 = 2.500 MB eder, yani sayfa **3 GB** önerir. Bunu söz olarak değil, iyi bir başlangıç noktası olarak gör: gerçek kütüphanelerde etiketler daha uzun, kapaklar daha büyük ve kopyalar test kütüphanesinden daha fazladır.

## Kapsayıcıya bellek sınırı koymak

Sınır olmazsa Downtify sunucunun tüm belleğini kullanabilir ve üzerindeki diğer her şey zarar görür. Sınır varsa Downtify ne kadar yeri olduğunu görür ve işleri bunun içinde tutar.

### Docker Compose

`docker-compose.yml` dosyandaki ([Docker Compose](../getting-started/docker-compose.md)) `downtify` hizmetine `mem_limit` ekle, sonra uygulamak için `docker compose up -d` çalıştır:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Düz `docker run` ile `--memory` ekle:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS ve diğer NAS ekranları

Downtify uygulamasının menüsünü aç ve **Ayarlar**'ı seç (bazı sürümlerde **Düzenle** veya **Yapılandır**). Bellek sınırını bul; genellikle işlemci ayarının yanında bir kaydırıcı veya MB ya da GB cinsinden bir alandır. Önerilen boyuta ayarla ve kaydet. Uygulama yeni sınırla yeniden başlar. Adlar sürümler ve NAS markaları arasında farklıdır; kapsayıcıya bellek sınırı koyan her alan `mem_limit` ile aynı işi yapar.

Yeniden başlatmadan sonra Bakım sayfasını aç: sınırı bütçenin yanında göstermeli ve **Otomatik** altındaki bütçe bunun %85'i olmalı.

## Bilmekte fayda var

- Bir iş daha fazla bellek verdiğin için daha hızlı çalışmaz; bütçe yalnızca aynı anda kaç işin çalışacağına ve yeni bir işin ne zaman başlayabileceğine karar verir.
- Duraklatılmış bir kütüphane yükseltmesi, sen onu sürdürene veya durdurana kadar sırasını tutar; bu yüzden diğer büyük işler arkasında bekler.
- Arama ve oynatıcı asla bellek beklemez. Bellek yüksekken indirmeler ve takip kontrolleri yalnızca daha az sayıda çalışır ya da bekler (yukarıdaki seviyelere bakın).
- Sisteminde bellek hiç okunamıyorsa (örneğin Downtify Windows'ta kapsayıcı dışında çalışıyorsa), sayfa bellek kullanımını okuyamadığını söyler ve işler yalnızca sırayla, birer birer çalışır.

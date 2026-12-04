---
icon: lucide/youtube
---

# YouTube indirmelerini iyileştir

YouTube ve YouTube Music yaklaşık **128–160 kbps** ses verir. Downtify bunu seçtiğin biçimde, örneğin MP3 320 olarak kaydeder, ama etiket kaynağın sahip olmadığını geri getiremez: dosya 320 kbps der, ses yine 128 civarındadır. Gerçek 320 kbps kopyalar Soulseek’ten (slskd) gelir.

**YouTube indirmelerini iyileştir** bu şarkıları bulur ve her birini **otomatik olarak** Soulseek’ten gerçek bir kopyayla değiştirir. Değiştirilen her dosya [müzik çöp kutusuna](music-trash.md) gider, yani geri alabilirsin. Bir şarkı iyileştirilemezse sayfa nedenini ve neyin yardımcı olabileceğini söyler.

Yalnızca yöneticiler kullanabilir (bkz. [Kullanıcılar ve oturum açma](users.md#admins-and-users)). [slskd](slskd-navidrome.md) ve [müzik çöp kutusu](music-trash.md) gerekir.

## Açmak

**Kitaplık** içinde **Kitaplığı iyileştir** sayfasını aç ve **YouTube indirmelerini iyileştir** altındaki **Aç** düğmesine bas.

Sayfayı açmak hiçbir şey okumaz ve yazmaz. Sen **Başlat**’a basana (ya da **Her gece devam et**’i açana) kadar hiçbir şey değiştirilmez.

## Neleri bulur

- **Downtify’ın YouTube’dan veya YouTube Music’ten indirdiği şarkılar.** Downtify her indirmenin nereden geldiğini hatırlar.
- **Kaynağı bilinmeyen eski kayıplı şarkılar** (Downtify bunu kaydetmeye başlamadan önce indirilenler). Her biri **bir kez** kontrol edilir: yüksek frekanslarının nerede bittiğine ve nasıl yapıldığına bakılır. Bir YouTube dönüşümü ya da 16 kHz civarında bir kesim, etiket ne derse desin düşük kaliteli bir kaynağı ele verir. Bunun için sunucuda FFmpeg gerekir; o olmadan yalnızca YouTube kaynağı bilinen şarkılar iyileştirilir.

Soulseek’ten, Deemix’ten ya da bir müzik klasöründen gelen şarkılara dokunulmaz, kayıpsız (FLAC) dosyalara da. Sesi zaten iyi olan bir şarkı **Zaten iyi** altında görünür ve yeniden kontrol edilmez.

## Bir şarkı nasıl iyileştirilir

Downtify her şarkı için Soulseek’te [Düşük bit hızı raporu](low-bitrate-report.md) ile aynı şekilde arar ve yalnızca **şarkının gerçek kalitesinden daha iyi** bir kopyayı alır (YouTube şarkılarında yaklaşık 128 kbps): önce 320 kbps MP3, sonra 256 kbps ve üstü, sonra 256 kbps ve üstü diğer kayıplı biçimler. Kayıpsız kopyalar kullanılmaz; **Kaçınılacak biçimler** ([İndirme ayarları](download-settings.md)) içindeki bir biçim ise asla.

Eşleşme net olduğunda Downtify kopyayı indirir ve kontrol eder: okunabilir ses, doğru şarkı, aşağı yukarı aynı süre, şarkından gerçekten daha iyi ve **kendi sesi onun da düşük kaliteli olduğunu ele vermemeli**. Geçen bir kopya şarkıyı tam olarak Düşük bit hızı raporundaki **Değiştir** gibi değiştirir: aynı etiketler, kapak ve şarkı sözleri, her çalma listesi, beğeni ve puan ona taşınır, eski dosya da **Başlat**’a basan yöneticinin müzik çöp kutusuna gider.

Downtify emin olmadığında (başka bir sürüm olabilecek bir eşleşme ya da sesi kesin olarak kontrol edilemeyen bir kopya) şarkı bunun yerine **İnceleme bekliyor** altında bekler.

Şarkılar tek tek, aralarında kısa bir mola ile işlenir; böylece indirmeler yerlerini korur.

## Çalıştırmak

- **Başlat** arka planda bir çalışma başlatır. Sayfadan ayrılabilirsin; çalışma sürer ve yeniden başlatmadan sonra kendiliğinden devam eder.
- **Durdur** üzerinde çalıştığı şarkıdan sonra durur.
- **Her gece devam et** her gece 3:00’te (sunucu saati) kalan şarkılardan en fazla 200 tanesini işler. Varsayılan olarak kapalıdır.

Bir çalışma sürerken sayfa üzerinde çalışılan şarkıyı ve ilk seferde kaynağı bilinmeyen kaç şarkının kontrol edildiğini gösterir. Sayaçlar kaç şarkının **Bulunan** olduğunu ve kaçının **Bekleyen**, **İyileştirilen**, **İyileştirilemeyen** ve **İnceleme bekliyor** durumda olduğunu gösterir.

slskd yanıt vermezse ya da Soulseek ağından düşerse çalışma durur ve bunu söyler; üzerinde çalışılan şarkı bir dahaki sefere yeniden denenir. [Yalnızca kitaplık modunda](library-only.md) hiçbir şey çalışmaz.

## Bir şarkı iyileştirilemediğinde

**İyileştirilemeyen** şarkıları nedene göre gruplar. Her neden neyin yardımcı olabileceğini söyler, çoğu zaman bir slskd ayarı; **Şarkıları göster** de onları listeler. Başarısız bir şarkı her çalışmada yeniden denenmez: bir grupta **Yeniden dene**’ye ya da **Tümünü yeniden dene**’ye bas. slskd ayarlarını kaydetmek de bu şarkıların bir sonraki çalışmada yeniden denenmesini sağlar; hiçbir şey kendiliğinden başlamaz.

| Neden                             | Ne yardımcı olabilir                                                                         |
| --------------------------------- | -------------------------------------------------------------------------------------------- |
| **Kimse paylaşmıyordu**           | Daha sonra yeniden dene; daha uzun bir **Toplam zaman aşımı** aramalara daha çok zaman verir |
| **Hiçbir kopya eşleşmedi**        | Şarkının etiketlerini kontrol et; hiçbir ayar bunu değiştirmez                               |
| **Eşleşme yeterince yakın değil** | Daha sonra yeniden dene; hiçbir ayar bunu değiştirmez                                        |
| **Yeterince iyi kopya yok**       | Daha az **Kaçınılacak biçim**                                                                |
| **Seninkinden iyi kopya yok**     | Hiçbir şey: **Tümünü yeniden dene** bunu atlar                                               |
| **Arama çalışmadı**               | Yeniden dene; daha uzun bir **Toplam zaman aşımı**                                           |
| **Başlık veya sanatçı yok**       | Dosyaya ekle; **Tümünü yeniden dene** bunu atlar                                             |
| **İndirme bitmedi**               | Daha sonra yeniden dene; daha uzun bir **Toplam zaman aşımı** veya **Kuyruk zaman aşımı**    |
| **Kopya da düşük kaliteliydi**    | Yeniden dene: başka bir kopya gerçek olabilir                                                |
| **Kopyayı reddettin**             | Grupta **Yeniden dene**; **Tümünü yeniden dene** bunu atlar                                  |

**Toplam zaman aşımı** ve **Kuyruk zaman aşımı**, **Ayarlar → Ses kaynakları → Kalite ve eşleşmeyi ince ayarla** altındadır; **Kaçınılacak biçimler** ise **Ayarlar → İndirmeler ve dosyalar** altında. Diğer nedenlerde (kopyada yanlış şarkı ya da süre, müzik çöp kutusunun şarkıyı reddetmesi, yazılamayan bir dosya) ne yapılacağını sayfa söyler.

## İnceleme bekliyor

**İnceleme bekliyor** altındaki her şarkı, Downtify’ın neden emin olmadığını ve bulunan kopyayı gösterir: kalite, boyut, paylaşan kullanıcı ve ne kadar eşleştiği. **Kabul et** gerekirse kopyayı indirir, kontrol eder ve şarkıyı değiştirir (sesi düşük kalite gösteren bir kopya yine de reddedilir). **Reddet** dosyanı olduğu gibi bırakır ve şarkı **Kopyayı reddettin** nedeniyle **İyileştirilemeyen** altına geçer.

## Bir iyileştirmeyi geri almak

**Son iyileştirilenler** en son değiştirilen şarkıları listeler. **Çöp kutusunu** aç (**Çöp kutusunu aç**) ve eski dosyayı geri yükle; yeni kopyanın yanına geri gelir. İstemiyorsan yeni kopyayı Kitaplık’tan sil.

## API

| Yöntem | Yol                                          | Açıklama                                                                   |
| ------ | -------------------------------------------- | -------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`               | Sayaçlar, nedenler, bir çalışmanın sürüp sürmediği, gece anahtarı          |
| `GET`  | `/api/library/youtube-upgrade/files`         | Bir durumdaki şarkılar (`?status=failed`, `review`, …)                     |
| `POST` | `/api/library/youtube-upgrade/start`         | Bir çalışma başlat (slskd veya müzik çöp kutusu kapalıysa `409`)           |
| `POST` | `/api/library/youtube-upgrade/stop`          | Üzerinde çalışılan şarkıdan sonra dur                                      |
| `POST` | `/api/library/youtube-upgrade/retry`         | Başarısız şarkıları yeniden dene (bazı nedenler için `{"reasons": [...]}`) |
| `POST` | `/api/library/youtube-upgrade/review/accept` | Bir şarkının kopyasını kabul et (`{"file": ...}`)                          |
| `POST` | `/api/library/youtube-upgrade/review/reject` | Bir şarkının kopyasını reddet (`{"file": ...}`)                            |
| `PUT`  | `/api/library/youtube-upgrade/nightly`       | **Her gece devam et**’i aç veya kapat (`{"on": true}`)                     |
